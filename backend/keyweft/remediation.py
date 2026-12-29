"""User-approved, reversible configuration edits.

Flow: ``propose`` → (user reviews the redacted diff) → ``apply`` with explicit
approval → backup + atomic write → rescan → optional ``undo``.

Safety properties:

* Only two narrowly-scoped edit types exist, each inserting a single line.
  Nothing is ever deleted or rewritten.
* Inserted values are never real secrets: ``NAME=`` (empty) in templates, or
  a ``${NAME}`` interpolation in Compose.
* The target must resolve inside the project root and be one of the
  finding's affected files.
* ``apply`` refuses if the file's sha256 differs from the one captured at
  preview time (concurrent edit detection).
* A backup is written outside the project before the change. ``undo``
  restores it only if the file still matches the post-apply hash.
"""
from __future__ import annotations

import difflib
import os
import re
import secrets
import time
from dataclasses import dataclass
from pathlib import Path

from .limits import DEFAULT_LIMITS
from .models import FileKind
from .parsers import parse
from .models import SourceFile
from .redaction import redact_line
from .safefs import BoundaryError, read_text_capped, resolve_within, secure_mkdir, sha256_bytes

NAME_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,127}$")
PREVIEW_TTL = 600


class RemediationError(Exception):
    pass


@dataclass
class Proposal:
    id: str
    project_id: str
    finding_id: str
    file: str
    before_sha: str
    new_bytes: bytes
    diff: list[dict]
    summary: str
    created: float


_PENDING: dict[str, Proposal] = {}


def _purge() -> None:
    now = time.time()
    for k in [k for k, p in _PENDING.items() if now - p.created > PREVIEW_TTL]:
        _PENDING.pop(k, None)


def propose(root: Path, project_id: str, finding_id: str, fix: dict, affected_files: list[str]) -> Proposal:
    _purge()
    ftype = fix.get("type")
    rel = fix.get("file", "")
    if rel not in affected_files:
        raise RemediationError("Remediation target is not one of the finding's affected files.")
    path = resolve_within(root, rel)
    text, raw = read_text_capped(path, DEFAULT_LIMITS.max_file_bytes)
    newline = "\r\n" if "\r\n" in text else "\n"
    lines = text.splitlines()
    if ftype == "dotenv_append":
        entry = fix.get("entry", "")
        name = entry[:-1] if entry.endswith("=") else ""
        if not NAME_RE.match(name):
            raise RemediationError("Invalid variable name.")
        if any(re.match(rf"^\s*(export\s+)?{re.escape(name)}\s*=", l) for l in lines):
            raise RemediationError(f"{name} is already declared in {rel}.")
        new_lines = lines + ([""] if lines and lines[-1].strip() else []) + [
            "# Added by Keyweft: referenced by other configuration but previously undocumented.", f"{name}="]
    elif ftype == "compose_add_env":
        new_lines = _compose_insert(rel, text, lines, fix)
    else:
        raise RemediationError("This finding has no automatic remediation.")
    new_text = newline.join(new_lines) + (newline if text.endswith(("\n", "\r\n")) or not text else "")
    if ftype == "dotenv_append" and not new_text.endswith(newline):
        new_text += newline
    kind = "dotenv" if ftype == "dotenv_append" else "yaml"
    diff = _diff(lines, new_lines, kind)
    p = Proposal(secrets.token_urlsafe(16), project_id, finding_id, rel, sha256_bytes(raw),
                 new_text.encode("utf-8"), diff, fix.get("summary", ""), time.time())
    _PENDING[p.id] = p
    return p


