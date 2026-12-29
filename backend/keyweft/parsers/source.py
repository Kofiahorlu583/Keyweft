"""Opt-in application source scanning: *where does code read env vars?*

Off by default, because it reads files beyond configuration. When enabled
for a project, it lets the unused-variable rule say "confirmed unused within
scanned scope" instead of only "potentially unused".

Only literal names are recognised. Dynamic lookups (``os.environ[name]``)
cannot be resolved statically and are counted as "dynamic access" so the
unused rule can lower its confidence.
"""
from __future__ import annotations

import re

from ..models import Location, ParseResult, Reference, RefForm, SourceFile

SOURCE_EXTENSIONS = {".py", ".js", ".mjs", ".cjs", ".ts", ".tsx", ".jsx", ".go", ".rb", ".php", ".java", ".kt",
                     ".rs", ".cs", ".ex", ".exs", ".sh"}

N = r"([A-Z_][A-Z0-9_]{1,})"
PATTERNS = [
    re.compile(r"os\.environ\s*\[\s*['\"]" + N + r"['\"]"),
    re.compile(r"os\.(?:environ\.get|getenv)\s*\(\s*['\"]" + N + r"['\"]"),
    re.compile(r"process\.env\." + N + r"\b"),
    re.compile(r"process\.env\s*\[\s*['\"]" + N + r"['\"]"),
    re.compile(r"import\.meta\.env\." + N),
    re.compile(r"os\.(?:Getenv|LookupEnv)\(\s*\"" + N + r"\""),
    re.compile(r"ENV(?:\.fetch)?\s*[\[(]\s*['\"]" + N + r"['\"]"),
    re.compile(r"(?:getenv|env)\s*\(\s*['\"]" + N + r"['\"]"),
    re.compile(r"System\.getenv\(\s*\"" + N + r"\""),
    re.compile(r"Environment\.GetEnvironmentVariable\(\s*\"" + N + r"\""),
    re.compile(r"std::env::var\(\s*\"" + N + r"\""),
    re.compile(r"System\.(?:get_env|fetch_env!?)\(\s*\"" + N + r"\""),
]
DYNAMIC = re.compile(r"os\.environ\s*\[\s*[a-z_]|process\.env\s*\[\s*[a-z_]|os\.getenv\(\s*[a-z_]")


def parse_source(sf: SourceFile, text: str) -> ParseResult:
    res = ParseResult(file=sf)
    dynamic = 0
    for lineno, line in enumerate(text.splitlines(), start=1):
        if len(line) > 2000:
            continue
        if DYNAMIC.search(line):
            dynamic += 1
        if "env" not in line.lower():
            continue
        found = set()
        for rx in PATTERNS:
            for m in rx.finditer(line):
                found.add(m.group(1))
        for name in sorted(found):
            res.references.append(Reference(name, Location(sf.path, lineno, "application code"), RefForm.CODE))
    res.facts["dynamic_env_access"] = dynamic
    return res
