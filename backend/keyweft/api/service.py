"""Application services: project roots, scan execution, data lifecycle."""
from __future__ import annotations

import logging
import os
import shutil
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from ..engine import ScanCancelled, ScanOptions, run_scan
from ..redaction import scrub_text
from ..rules import Exclusion
from ..safefs import BoundaryError, is_within, secure_mkdir, validate_project_root
from ..store import Store

log = logging.getLogger("keyweft")

SAMPLE_REPO = Path(__file__).resolve().parent.parent / "sample_repo"


def default_data_dir() -> Path:
    """Where Keyweft keeps its database, managed copies and backups.

    KEYWEFT_DATA_DIR wins. Otherwise the platform's per-user data location is
    used, which also keeps paths short enough for Windows' 260-character limit.
    """
    env = os.environ.get("KEYWEFT_DATA_DIR")
    if env:
        return Path(env)
    if os.name == "nt":
        base = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
        return Path(base) / "Keyweft"
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "Keyweft"
    xdg = os.environ.get("XDG_DATA_HOME") or str(Path.home() / ".local" / "share")
    return Path(xdg) / "keyweft"


class Service:
    def __init__(self, data_dir: Path):
        self.data_dir = secure_mkdir(Path(os.path.realpath(data_dir)))
        self.uploads = secure_mkdir(self.data_dir / "uploads")
        self.workspaces = secure_mkdir(self.data_dir / "workspaces")
        self.backups = secure_mkdir(self.data_dir / "backups")
        self.store = Store(self.data_dir / "keyweft.db")
        self.store.fail_stale_scans()
        self.pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix="kw-scan")
        self.cancel_flags: dict[str, threading.Event] = {}
        self._start_lock = threading.Lock()

    # ------------------------------------------------------------------ roots
    def root_for(self, project_id: str) -> Path:
        rows = self.store.q("SELECT root_path, source_type FROM projects WHERE id = ?", (project_id,))
        if not rows:
            raise KeyError(project_id)
        root = Path(rows[0]["root_path"])
        if rows[0]["source_type"] in ("upload", "demo"):
            # Managed copies must stay under our data directory.
            if not is_within(self.data_dir, root):
                raise BoundaryError("Managed project root escaped the data directory.")
            return root
        return validate_project_root(str(root))

    def managed_root(self, kind: str, project_id: str) -> Path:
        base = self.uploads if kind == "upload" else self.workspaces
        return secure_mkdir(base / project_id)

    def backup_dir(self, project_id: str) -> Path:
        return secure_mkdir(self.backups / project_id)

    def create_demo(self) -> dict:
        p = self.store.create_project("Acme Orders API (demo)", "demo", "", "Demo workspace · sample repository",
                                      include_source=True, exclude_globs=[], is_demo=True)
        try:
            root = self.managed_root("demo", p["id"])
            shutil.copytree(SAMPLE_REPO, root, dirs_exist_ok=True)
            self.store.update_project(p["id"], root_path=str(root))
        except Exception:
            # Leave no half-created demo behind.
            self.delete_project_data(p["id"])
            self.store.delete_project(p["id"])
            raise
        return self.store.get_project(p["id"])  # type: ignore[return-value]

    def delete_project_data(self, project_id: str) -> None:
        for base in (self.uploads, self.workspaces, self.backups):
            target = base / project_id
            if target.exists() and is_within(base, target):
                shutil.rmtree(target, ignore_errors=True)

    # ------------------------------------------------------------------ scans
    def start_scan(self, project_id: str, trigger: str = "manual") -> str:
        with self._start_lock:
            if self.store.running_scan(project_id):
                raise RuntimeError("A scan is already running for this project.")
            sid = self.store.create_scan(project_id, trigger)
            self.cancel_flags[sid] = threading.Event()
        self.store.audit("scan.started", f"{sid} ({trigger})", project_id)
        self.pool.submit(self._run, project_id, sid)
        return sid

    def cancel_scan(self, sid: str) -> bool:
        ev = self.cancel_flags.get(sid)
        if ev:
            ev.set()
            return True
        return False

    def run_scan_sync(self, project_id: str, trigger: str = "manual") -> str:
        """Used by tests and the CLI-compatible path: start and wait."""
        sid = self.start_scan(project_id, trigger)
        deadline = time.time() + 60
        while time.time() < deadline:
            s = self.store.get_scan(project_id, sid, full=False)
            if s and s["status"] != "running":
                return sid
            time.sleep(0.02)
        raise TimeoutError("scan timed out")

    def _run(self, project_id: str, sid: str) -> None:
        ev = self.cancel_flags[sid]
        store = self.store
        last = [0.0]

        def progress(stage: str, msg: str, pct: float) -> None:
            now = time.time()
            if now - last[0] > 0.05 or pct >= 1.0:
                last[0] = now
                store.update_scan(sid, stage=stage, message=scrub_text(msg), progress=round(pct, 3))

        try:
            project = store.get_project(project_id)
            if project is None:
                raise KeyError(project_id)
            root = self.root_for(project_id)
            exclusions = [Exclusion(e["rule"], e["variable"], e["file"], e["reason"])
                          for e in store.list_exclusions(project_id)]
            opts = ScanOptions(include_source=project["include_source"], exclude_globs=project["exclude_globs"],
                               exclusions=exclusions)
            # Small artificial floor so progress is perceivable on tiny repos.
            out = run_scan(root, opts, progress, ev.is_set)
            findings = [f.to_dict() for f in out.findings]
            new, resolved, reopened = store.sync_findings(project_id, sid, findings)
            summary = dict(out.summary)
            summary.update({"new": new, "resolved": resolved, "reopened": reopened})
            store.update_scan(sid, status="completed", finished_at=time.time(), stage="done", message="Scan complete",
                              progress=1.0, summary=summary, files=out.files, skipped=out.skipped,
                              issues=[{"file": i.file, "line": i.line, "message": i.message, "fatal": i.fatal}
                                      for i in out.issues],
                              graph=out.graph, variables=out.variables, new_findings=new, resolved_findings=resolved)
            store.update_project(project_id, last_scan_id=sid)
            store.audit("scan.completed",
                        f"{summary['files']} files · {summary['findings']} findings · {new} new · {resolved} resolved",
                        project_id)
        except ScanCancelled:
            store.update_scan(sid, status="cancelled", finished_at=time.time(), message="Cancelled by user")
            store.audit("scan.cancelled", sid, project_id)
        except BoundaryError as e:
            store.update_scan(sid, status="failed", finished_at=time.time(), error=str(e))
            store.audit("scan.failed", "Project path rejected", project_id)
        except Exception as e:  # never leak internals or values
            log.exception("scan failed")
            store.update_scan(sid, status="failed", finished_at=time.time(),
                              error=scrub_text(f"Scan failed: {type(e).__name__}"))
            store.audit("scan.failed", type(e).__name__, project_id)
        finally:
            self.cancel_flags.pop(sid, None)
