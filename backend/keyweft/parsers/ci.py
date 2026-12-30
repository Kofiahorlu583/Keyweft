"""CI parsers: GitHub Actions workflows and GitLab CI.

Both produce:

* ``ci_env`` declarations from ``env:`` / ``variables:`` blocks (workflow,
  job and step scope), and
* references from expressions (``${{ secrets.X }}``, ``${{ vars.X }}``,
  ``${{ env.X }}``) and shell variables in ``run:`` / ``script:``.

Facts recorded for rules: jobs, how each job calls Docker Compose, the env
names each job provides, and whether it writes a ``.env`` file itself.
"""
from __future__ import annotations

import posixpath
import re

import yaml
from yaml.nodes import MappingNode, Node, ScalarNode, SequenceNode

from ..limits import ScanLimits
from ..models import Declaration, Location, ParseIssue, ParseResult, Reference, RefForm, SourceFile, ValueState
from ..redaction import classify_value, is_sensitive_name, value_fingerprint
from . import yaml_safe as Y
from .interpolation import find_interpolations

GH_EXPR_RE = re.compile(r"\$\{\{(.*?)\}\}", re.S)
# The lookbehind keeps `steps.setup-env.outputs` from being read as `env.outputs`.
GH_CTX_RE = re.compile(r"(?<![\w.\-])(secrets|vars|env)\s*(?:\.\s*([A-Za-z_][A-Za-z0-9_]*)|\[\s*['\"]([A-Za-z_][A-Za-z0-9_]*)['\"]\s*\])")
COMPOSE_CMD_RE = re.compile(r"\bdocker[ \t-]+compose\b([^\n;|&]*)")
COMPOSE_FILE_RE = re.compile(r"(?:^|\s)(?:-f|--file)[= ]?\s*(\"[^\"]+\"|'[^']+'|[^\s\"']+)")
# Subcommands that never start or build anything.
COMPOSE_PASSIVE_RE = re.compile(r"^\s*(?:--?version|version|ls|--help|help)\b")
CD_RE = re.compile(r"(?:^|[\n;&(])[ \t]*cd[ \t]+(\S+)")
SHELL_SET_RE = re.compile(r"(?<![\w$\{\-.])([A-Za-z_][A-Za-z0-9_]*)(?==|<<)")
# The job creates, edits or selects an env file, so its contents cannot be known statically.
# Two steps per line instead of one pattern, which keeps hostile input from causing slow backtracking.
ENV_WRITE_RE = re.compile(r">|\b(?:tee|cp|mv|sed)\b|--env-file\b")
ENV_PATH_RE = re.compile(r"(?<!process)(?<!meta)\.env\b")

CI_BUILTIN_PREFIXES = ("GITHUB_", "RUNNER_", "ACTIONS_", "CI_", "GITLAB_", "FF_")
CI_BUILTINS = {"CI", "HOME", "PATH", "PWD", "USER", "SHELL", "HOSTNAME", "TERM", "LANG", "RANDOM", "IFS", "OLDPWD",
               "UID", "GID", "TMPDIR", "OSTYPE", "SECONDS", "LINENO", "BASH_SOURCE", "REPLY"}
GH_TOKEN_NAMES = {"GITHUB_TOKEN"}

GITLAB_RESERVED = {"stages", "variables", "include", "default", "workflow", "image", "services", "cache",
                   "before_script", "after_script", "types", "pages_deploy"}


