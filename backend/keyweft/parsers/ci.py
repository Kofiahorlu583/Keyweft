"""CI parsers: GitHub Actions workflows and GitLab CI.

Both produce:

* ``ci_env`` declarations from ``env:`` / ``variables:`` blocks (workflow,
  job and step scope), and
* references from expressions (``${{ secrets.X }}``, ``${{ vars.X }}``,
  ``${{ env.X }}``) and shell variables in ``run:`` / ``script:``.

Facts recorded for rules: jobs, which jobs run Docker Compose / docker
build, and the env names each job provides.
"""
from __future__ import annotations

import re

import yaml
from yaml.nodes import MappingNode, Node, ScalarNode, SequenceNode

from ..limits import ScanLimits
from ..models import Declaration, Location, ParseIssue, ParseResult, Reference, RefForm, SourceFile, ValueState
from ..redaction import classify_value, is_sensitive_name, value_fingerprint
from . import yaml_safe as Y
from .interpolation import find_interpolations

GH_EXPR_RE = re.compile(r"\$\{\{(.*?)\}\}", re.S)
GH_CTX_RE = re.compile(r"\b(secrets|vars|env)\s*(?:\.\s*([A-Za-z_][A-Za-z0-9_]*)|\[\s*['\"]([A-Za-z_][A-Za-z0-9_]*)['\"]\s*\])")
DOCKER_RE = re.compile(r"\bdocker[\s-]+compose\b|\bdocker\s+(?:build|buildx|run|stack\s+deploy)\b")

CI_BUILTIN_PREFIXES = ("GITHUB_", "RUNNER_", "ACTIONS_", "CI_", "GITLAB_", "FF_")
CI_BUILTINS = {"CI", "HOME", "PATH", "PWD", "USER", "SHELL", "HOSTNAME", "TERM", "LANG", "RANDOM", "IFS", "OLDPWD",
               "UID", "GID", "TMPDIR", "OSTYPE", "SECONDS", "LINENO", "BASH_SOURCE", "REPLY"}
GH_TOKEN_NAMES = {"GITHUB_TOKEN"}

GITLAB_RESERVED = {"stages", "variables", "include", "default", "workflow", "image", "services", "cache",
                   "before_script", "after_script", "types", "pages_deploy"}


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
    for name, kn, vn in Y.items(node):
        value = Y.scalar(vn)
        if isinstance(vn, MappingNode):  # GitLab {value:, description:}
            value = Y.scalar(Y.get(vn, "value"))
        state = classify_value(name, value) if value is not None else ValueState.EMPTY
        if value and GH_EXPR_RE.search(value):
            state = ValueState.INTERPOLATED
        res.declarations.append(Declaration(name, Location(sf.path, Y.line_of(kn), ctx), kind, state,
                                            value_fp=value_fingerprint(value), scope=scope,
                                            is_secret_like=is_sensitive_name(name)))
        names.append(name)
    return names


def _expr_refs(sf, res, node, scope: str, ctx: str, shell_keys: set[str], seen: set, start_shell: bool = False) -> bool:
    """Collect ${{ }} and (inside shell keys) $VAR references. Returns True if docker is invoked."""
    docker = False

    def visit(n: Node, in_shell: bool, depth: int = 0) -> None:
        nonlocal docker
        if depth > 48:
            return
        if isinstance(n, ScalarNode):
            text = str(n.value)
            if in_shell and DOCKER_RE.search(text):
                docker = True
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
    return docker


# ------------------------------------------------------------------ GitHub Actions

def parse_github_actions(sf: SourceFile, text: str, limits: ScanLimits) -> ParseResult:
    res = ParseResult(file=sf)
    root = _load_root(sf, text, limits, res)
    if root is None:
        return res
    seen: set = set()
    wf_env = _env_block(sf, res, Y.get(root, "env"), "workflow", "workflow env")
    jobs_meta = []
    jobs = Y.get(root, "jobs")
    if jobs is None:
        res.issues.append(ParseIssue(sf.path, 0, "Workflow has no 'jobs' section."))
    for job_id, jk, job in Y.items(jobs):
        job_env = _env_block(sf, res, Y.get(job, "env"), job_id, f"job {job_id} env")
        step_env: list[str] = []
        docker = False
        for key, _kn, val in Y.items(job):
            if key == "steps":
                continue
            docker |= _expr_refs(sf, res, val, job_id, f"job {job_id}", {"run"}, seen, key == "run")
        for idx, step in enumerate(Y.seq(Y.get(job, "steps")), start=1):
            label = Y.scalar(Y.get(step, "name")) or Y.scalar(Y.get(step, "uses")) or f"step {idx}"
            ctx = f"job {job_id} · {label}"
            step_env += _env_block(sf, res, Y.get(step, "env"), job_id, ctx)
            for key, _kn, val in Y.items(step):
                if key == "env":
                    docker |= _expr_refs(sf, res, val, job_id, ctx, set(), seen)
                    continue
                docker |= _expr_refs(sf, res, val, job_id, ctx, {"run"}, seen, key == "run")
            uses = Y.scalar(Y.get(step, "uses")) or ""
            if uses.startswith(("docker/build-push-action", "docker/bake-action")):
                docker = True
        jobs_meta.append({"id": job_id, "line": Y.line_of(jk), "runs_docker": docker,
                          "env": sorted(set(wf_env + job_env + step_env))})
    for key, _kn, val in Y.items(root):
        if key != "jobs":
            _expr_refs(sf, res, val, "workflow", key, set(), seen)
    res.facts["jobs"] = jobs_meta
    res.facts["ci"] = "github"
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
        docker = False
        for k2, _k2n, v2 in Y.items(val):
            if k2 == "variables":
                continue
            docker |= _expr_refs(sf, res, v2, key, f"job {key}", shell_keys, seen, k2 in shell_keys or k2 == "rules")
        jobs_meta.append({"id": key, "line": Y.line_of(kn), "runs_docker": docker,
                          "env": sorted(set(global_env + job_env)), "hidden": key.startswith(".")})
    res.facts["jobs"] = jobs_meta
    res.facts["ci"] = "gitlab"
    return res
