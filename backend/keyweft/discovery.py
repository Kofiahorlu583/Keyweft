"""Configuration file discovery.

Walks the authorised root iteratively (no recursion), never descends into
symlinked directories, and checks that every symlinked *file* resolves inside
the root. Enforces depth, entry and file-count limits.
"""
from __future__ import annotations

import fnmatch
import os
import re
import stat
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from .limits import DENY_FILE_SUFFIXES, SKIP_DIRS, ScanLimits
from .models import DotenvRole, FileKind
from .parsers.source import SOURCE_EXTENSIONS
from .safefs import is_within

TEMPLATE_SUFFIXES = ("example", "sample", "template", "dist", "defaults", "tpl")
COMPOSE_NAMES = {"docker-compose.yml", "docker-compose.yaml", "compose.yml", "compose.yaml"}
COMPOSE_OVERRIDE_RE = re.compile(r"^(docker-)?compose\.[\w.\-]+\.ya?ml$")


@dataclass
class Candidate:
    rel: str
    abspath: Path
    kind: FileKind
    size: int
    role: str = ""
    env_name: str = ""


@dataclass
class DiscoveryResult:
    files: list[Candidate] = field(default_factory=list)
    skipped: list[dict] = field(default_factory=list)   # {path, reason}
    entries_visited: int = 0
    truncated: bool = False


def classify(rel: str) -> tuple[FileKind, str, str] | None:
    """Return (kind, dotenv_role, env_name) for supported configuration files."""
    name = rel.rsplit("/", 1)[-1]
    lower = name.lower()
    parts = rel.split("/")
    if lower == ".env" or lower.startswith(".env.") or lower.endswith(".env"):
        if lower == ".env":
            return FileKind.DOTENV, DotenvRole.LOCAL.value, "local"
        if lower.startswith(".env."):
            suffix = lower[5:]
        else:
            suffix = lower[:-4].strip(".") or "local"
        if suffix in TEMPLATE_SUFFIXES or suffix.endswith(tuple("." + s for s in TEMPLATE_SUFFIXES)):
            return FileKind.DOTENV, DotenvRole.TEMPLATE.value, "example"
        if suffix in ("local",):
            return FileKind.DOTENV, DotenvRole.LOCAL.value, "local"
        if suffix.endswith(".local"):
            suffix = suffix[:-6]
        return FileKind.DOTENV, DotenvRole.ENVIRONMENT.value, suffix
    if lower in COMPOSE_NAMES or COMPOSE_OVERRIDE_RE.match(lower):
        return FileKind.COMPOSE, "", ""
    if lower == "dockerfile" or lower.startswith("dockerfile.") or lower.endswith(".dockerfile"):
        return FileKind.DOCKERFILE, "", ""
    if len(parts) >= 3 and parts[-3] == ".github" and parts[-2] == "workflows" and lower.endswith((".yml", ".yaml")):
        return FileKind.GITHUB_ACTIONS, "", ""
    if lower == ".gitlab-ci.yml" or (lower.endswith((".yml", ".yaml")) and "gitlab-ci" in lower):
        return FileKind.GITLAB_CI, "", ""
    return None


def discover(root: Path, limits: ScanLimits, *, include_source: bool = False,
             exclude_globs: list[str] | None = None,
             cancelled: Callable[[], bool] = lambda: False) -> DiscoveryResult:
    out = DiscoveryResult()
    exclude_globs = exclude_globs or []
    root = Path(os.path.realpath(root))
    stack: list[tuple[Path, int]] = [(root, 0)]
    source_count = 0
    while stack:
        if cancelled():
            break
        d, depth = stack.pop()
        try:
            entries = sorted(os.scandir(d), key=lambda e: e.name)
        except OSError:
            out.skipped.append({"path": _rel(root, d) or ".", "reason": "Directory not readable"})
            continue
        for e in entries:
            out.entries_visited += 1
            if out.entries_visited > limits.max_entries_visited:
                out.truncated = True
                out.skipped.append({"path": "…", "reason": f"Stopped after {limits.max_entries_visited} entries"})
                return out
            rel = _rel(root, Path(e.path))
            if any(fnmatch.fnmatch(rel, g) or fnmatch.fnmatch(e.name, g) for g in exclude_globs):
                continue
            try:
                is_link = e.is_symlink()
                st = e.stat(follow_symlinks=False)
            except OSError:
                continue
            if stat.S_ISDIR(st.st_mode) and not is_link:
                if e.name in SKIP_DIRS:
                    continue
                if depth + 1 > limits.max_depth:
                    out.skipped.append({"path": rel, "reason": f"Deeper than {limits.max_depth} levels"})
                    continue
                stack.append((Path(e.path), depth + 1))
                continue
            if is_link:
                target = Path(os.path.realpath(e.path))
                if not is_within(root, target):
                    if classify(rel):
                        out.skipped.append({"path": rel, "reason": "Symlink points outside the project"})
                    continue
                if target.is_dir():
                    continue  # never descend through directory symlinks (prevents loops)
                try:
                    st = target.stat()
                except OSError:
                    continue
            if not stat.S_ISREG(st.st_mode):
                continue
            if e.name.lower().endswith(DENY_FILE_SUFFIXES):
                continue
            cls = classify(rel)
            if cls is None:
                if include_source and os.path.splitext(e.name)[1].lower() in SOURCE_EXTENSIONS:
                    if source_count >= limits.max_source_files:
                        continue
                    if st.st_size > limits.max_source_bytes:
                        continue
                    source_count += 1
                    out.files.append(Candidate(rel, Path(e.path), FileKind.SOURCE, st.st_size))
                continue
            kind, role, env_name = cls
            if st.st_size > limits.max_file_bytes:
                out.skipped.append({"path": rel, "reason": f"Larger than {limits.max_file_bytes // 1024} KiB"})
                continue
            if sum(1 for f in out.files if f.kind != FileKind.SOURCE) >= limits.max_config_files:
                out.truncated = True
                out.skipped.append({"path": rel, "reason": f"Config file limit ({limits.max_config_files}) reached"})
                continue
            out.files.append(Candidate(rel, Path(e.path), kind, st.st_size, role, env_name))
    out.files.sort(key=lambda c: (c.kind != FileKind.DOTENV, c.rel))
    return out


def _rel(root: Path, p: Path) -> str:
    try:
        return p.relative_to(root).as_posix()
    except ValueError:
        return p.name
