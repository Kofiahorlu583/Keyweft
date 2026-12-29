"""Shell / Compose style variable interpolation parsing.

Supports the forms Compose documents:

    $VAR  ${VAR}            plain
    ${VAR:-default} ${VAR-default}   default (":" also treats empty as unset)
    ${VAR:?err} ${VAR?err}  required
    ${VAR:+alt} ${VAR+alt}  alternate
    $$                      escaped literal dollar (Compose)

Nested expressions in defaults (``${A:-${B}}``) are followed. GitHub
expression syntax ``${{ ... }}`` is deliberately ignored here.
"""
from __future__ import annotations

from dataclasses import dataclass

from ..models import RefForm

NAME_START = set("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz_")
NAME_CHARS = NAME_START | set("0123456789")
MAX_NESTING = 8


@dataclass
class Interp:
    name: str
    form: RefForm
    has_default: bool
    offset: int


def _read_name(s: str, i: int) -> tuple[str, int]:
    j = i
    while j < len(s) and s[j] in NAME_CHARS:
        j += 1
    return s[i:j], j


def _match_brace(s: str, i: int) -> int:
    """Index of the closing brace for an opening '{' at s[i-1]; -1 if unmatched."""
    depth = 1
    j = i
    while j < len(s):
        c = s[j]
        if c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
            if depth == 0:
                return j
        j += 1
    return -1


def find_interpolations(s: str, compose_escapes: bool = True, _depth: int = 0) -> list[Interp]:
    out: list[Interp] = []
    if _depth > MAX_NESTING or "$" not in s:
        return out
    i = 0
    n = len(s)
    while i < n:
        c = s[i]
        if c != "$":
            i += 1
            continue
        nxt = s[i + 1] if i + 1 < n else ""
        if nxt == "$" and compose_escapes:
            i += 2
            continue
        if nxt == "{":
            if i + 2 < n and s[i + 2] == "{":
                # GitHub expression ${{ ... }} — not shell interpolation.
                end = s.find("}}", i + 3)
                i = end + 2 if end != -1 else n
                continue
            close = _match_brace(s, i + 2)
            if close == -1:
                i += 2
                continue
            body = s[i + 2:close]
            name, k = _read_name(body, 0)
            if name and name[0] in NAME_START:
                rest = body[k:]
                form, has_default, inner = RefForm.PLAIN, False, ""
                for op, f, hd in ((":-", RefForm.DEFAULT, True), (":?", RefForm.REQUIRED, False),
                                  (":+", RefForm.ALTERNATE, False), ("-", RefForm.DEFAULT, True),
                                  ("?", RefForm.REQUIRED, False), ("+", RefForm.ALTERNATE, False)):
                    if rest.startswith(op):
                        form, has_default, inner = f, hd, rest[len(op):]
                        break
                else:
                    if rest:
                        # Unsupported modifier (e.g. ${VAR/x/y}); still a reference.
                        form = RefForm.PLAIN
                out.append(Interp(name, form, has_default, i))
                if inner:
                    for sub in find_interpolations(inner, compose_escapes, _depth + 1):
                        sub.offset += i + 2 + k
                        out.append(sub)
            i = close + 1
            continue
        if nxt and nxt in NAME_START:
            name, k = _read_name(s, i + 1)
            out.append(Interp(name, RefForm.PLAIN, False, i))
            i = k
            continue
        i += 1
    return out
