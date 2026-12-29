"""Dockerfile parser: ARG / ENV declarations and $VAR references.

Line continuations, comments, parser directives and multi-stage builds are
handled. Commands are never interpreted. ``RUN`` text is scanned only for
``$VAR`` references.
"""
from __future__ import annotations

import re
import shlex

from ..models import Declaration, Location, ParseIssue, ParseResult, Reference, RefForm, SourceFile, ValueState
from ..redaction import classify_value, is_sensitive_name, value_fingerprint
from .interpolation import find_interpolations

INSTR_RE = re.compile(r"^\s*([A-Za-z]+)\s*(.*)$", re.S)
NAME_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")

# Predefined build args Docker provides; never "orphaned".
PREDEFINED_ARGS = {
    "HTTP_PROXY", "HTTPS_PROXY", "FTP_PROXY", "NO_PROXY", "ALL_PROXY",
    "http_proxy", "https_proxy", "ftp_proxy", "no_proxy", "all_proxy",
    "TARGETPLATFORM", "TARGETOS", "TARGETARCH", "TARGETVARIANT",
    "BUILDPLATFORM", "BUILDOS", "BUILDARCH", "BUILDVARIANT", "BUILDKIT_INLINE_CACHE",
}
SHELL_BUILTINS = {"PATH", "HOME", "PWD", "USER", "SHELL", "HOSTNAME", "TERM", "LANG", "LC_ALL", "IFS", "OLDPWD", "UID", "GID"}


def _logical_lines(text: str) -> list[tuple[int, str]]:
    out: list[tuple[int, str]] = []
    buf: list[str] = []
    start = 0
    for idx, line in enumerate(text.splitlines(), start=1):
        s = line.rstrip()
        if not buf:
            if not s.strip() or s.lstrip().startswith("#"):
                continue
            start = idx
        elif s.lstrip().startswith("#"):
            continue  # comment lines inside continuations are skipped by Docker
        if s.endswith("\\"):
            buf.append(s[:-1])
            continue
        buf.append(s)
        out.append((start, " ".join(b.strip() for b in buf)))
        buf = []
    if buf:
        out.append((start, " ".join(b.strip() for b in buf)))
    return out


def parse_dockerfile(sf: SourceFile, text: str) -> ParseResult:
    res = ParseResult(file=sf)
    stage = "global"
    stages: list[dict] = []
    for line, instr in _logical_lines(text):
        m = INSTR_RE.match(instr)
        if not m:
            continue
        op, args = m.group(1).upper(), m.group(2).strip()
        ctx = f"stage {stage}"
        if op == "FROM":
            parts = args.split()
            for it in find_interpolations(args, compose_escapes=False):
                res.references.append(Reference(it.name, Location(sf.path, line, "FROM"), it.form, it.has_default, scope=stage))
            if len(parts) >= 3 and parts[-2].upper() == "AS":
                stage = parts[-1]
            else:
                stage = f"#{len(stages)}"
            stages.append({"name": stage, "line": line})
            continue
        if op == "ARG":
            for tok in _split_kv(args):
                name, _, default = tok.partition("=")
                if not NAME_RE.match(name):
                    res.issues.append(ParseIssue(sf.path, line, "Invalid ARG name."))
                    continue
                has_default = "=" in tok
                state = classify_value(name, default) if has_default else ValueState.EMPTY
                res.declarations.append(Declaration(name, Location(sf.path, line, ctx), "dockerfile_arg", state,
                                                    value_fp=value_fingerprint(default) if has_default else None,
                                                    scope=stage, is_secret_like=is_sensitive_name(name)))
                if has_default:
                    for it in find_interpolations(default, compose_escapes=False):
                        res.references.append(Reference(it.name, Location(sf.path, line, ctx), it.form, it.has_default, scope=stage))
            continue
        if op == "ENV":
            pairs = _env_pairs(args)
            if pairs is None:
                res.issues.append(ParseIssue(sf.path, line, "Malformed ENV instruction."))
                continue
            for name, value in pairs:
                res.declarations.append(Declaration(name, Location(sf.path, line, ctx), "dockerfile_env",
                                                    classify_value(name, value), value_fp=value_fingerprint(value),
                                                    scope=stage, is_secret_like=is_sensitive_name(name)))
                for it in find_interpolations(value, compose_escapes=False):
                    res.references.append(Reference(it.name, Location(sf.path, line, ctx), it.form, it.has_default, scope=stage))
            continue
        # Any other instruction: collect $VAR references.
        for it in find_interpolations(args, compose_escapes=False):
            if it.name in SHELL_BUILTINS:
                continue
            form = RefForm.SHELL if op == "RUN" else it.form
            res.references.append(Reference(it.name, Location(sf.path, line, f"{ctx} {op}"), form, it.has_default, scope=stage))
    res.facts["stages"] = stages
    return res


def _split_kv(args: str) -> list[str]:
    try:
        return shlex.split(args, posix=True)
    except ValueError:
        return args.split()


def _env_pairs(args: str) -> list[tuple[str, str]] | None:
    if not args:
        return None
    first = args.split(None, 1)
    if "=" not in first[0]:
        # Legacy form: ENV KEY value with spaces
        name = first[0]
        if not NAME_RE.match(name):
            return None
        return [(name, first[1] if len(first) > 1 else "")]
    out = []
    for tok in _split_kv(args):
        name, eq, value = tok.partition("=")
        if not eq or not NAME_RE.match(name):
            return None
        out.append((name, value))
    return out