class ShellFacts:
    """What the scripts of one job do, collected while its references are read."""

    def __init__(self) -> None:
        self.compose: list[dict] = []      # {"files": [...], "dir": str} per call; dir None when unknown
        self.assigned: set[str] = set()    # names given a value anywhere in the scripts
        self.exported: set[str] = set()    # names written to $GITHUB_ENV
        self.writes_env = False

    def read(self, script: str, workdir: str = "") -> None:
        text = script.replace("\\\n", " ")
        names = set(SHELL_SET_RE.findall(text))
        self.assigned |= names
        if "GITHUB_ENV" in text:
            self.exported |= names
        for line in text.split("\n"):
            m = ENV_WRITE_RE.search(line)
            if m and (m.group().startswith("--env") or ENV_PATH_RE.search(line, m.end())):
                self.writes_env = True
                break
        cd = CD_RE.findall(text)
        where: str | None = workdir
        if cd:
            where = posixpath.join(workdir, cd[0].strip("\"'")) if len(cd) == 1 else None
        if where is not None and "$" in where:
            where = None
        for m in COMPOSE_CMD_RE.finditer(text):
            if COMPOSE_PASSIVE_RE.match(m.group(1)):
                continue
            files = [f.strip("\"'") for f in COMPOSE_FILE_RE.findall(m.group(1))]
            self.compose.append({"files": files, "dir": where})

    def as_facts(self) -> dict:
        return {"compose": self.compose, "assigned": sorted(self.assigned), "writes_env": self.writes_env}


def is_ci_builtin(name: str) -> bool:
    return name in CI_BUILTINS or name.startswith(CI_BUILTIN_PREFIXES)


# ------------------------------------------------------------------ helpers

def _load_root(sf: SourceFile, text: str, limits: ScanLimits, res: ParseResult) -> Node | None:
    try:
        docs = Y.compose_documents(text, limits)
    except (yaml.YAMLError, Y.YamlLimitError) as e:
        msg, line = Y.safe_error_message(e)
        res.issues.append(ParseIssue(sf.path, line, msg, fatal=True))
        return None
    if not docs or not Y.is_map(docs[0]):
        res.issues.append(ParseIssue(sf.path, 0, "CI file must be a YAML mapping.", fatal=True))
        return None
    return docs[0]


def _env_block(sf, res, node, scope: str, ctx: str, kind: str = "ci_env") -> list[str]:
    names: list[str] = []
    block = str(Y.line_of(node)) if node is not None else ""
    own = Y.own_keys(node)
    for name, kn, vn in Y.items(node):
        value = Y.scalar(vn)
        if isinstance(vn, MappingNode):  # GitLab {value:, description:}
            value = Y.scalar(Y.get(vn, "value"))
        state = classify_value(name, value) if value is not None else ValueState.EMPTY
        if value and GH_EXPR_RE.search(value):
            state = ValueState.INTERPOLATED
        res.declarations.append(Declaration(name, Location(sf.path, Y.line_of(kn), ctx), kind, state,
                                            value_fp=value_fingerprint(value), scope=scope,
                                            block=block if id(kn) in own else "merged",
                                            is_secret_like=is_sensitive_name(name)))
        names.append(name)
    return names


def _expr_refs(sf, res, node, scope: str, ctx: str, shell_keys: set[str], seen: set, start_shell: bool = False,
               shell: ShellFacts | None = None, workdir: str = "") -> None:
    """Collect ${{ }} and (inside shell keys) $VAR references, and note what the scripts do in ``shell``."""

    def visit(n: Node, in_shell: bool, depth: int = 0) -> None:
        if depth > 48:
            return
        if isinstance(n, ScalarNode):
            text = str(n.value)
            if in_shell and shell is not None:
                shell.read(text, workdir)
            if "$" not in text:
                return
            for ln, part in Y.scalar_lines(n):
                for em in GH_EXPR_RE.finditer(part):
                    for cm in GH_CTX_RE.finditer(em.group(1)):
                        ns, name = cm.group(1), cm.group(2) or cm.group(3)
                        key = (name, ln, ns, scope)
                        if key not in seen:
                            seen.add(key)
                            res.references.append(Reference(name, Location(sf.path, ln, ctx), RefForm.EXPRESSION,
                                                            namespace=ns, scope=scope))
                if in_shell:
                    for it in find_interpolations(GH_EXPR_RE.sub("", part), compose_escapes=False):
                        if is_ci_builtin(it.name):
                            continue
                        key = (it.name, ln, "shell", scope)
                        if key not in seen:
                            seen.add(key)
                            res.references.append(Reference(it.name, Location(sf.path, ln, ctx), RefForm.SHELL,
                                                            it.has_default, scope=scope))
        elif isinstance(n, SequenceNode):
            for c in n.value:
                visit(c, in_shell, depth + 1)
        elif isinstance(n, MappingNode):
            for k, kn, v in Y.items(n):
                visit(v, in_shell or k in shell_keys, depth + 1)

    visit(node, start_shell)


