"""Docker Compose parser (compose.yml / docker-compose.yml, v2 and v3 spec).

What we get from each service:

* ``environment`` entries → declarations (container env) and, for the
  value side, interpolation references to the *host* environment;
  ``- KEY`` / ``KEY:`` with no value → passthrough reference.
* ``env_file`` → EnvFileUse (string, list, or ``{path, required}``).
* ``build.args`` → build_arg declarations; ``build.dockerfile`` and
  ``build.context`` → which Dockerfile the service builds.
* All other scalar values → interpolation references (image tags, ports,
  commands, volumes…).
"""
from __future__ import annotations

import posixpath
import re

import yaml
from yaml.nodes import MappingNode, Node, ScalarNode, SequenceNode

from ..limits import ScanLimits
from ..models import (Declaration, EnvFileUse, Location, ParseIssue, ParseResult, Reference, RefForm,
                      SourceFile, ValueState)
from ..redaction import classify_value, is_sensitive_name, value_fingerprint
from . import yaml_safe as Y
from .interpolation import find_interpolations

ENV_ITEM_RE = re.compile(r"^\s*([A-Za-z_][A-Za-z0-9_.\-]*)\s*(=(.*))?$", re.S)


def parse_compose(sf: SourceFile, text: str, limits: ScanLimits) -> ParseResult:
    res = ParseResult(file=sf)
    try:
        docs = Y.compose_documents(text, limits)
    except (yaml.YAMLError, Y.YamlLimitError) as e:
        msg, line = Y.safe_error_message(e)
        res.issues.append(ParseIssue(sf.path, line, msg, fatal=True))
        return res
    if not docs:
        res.issues.append(ParseIssue(sf.path, 0, "Compose file is empty."))
        return res
    root = docs[0]
    if not Y.is_map(root):
        res.issues.append(ParseIssue(sf.path, Y.line_of(root), "Compose file must be a mapping.", fatal=True))
        return res

    base_dir = posixpath.dirname(sf.path)
    seen: set[tuple[str, int, str, str]] = set()
    services_meta: list[dict] = []

    def add_ref(name: str, line: int, form: RefForm, has_default: bool, scope: str, ctx: str) -> None:
        key = (name, line, form.value, scope)
        if key in seen:
            return
        seen.add(key)
        res.references.append(Reference(name, Location(sf.path, line, ctx), form, has_default, scope=scope))

    def interp_node(node: Node, scope: str, ctx: str) -> None:
        for sc in Y.walk_scalars(node):
            if "$" not in str(sc.value):
                continue
            for ln, part in Y.scalar_lines(sc):
                for it in find_interpolations(part):
                    add_ref(it.name, ln, it.form, it.has_default, scope, ctx)

    services = Y.get(root, "services")
    if services is not None and not Y.is_map(services):
        res.issues.append(ParseIssue(sf.path, Y.line_of(services), "'services' must be a mapping.", fatal=True))
        services = None

    for svc_name, svc_key, svc in Y.items(services):
        meta = {"name": svc_name, "line": Y.line_of(svc_key), "environment_line": None,
                "environment_style": None, "env_keys": [], "build": None, "image": None, "env_files": []}
        ctx = f"service {svc_name}"
        if not Y.is_map(svc):
            res.issues.append(ParseIssue(sf.path, Y.line_of(svc_key), f"Service '{svc_name}' is not a mapping."))
            continue
        for key, key_node, val in Y.items(svc):
            if key == "environment":
                meta["environment_line"] = Y.line_of(key_node)
                _parse_environment(sf, res, val, svc_name, ctx, meta, add_ref)
            elif key == "env_file":
                for path, line, required in _env_file_entries(val):
                    rel = posixpath.normpath(posixpath.join(base_dir, path)) if base_dir else posixpath.normpath(path)
                    use = EnvFileUse(svc_name, rel, Location(sf.path, line, ctx))
                    res.env_files.append(use)
                    meta["env_files"].append({"path": rel, "required": required})
            elif key == "build":
                meta["build"] = _parse_build(sf, res, val, svc_name, ctx, base_dir, add_ref)
                interp_node(val, svc_name, ctx)
            else:
                if key == "image":
                    meta["image"] = Y.scalar(val)
                interp_node(val, svc_name, ctx)
        services_meta.append(meta)

    # Interpolation outside services (x- extensions, networks, volumes, secrets, configs)
    for key, _kn, val in Y.items(root):
        if key != "services":
            interp_node(val, "", key)

    res.facts["services"] = services_meta
    return res


