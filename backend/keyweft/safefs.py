"""Filesystem boundary enforcement.

Every read or write of project content goes through this module. The rules:

* Project roots are canonicalised (``realpath``) and must be existing
  directories that are not system locations.
* Any path derived from a project (discovered file, API file id, remediation
  target, upload name) is resolved and must stay inside the root, *after*
  symlink resolution.
* Reads are size-capped and decoded defensively; binary files are refused.
"""
from __future__ import annotations

import hashlib
import os
import re
import sys
from pathlib import Path, PurePosixPath


class BoundaryError(Exception):
    """A path escaped (or tried to escape) the authorised project boundary."""


class FileRejected(Exception):
    """A file was refused (too large, binary, unreadable)."""


_POSIX_DENY = ["/", "/etc", "/bin", "/sbin", "/usr", "/lib", "/lib64", "/boot", "/dev", "/proc",
               "/sys", "/var", "/root", "/System", "/Library", "/private", "/opt", "/Applications"]


def _system_roots() -> list[Path]:
    roots: list[Path] = []
    if sys.platform == "win32":
        for var in ("SystemRoot", "ProgramFiles", "ProgramFiles(x86)", "ProgramData", "windir"):
            v = os.environ.get(var)
            if v:
                roots.append(Path(v))
    else:
        roots.extend(Path(p) for p in _POSIX_DENY)
    return roots


def allowed_roots() -> list[Path] | None:
    raw = os.environ.get("KEYWEFT_ALLOWED_ROOTS", "").strip()
    if not raw:
        return None
    return [Path(os.path.realpath(p)) for p in raw.split(os.pathsep) if p.strip()]


def _is_relative_to(child: Path, parent: Path) -> bool:
    try:
        child.relative_to(parent)
        return True
    except ValueError:
        return False


def validate_project_root(raw: str) -> Path:
    """Canonicalise a user-chosen project directory and check it is acceptable."""
    if not raw or "\x00" in raw:
        raise BoundaryError("Project path is empty or invalid.")
    p = Path(os.path.realpath(os.path.expanduser(raw)))
    if not p.exists():
        raise BoundaryError("Project path does not exist.")
    if not p.is_dir():
        raise BoundaryError("Project path is not a directory.")
    # Drive roots / filesystem root
    if p.parent == p:
        raise BoundaryError("Scanning a filesystem root is not allowed.")
    home = Path(os.path.realpath(os.path.expanduser("~")))
    if p == home:
        raise BoundaryError("Scanning your entire home directory is not allowed; choose a project folder.")
    for sysroot in _system_roots():
        sr = Path(os.path.realpath(sysroot))
        if sys.platform != "win32" and str(sr) == "/":
            continue
        if p == sr or _is_relative_to(p, sr):
            # allow /var/folders style temp dirs on macOS? No: keep strict, except /private/tmp-like test dirs below.
            if not _is_temp_dir(p):
                raise BoundaryError("Scanning system directories is not allowed.")
    roots = allowed_roots()
    if roots is not None and not any(p == r or _is_relative_to(p, r) for r in roots):
        raise BoundaryError("Path is outside KEYWEFT_ALLOWED_ROOTS.")
    return p


def _is_temp_dir(p: Path) -> bool:
    import tempfile
    t = Path(os.path.realpath(tempfile.gettempdir()))
    return _is_relative_to(p, t)


_BAD_REL = re.compile(r"(^|[\\/])\.\.([\\/]|$)")


def clean_relative(rel: str) -> str:
    """Validate an untrusted *relative* path string (API ids, upload names)."""
    if not rel or "\x00" in rel or len(rel) > 1024:
        raise BoundaryError("Invalid path.")
    rel = rel.replace("\\", "/")
    if rel.startswith("/") or re.match(r"^[A-Za-z]:", rel) or _BAD_REL.search(rel):
        raise BoundaryError("Path traversal is not allowed.")
    parts = [s for s in PurePosixPath(rel).parts if s not in ("", ".")]
    if not parts:
        raise BoundaryError("Invalid path.")
    return "/".join(parts)


def resolve_within(root: Path, rel: str) -> Path:
    """Resolve ``rel`` under ``root`` (following symlinks) and enforce containment."""
    rel = clean_relative(rel)
    root_real = Path(os.path.realpath(root))
    target = Path(os.path.realpath(root_real / rel))
    if target != root_real and not _is_relative_to(target, root_real):
        raise BoundaryError("Path resolves outside the project.")
    return target


def is_within(root: Path, candidate: Path) -> bool:
    root_real = Path(os.path.realpath(root))
    cand = Path(os.path.realpath(candidate))
    return cand == root_real or _is_relative_to(cand, root_real)


def read_text_capped(path: Path, max_bytes: int) -> tuple[str, bytes]:
    """Read a file with a hard byte cap. Returns (text, raw_bytes)."""
    try:
        st = path.stat()
    except OSError as e:
        raise FileRejected("File could not be read.") from e
    if st.st_size > max_bytes:
        raise FileRejected(f"File exceeds the {max_bytes // 1024} KiB limit.")
    try:
        with open(path, "rb") as fh:
            raw = fh.read(max_bytes + 1)
    except OSError as e:
        raise FileRejected("File could not be read.") from e
    if len(raw) > max_bytes:
        raise FileRejected(f"File exceeds the {max_bytes // 1024} KiB limit.")
    if b"\x00" in raw[:8192]:
        raise FileRejected("Binary file skipped.")
    if raw.startswith(b"\xef\xbb\xbf"):
        raw_text = raw[3:]
    else:
        raw_text = raw
    text = raw_text.decode("utf-8", errors="replace")
    return text, raw


def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def secure_mkdir(path: Path) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    try:
        os.chmod(path, 0o700)
    except OSError:
        pass
    return path