# ------------------------------------------------------------------ GitHub Actions

def parse_github_actions(sf: SourceFile, text: str, limits: ScanLimits) -> ParseResult:
    res = ParseResult(file=sf)
    root = _load_root(sf, text, limits, res)
    if root is None:
        return res
    seen: set = set()
    wf_env = _env_block(sf, res, Y.get(root, "env"), "workflow", "workflow env")
    jobs_meta = []
    exported: set[str] = set()
    jobs = Y.get(root, "jobs")
    if jobs is None:
        res.issues.append(ParseIssue(sf.path, 0, "Workflow has no 'jobs' section."))
    for job_id, jk, job in Y.items(jobs):
        job_env = _env_block(sf, res, Y.get(job, "env"), job_id, f"job {job_id} env")
        step_env: list[str] = []
        shell = ShellFacts()
        job_dir = Y.scalar(Y.get(Y.get(Y.get(job, "defaults"), "run"), "working-directory")) or ""
        for key, _kn, val in Y.items(job):
            if key == "steps":
                continue
            _expr_refs(sf, res, val, job_id, f"job {job_id}", set(), seen)
        for idx, step in enumerate(Y.seq(Y.get(job, "steps")), start=1):
            label = Y.scalar(Y.get(step, "name")) or Y.scalar(Y.get(step, "uses")) or f"step {idx}"
            ctx = f"job {job_id} · {label}"
            workdir = Y.scalar(Y.get(step, "working-directory")) or job_dir
            step_env += _env_block(sf, res, Y.get(step, "env"), job_id, ctx)
            for key, _kn, val in Y.items(step):
                if key == "env":
                    _expr_refs(sf, res, val, job_id, ctx, set(), seen)
                    continue
                _expr_refs(sf, res, val, job_id, ctx, set(), seen, key == "run", shell, workdir)
        exported |= shell.exported
        jobs_meta.append({"id": job_id, "line": Y.line_of(jk), **shell.as_facts(),
                          "env": sorted(set(wf_env + job_env + step_env))})
    for key, _kn, val in Y.items(root):
        if key != "jobs":
            _expr_refs(sf, res, val, "workflow", key, set(), seen)
    res.facts["jobs"] = jobs_meta
    res.facts["ci"] = "github"
    res.facts["exported"] = sorted(exported)
    return res


# ------------------------------------------------------------------ GitLab CI

def parse_gitlab_ci(sf: SourceFile, text: str, limits: ScanLimits) -> ParseResult:
    res = ParseResult(file=sf)
    root = _load_root(sf, text, limits, res)
    if root is None:
        return res
    seen: set = set()
    shell_keys = {"script", "before_script", "after_script", "if", "image", "name", "entrypoint", "command",
                  "url", "environment"}
    global_env = _env_block(sf, res, Y.get(root, "variables"), "global", "variables")
    jobs_meta = []
    for key, kn, val in Y.items(root):
        if key == "variables":
            continue
        if key in GITLAB_RESERVED and key not in ("before_script", "after_script", "image", "services"):
            _expr_refs(sf, res, val, "global", key, shell_keys, seen, key in shell_keys)
            continue
        if not Y.is_map(val):
            if key in ("before_script", "after_script", "image", "services"):
                _expr_refs(sf, res, val, "global", key, shell_keys, seen, True)
            continue
        job_env = _env_block(sf, res, Y.get(val, "variables"), key, f"job {key} variables")
        shell = ShellFacts()
        for k2, _k2n, v2 in Y.items(val):
            if k2 == "variables":
                continue
            _expr_refs(sf, res, v2, key, f"job {key}", shell_keys, seen, k2 in shell_keys or k2 == "rules", shell)
        jobs_meta.append({"id": key, "line": Y.line_of(kn), **shell.as_facts(),
                          "env": sorted(set(global_env + job_env)), "hidden": key.startswith(".")})
    res.facts["jobs"] = jobs_meta
    res.facts["ci"] = "gitlab"
    return res
