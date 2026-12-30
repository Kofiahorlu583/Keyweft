"""Dotenv parser.

Hand-written rather than ``python-dotenv`` for three reasons: we need exact
line numbers for every declaration including duplicates (python-dotenv
collapses them), we must never expand or execute anything, and values must
be classified then discarded rather than returned.

Handles: comments, ``export`` prefix, single/double/back quotes, multi-line
double-quoted values, inline comments after unquoted values, empty values,
``KEY`` without ``=`` (reported), and interpolation inside values.
"""
from __future__ import annotations

import re

from ..models import Declaration, Location, ParseIssue, ParseResult, Reference, RefForm, SourceFile
from ..redaction import classify_value, is_sensitive_name, safe_preview, value_fingerprint, scrub_text
from .interpolation import find_interpolations

KEY_RE = re.compile(r"^\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_.\-]*)\s*(=)?\s*(.*)$")
# An optional setting shown in a template as a comment, e.g. "# SMTP_HOST=". Only the name is kept.
COMMENTED_RE = re.compile(r"^\s*#+\s*(?:export\s+)?([A-Z_][A-Z0-9_]*)=")
MAX_MULTILINE = 200


def parse_dotenv(sf: SourceFile, text: str) -> ParseResult:
    res = ParseResult(file=sf)
    is_template = sf.role == "template"
    lines = text.splitlines()
    commented: set[str] = set()
    res.facts["commented"] = commented
    i = 0
    while i < len(lines):
        raw_line = lines[i]
        lineno = i + 1
        i += 1
        stripped = raw_line.strip()
        if not stripped or stripped.startswith("#"):
            c = COMMENTED_RE.match(raw_line)
            if c:
                commented.add(c.group(1))
            continue
        m = KEY_RE.match(raw_line)
        if not m:
            res.issues.append(ParseIssue(sf.path, lineno, "Line is not a valid KEY=value declaration."))
            continue
        name, eq, rest = m.group(1), m.group(2), m.group(3)
        if not eq:
            res.issues.append(ParseIssue(sf.path, lineno, f"'{name}' has no '=' and is ignored by most dotenv loaders."))
            continue
        value: str
        quoted = False
        if rest[:1] in ("'", '"', "`"):
            q = rest[0]
            quoted = True
            body = rest[1:]
            end = _find_close(body, q)
            if end != -1:
                value = body[:end]
            elif q == '"':
                # Multi-line double-quoted value
                parts = [body]
                closed = False
                start = lineno
                while i < len(lines) and len(parts) < MAX_MULTILINE:
                    nxt = lines[i]
                    i += 1
                    e = _find_close(nxt, q)
                    if e != -1:
                        parts.append(nxt[:e])
                        closed = True
                        break
                    parts.append(nxt)
                if not closed:
                    res.issues.append(ParseIssue(sf.path, start, f"Unterminated quoted value for '{name}'."))
                value = "\n".join(parts)
            else:
                res.issues.append(ParseIssue(sf.path, lineno, f"Unterminated quoted value for '{name}'."))
                value = body
        else:
            # Unquoted: strip inline comment (" #")
            value = re.split(r"\s+#", rest, maxsplit=1)[0].strip()

        state = classify_value(name, value)
        preview = safe_preview(name, value, allow_values=is_template) if not quoted or is_template else None
        res.declarations.append(Declaration(
            name=name,
            location=Location(sf.path, lineno),
            kind="dotenv",
            value_state=state,
            preview=preview,
            value_fp=value_fingerprint(value),
            scope=sf.env_name,
            is_secret_like=is_sensitive_name(name),
        ))
        # Interpolation inside values (e.g. DATABASE_URL=postgres://${DB_USER}@...)
        if not (quoted and rest[:1] == "'"):
            for it in find_interpolations(value, compose_escapes=False):
                res.references.append(Reference(it.name, Location(sf.path, lineno, f"value of {name}"),
                                                it.form, it.has_default))
    return res


def _find_close(s: str, q: str) -> int:
    j = 0
    while j < len(s):
        if s[j] == "\\" and q == '"':
            j += 2
            continue
        if s[j] == q:
            return j
        j += 1
    return -1


__all__ = ["parse_dotenv", "scrub_text", "RefForm"]