def _compose_insert(rel: str, text: str, lines: list[str], fix: dict) -> list[str]:
    svc_name = fix.get("service", "")
    entry = fix.get("entry", "")
    m = re.match(r"^([A-Za-z_][A-Za-z0-9_]*)(=|: )\$\{([A-Za-z_][A-Za-z0-9_]*)\}$", entry)
    if not m or m.group(1) != m.group(3):
        raise RemediationError("Invalid Compose entry.")
    sf = SourceFile(rel, FileKind.COMPOSE, len(text), "")
    res = parse(sf, text, DEFAULT_LIMITS)
    if any(i.fatal for i in res.issues):
        raise RemediationError("Compose file no longer parses; refusing to edit.")
    svc = next((s for s in res.facts.get("services", []) if s["name"] == svc_name), None)
    if not svc or not svc.get("env_keys"):
        raise RemediationError("Service has no environment entries to extend.")
    if any(k["name"] == m.group(1) for k in svc["env_keys"]):
        raise RemediationError("Variable is already present in this service.")
    last = max(k["line"] for k in svc["env_keys"])  # 1-based
    anchor = lines[last - 1]
    indent = len(anchor) - len(anchor.lstrip())
    # Skip continuation lines (multi-line values) belonging to the last entry.
    end = last
    while end < len(lines):
        nxt = lines[end]
        if nxt.strip() == "" or (len(nxt) - len(nxt.lstrip())) > indent:
            if nxt.strip() == "":
                break
            end += 1
            continue
        break
    prefix = anchor[:indent]
    if svc["environment_style"] == "list":
        new = f"{prefix}- {m.group(1)}=${{{m.group(1)}}}"
    else:
        new = f"{prefix}{m.group(1)}: ${{{m.group(1)}}}"
    return lines[:end] + [new] + lines[end:]


def _diff(old: list[str], new: list[str], kind: str) -> list[dict]:
    out: list[dict] = []
    sm = difflib.SequenceMatcher(None, old, new)
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "equal":
            # context: up to 3 lines around changes
            span = list(range(i1, i2))
            keep = set(span[:3]) | set(span[-3:]) if len(span) > 6 else set(span)
            for k, idx in enumerate(span):
                if idx in keep:
                    out.append({"op": " ", "old": idx + 1, "new": j1 + k + 1,
                                "text": redact_line(old[idx], kind, False)})
                elif out and out[-1]["op"] != "…":
                    out.append({"op": "…", "old": None, "new": None, "text": ""})
        else:
            for idx in range(i1, i2):
                out.append({"op": "-", "old": idx + 1, "new": None, "text": redact_line(old[idx], kind, False)})
            for idx in range(j1, j2):
                out.append({"op": "+", "old": None, "new": idx + 1, "text": redact_line(new[idx], kind, False)})
    return out


def get_proposal(pid: str) -> Proposal | None:
    _purge()
    return _PENDING.get(pid)


def apply(root: Path, proposal_id: str, approve: bool, backup_dir: Path) -> dict:
    if approve is not True:
        raise RemediationError("Explicit approval is required.")
    p = get_proposal(proposal_id)
    if p is None:
        raise RemediationError("Preview expired or unknown. Generate a new preview.")
    path = resolve_within(root, p.file)
    _text, raw = read_text_capped(path, DEFAULT_LIMITS.max_file_bytes)
    if sha256_bytes(raw) != p.before_sha:
        _PENDING.pop(proposal_id, None)
        raise RemediationError("The file changed after the preview was generated. Review a fresh preview.")
    secure_mkdir(backup_dir)
    backup = backup_dir / f"{int(time.time() * 1000)}-{secrets.token_hex(4)}-{path.name}.bak"
    _write_private(backup, raw)
    tmp = path.with_name(f".{path.name}.keyweft-{secrets.token_hex(4)}.tmp")
    try:
        with open(tmp, "wb") as fh:
            fh.write(p.new_bytes)
        try:
            os.chmod(tmp, os.stat(path).st_mode & 0o777)
        except OSError:
            pass
        os.replace(tmp, path)
    finally:
        if tmp.exists():
            tmp.unlink(missing_ok=True)
    _PENDING.pop(proposal_id, None)
    return {"file": p.file, "before_sha": p.before_sha, "after_sha": sha256_bytes(p.new_bytes),
            "backup": str(backup), "summary": p.summary, "finding_id": p.finding_id}


def undo(root: Path, rel: str, after_sha: str, backup: Path, backup_dir: Path) -> None:
    if not str(Path(os.path.realpath(backup))).startswith(str(Path(os.path.realpath(backup_dir)))):
        raise BoundaryError("Backup is outside the backup directory.")
    path = resolve_within(root, rel)
    _t, raw = read_text_capped(path, DEFAULT_LIMITS.max_file_bytes)
    if sha256_bytes(raw) != after_sha:
        raise RemediationError("The file was modified after the change was applied; undo would discard those edits.")
    with open(backup, "rb") as fh:
        original = fh.read()
    tmp = path.with_name(f".{path.name}.keyweft-{secrets.token_hex(4)}.tmp")
    with open(tmp, "wb") as fh:
        fh.write(original)
    os.replace(tmp, path)


def _write_private(path: Path, data: bytes) -> None:
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0), 0o600)
    with os.fdopen(fd, "wb") as fh:
        fh.write(data)