def _parse_environment(sf, res, val, svc, ctx, meta, add_ref) -> None:
    if isinstance(val, SequenceNode):
        meta["environment_style"] = "list"
        for item in val.value:
            s = Y.scalar(item)
            if s is None:
                continue
            m = ENV_ITEM_RE.match(s)
            line = Y.line_of(item)
            if not m:
                res.issues.append(ParseIssue(sf.path, line, f"Unrecognised environment entry in service '{svc}'."))
                continue
            name, has_eq, value = m.group(1), m.group(2), m.group(3)
            meta["env_keys"].append({"name": name, "line": line})
            _declare(sf, res, name, value if has_eq else None, line, svc, ctx, add_ref)
    elif isinstance(val, MappingNode):
        meta["environment_style"] = "map"
        own = Y.own_keys(val)
        for name, kn, vn in Y.items(val):
            line = Y.line_of(kn)
            value = Y.scalar(vn)
            if isinstance(vn, ScalarNode) and vn.tag.endswith(":null") and vn.value in ("", "~", "null", "Null", "NULL"):
                value = None
            meta["env_keys"].append({"name": name, "line": line})
            _declare(sf, res, name, value, line, svc, ctx, add_ref, "" if id(kn) in own else "merged")
    elif isinstance(val, ScalarNode) and val.value:
        res.issues.append(ParseIssue(sf.path, Y.line_of(val), f"'environment' of service '{svc}' should be a list or mapping."))


def _declare(sf, res, name, value, line, svc, ctx, add_ref, block: str = "") -> None:
    if value is None:
        # `- KEY` / `KEY:` → value copied from the host environment.
        res.declarations.append(Declaration(name, Location(sf.path, line, ctx), "compose_env",
                                            ValueState.INTERPOLATED, scope=svc, block=block,
                                            is_secret_like=is_sensitive_name(name)))
        add_ref(name, line, RefForm.PASSTHROUGH, False, svc, ctx)
        return
    state = classify_value(name, value)
    res.declarations.append(Declaration(name, Location(sf.path, line, ctx), "compose_env", state,
                                        value_fp=value_fingerprint(value), scope=svc, block=block,
                                        is_secret_like=is_sensitive_name(name)))
    for it in find_interpolations(value):
        add_ref(it.name, line, it.form, it.has_default, svc, ctx)


def _env_file_entries(val) -> list[tuple[str, int, bool]]:
    out: list[tuple[str, int, bool]] = []
    nodes = val.value if isinstance(val, SequenceNode) else [val]
    for n in nodes:
        if isinstance(n, ScalarNode) and n.value:
            out.append((str(n.value), Y.line_of(n), True))
        elif isinstance(n, MappingNode):
            p = Y.scalar(Y.get(n, "path"))
            req = (Y.scalar(Y.get(n, "required")) or "true").lower() != "false"
            if p:
                out.append((p, Y.line_of(n), req))
    return out


def _parse_build(sf, res, val, svc, ctx, base_dir, add_ref) -> dict:
    info = {"context": ".", "dockerfile": "Dockerfile", "args": [], "line": Y.line_of(val)}
    if isinstance(val, ScalarNode):
        info["context"] = str(val.value)
    elif isinstance(val, MappingNode):
        c = Y.scalar(Y.get(val, "context"))
        d = Y.scalar(Y.get(val, "dockerfile"))
        if c:
            info["context"] = c
        if d:
            info["dockerfile"] = d
        args = Y.get(val, "args")
        if isinstance(args, SequenceNode):
            for item in args.value:
                s = Y.scalar(item)
                m = ENV_ITEM_RE.match(s or "")
                if m:
                    _declare_arg(sf, res, m.group(1), m.group(3) if m.group(2) else None, Y.line_of(item), svc, ctx, info)
        elif isinstance(args, MappingNode):
            for name, kn, vn in Y.items(args):
                _declare_arg(sf, res, name, Y.scalar(vn), Y.line_of(kn), svc, ctx, info)
    ctx_path = posixpath.normpath(posixpath.join(base_dir, info["context"])) if base_dir else posixpath.normpath(info["context"])
    info["dockerfile_path"] = posixpath.normpath(posixpath.join(ctx_path, info["dockerfile"]))
    if info["dockerfile_path"].startswith(".."):
        info["dockerfile_path"] = None  # outside the project; never followed
    return info


def _declare_arg(sf, res, name, value, line, svc, ctx, info) -> None:
    info["args"].append({"name": name, "line": line})
    state = classify_value(name, value) if value is not None else ValueState.INTERPOLATED
    res.declarations.append(Declaration(name, Location(sf.path, line, ctx + " build.args"), "build_arg", state,
                                        scope=svc, is_secret_like=is_sensitive_name(name)))
