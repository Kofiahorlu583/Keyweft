"""SQLite persistence. Parameterised queries only; every read is project-scoped.

Stored: project metadata, scan summaries, discovered file metadata (paths,
sizes, hashes), variable *names* and roles, findings (already value-free),
exclusions, remediation records, audit events.

Never stored: variable values, file contents (except user uploads and
remediation backups, which live in ``data/`` and are deleted with the
project).
"""
from __future__ import annotations

import json
import secrets
import sqlite3
import threading
import time
from pathlib import Path
from typing import Any

SCHEMA_VERSION = 1

SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS projects (
  id TEXT PRIMARY KEY, name TEXT NOT NULL, source_type TEXT NOT NULL, root_path TEXT NOT NULL,
  display_path TEXT NOT NULL, include_source INTEGER NOT NULL DEFAULT 0, exclude_globs TEXT NOT NULL DEFAULT '[]',
  is_demo INTEGER NOT NULL DEFAULT 0, created_at REAL NOT NULL, updated_at REAL NOT NULL, last_scan_id TEXT
);
CREATE TABLE IF NOT EXISTS scans (
  id TEXT PRIMARY KEY, project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
  status TEXT NOT NULL, trigger TEXT NOT NULL DEFAULT 'manual', started_at REAL NOT NULL, finished_at REAL,
  stage TEXT, message TEXT, progress REAL NOT NULL DEFAULT 0,
  summary TEXT, files TEXT, skipped TEXT, issues TEXT, graph TEXT, variables TEXT, error TEXT,
  new_findings INTEGER NOT NULL DEFAULT 0, resolved_findings INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_scans_project ON scans(project_id, started_at DESC);
CREATE TABLE IF NOT EXISTS findings (
  id TEXT PRIMARY KEY, project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
  fingerprint TEXT NOT NULL, rule TEXT NOT NULL, category TEXT NOT NULL, severity TEXT NOT NULL,
  title TEXT NOT NULL, variable TEXT NOT NULL, status TEXT NOT NULL, resolution TEXT, status_note TEXT,
  first_seen REAL NOT NULL, last_seen REAL NOT NULL, first_scan_id TEXT, last_scan_id TEXT,
  status_changed_at REAL, data TEXT NOT NULL, UNIQUE(project_id, fingerprint)
);
CREATE INDEX IF NOT EXISTS idx_findings_project ON findings(project_id, status);
CREATE TABLE IF NOT EXISTS exclusions (
  id TEXT PRIMARY KEY, project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
  rule TEXT NOT NULL, variable TEXT NOT NULL, file TEXT NOT NULL, reason TEXT NOT NULL, created_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS remediations (
  id TEXT PRIMARY KEY, project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
  finding_id TEXT, file TEXT NOT NULL, before_sha TEXT NOT NULL, after_sha TEXT NOT NULL, backup_path TEXT NOT NULL,
  summary TEXT NOT NULL, status TEXT NOT NULL, created_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS audit (
  id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL NOT NULL, project_id TEXT, action TEXT NOT NULL, detail TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
"""

FINDING_SORTS = {"severity": "CASE severity WHEN 'critical' THEN 0 WHEN 'high' THEN 1 WHEN 'medium' THEN 2 "
                             "WHEN 'low' THEN 3 ELSE 4 END",
                 "last_seen": "last_seen", "first_seen": "first_seen", "variable": "variable",
                 "category": "category", "title": "title"}


def new_id(prefix: str) -> str:
    return f"{prefix}_{secrets.token_hex(6)}"


class Store:
    def __init__(self, db_path: Path):
        self.path = db_path
        db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._db = sqlite3.connect(str(db_path), check_same_thread=False, isolation_level=None)
        self._db.row_factory = sqlite3.Row
        self._db.execute("PRAGMA foreign_keys = ON")
        self._db.execute("PRAGMA journal_mode = WAL")
        self._db.executescript(SCHEMA)
        self._db.execute("INSERT OR IGNORE INTO meta(key, value) VALUES ('schema_version', ?)", (str(SCHEMA_VERSION),))
        try:
            import os
            os.chmod(db_path, 0o600)
        except OSError:
            pass

    # ------------------------------------------------------------------ helpers
    def q(self, sql: str, args: tuple = ()) -> list[sqlite3.Row]:
        with self._lock:
            return self._db.execute(sql, args).fetchall()

    def x(self, sql: str, args: tuple = ()) -> int:
        with self._lock:
            return self._db.execute(sql, args).rowcount

    def tx(self):
        return _Tx(self)

    def audit(self, action: str, detail: str, project_id: str | None = None) -> None:
        self.x("INSERT INTO audit(ts, project_id, action, detail) VALUES (?,?,?,?)", (time.time(), project_id, action, detail))

    # ------------------------------------------------------------------ projects
    def create_project(self, name: str, source_type: str, root_path: str, display_path: str,
                       include_source: bool, exclude_globs: list[str], is_demo: bool = False) -> dict:
        pid = new_id("prj")
        now = time.time()
        self.x("INSERT INTO projects(id,name,source_type,root_path,display_path,include_source,exclude_globs,is_demo,"
               "created_at,updated_at) VALUES (?,?,?,?,?,?,?,?,?,?)",
               (pid, name, source_type, root_path, display_path, int(include_source), json.dumps(exclude_globs),
                int(is_demo), now, now))
        self.audit("project.created", f"{name} ({source_type})", pid)
        return self.get_project(pid)  # type: ignore[return-value]

    def get_project(self, pid: str) -> dict | None:
        rows = self.q("SELECT * FROM projects WHERE id = ?", (pid,))
        return _project(rows[0]) if rows else None

    def list_projects(self) -> list[dict]:
        return [_project(r) for r in self.q("SELECT * FROM projects ORDER BY is_demo DESC, created_at ASC")]

    def update_project(self, pid: str, **fields: Any) -> None:
        allowed = {"name", "include_source", "exclude_globs", "last_scan_id", "root_path", "display_path"}
        sets, args = [], []
        for k, v in fields.items():
            if k not in allowed:
                raise ValueError(k)
            sets.append(f"{k} = ?")
            args.append(json.dumps(v) if k == "exclude_globs" else int(v) if k == "include_source" else v)
        sets.append("updated_at = ?")
        args.append(time.time())
        # Column names come only from the allow-list above; values are bound parameters.
        self.x(f"UPDATE projects SET {', '.join(sets)} WHERE id = ?", (*args, pid))  # nosec B608

    def delete_project(self, pid: str) -> None:
        self.x("DELETE FROM projects WHERE id = ?", (pid,))
        self.audit("project.deleted", pid, None)

    # ------------------------------------------------------------------ scans
    def create_scan(self, pid: str, trigger: str = "manual") -> str:
        sid = new_id("scn")
        self.x("INSERT INTO scans(id, project_id, status, trigger, started_at, stage, message, progress) "
               "VALUES (?,?,?,?,?,?,?,0)", (sid, pid, "running", trigger, time.time(), "queued", "Queued"))
        return sid

    def update_scan(self, sid: str, **fields: Any) -> None:
        json_cols = {"summary", "files", "skipped", "issues", "graph", "variables"}
        allowed = json_cols | {"status", "finished_at", "stage", "message", "progress", "error", "new_findings",
                               "resolved_findings"}
        sets, args = [], []
        for k, v in fields.items():
            if k not in allowed:
                raise ValueError(k)
            sets.append(f"{k} = ?")
            args.append(json.dumps(v) if k in json_cols else v)
        # Column names come only from the allow-list above; values are bound parameters.
        self.x(f"UPDATE scans SET {', '.join(sets)} WHERE id = ?", (*args, sid))  # nosec B608

    def get_scan(self, pid: str, sid: str, full: bool = True) -> dict | None:
        rows = self.q("SELECT * FROM scans WHERE id = ? AND project_id = ?", (sid, pid))
        return _scan(rows[0], full) if rows else None

    def list_scans(self, pid: str, limit: int = 50) -> list[dict]:
        return [_scan(r, False) for r in self.q(
            "SELECT * FROM scans WHERE project_id = ? ORDER BY started_at DESC LIMIT ?", (pid, limit))]

    def latest_completed_scan(self, pid: str) -> dict | None:
        rows = self.q("SELECT * FROM scans WHERE project_id = ? AND status = 'completed' "
                      "ORDER BY started_at DESC LIMIT 1", (pid,))
        return _scan(rows[0], True) if rows else None

    def running_scan(self, pid: str) -> dict | None:
        rows = self.q("SELECT * FROM scans WHERE project_id = ? AND status = 'running' LIMIT 1", (pid,))
        return _scan(rows[0], False) if rows else None

    def fail_stale_scans(self) -> None:
        self.x("UPDATE scans SET status='failed', error='Interrupted (server restarted)', finished_at=? "
               "WHERE status='running'", (time.time(),))

    # ------------------------------------------------------------------ findings
    def sync_findings(self, pid: str, sid: str, findings: list[dict]) -> tuple[int, int, int]:
        """Upsert this scan's findings; auto-resolve open ones no longer detected.
        Returns (new, resolved, reopened)."""
        now = time.time()
        new = resolved = reopened = 0
        with self._lock:
            cur = self._db
            cur.execute("BEGIN")
            try:
                existing = {r["fingerprint"]: r for r in cur.execute(
                    "SELECT * FROM findings WHERE project_id = ?", (pid,)).fetchall()}
                seen = set()
                for f in findings:
                    fp = f["fingerprint"]
                    seen.add(fp)
                    row = existing.get(fp)
                    if row is None:
                        cur.execute(
                            "INSERT INTO findings(id,project_id,fingerprint,rule,category,severity,title,variable,status,"
                            "first_seen,last_seen,first_scan_id,last_scan_id,status_changed_at,data) "
                            "VALUES (?,?,?,?,?,?,?,?,'open',?,?,?,?,?,?)",
                            (new_id("fnd"), pid, fp, f["rule"], f["category"], f["severity"], f["title"], f["variable"],
                             now, now, sid, sid, now, json.dumps(f)))
                        new += 1
                    else:
                        status, resolution = row["status"], row["resolution"]
                        if status == "resolved":
                            status, resolution = "open", "regressed"
                            reopened += 1
                        cur.execute("UPDATE findings SET severity=?, title=?, data=?, last_seen=?, last_scan_id=?, "
                                    "status=?, resolution=?, status_changed_at=CASE WHEN status != ? THEN ? "
                                    "ELSE status_changed_at END WHERE id = ?",
                                    (f["severity"], f["title"], json.dumps(f), now, sid, status, resolution, status,
                                     now, row["id"]))
                for fp, row in existing.items():
                    if fp not in seen and row["status"] == "open":
                        cur.execute("UPDATE findings SET status='resolved', resolution='no_longer_detected', "
                                    "status_changed_at=? WHERE id = ?", (now, row["id"]))
                        resolved += 1
                cur.execute("COMMIT")
            except Exception:
                cur.execute("ROLLBACK")
                raise
        return new, resolved, reopened

    def list_findings(self, pid: str, *, status: str | None = None, severity: list[str] | None = None,
                      category: list[str] | None = None, q: str | None = None, sort: str = "severity",
                      direction: str = "asc", file: str | None = None) -> list[dict]:
        sql = "SELECT * FROM findings WHERE project_id = ?"
        args: list[Any] = [pid]
        if status and status != "all":
            sql += " AND status = ?"
            args.append(status)
        if severity:
            sql += f" AND severity IN ({','.join('?' * len(severity))})"
            args.extend(severity)
        if category:
            sql += f" AND category IN ({','.join('?' * len(category))})"
            args.extend(category)
        order = FINDING_SORTS.get(sort, FINDING_SORTS["severity"])
        dir_sql = "DESC" if direction == "desc" else "ASC"
        sql += f" ORDER BY {order} {dir_sql}, variable ASC"
        rows = [_finding(r) for r in self.q(sql, tuple(args))]
        if file:
            rows = [r for r in rows if file in r["affected_files"]]
        if q:
            # Matched here rather than with LIKE on the stored JSON, where field names match too.
            needle = q.lower()
            rows = [r for r in rows if needle in "\n".join(
                [r["variable"], r["title"], r["rule"], r["category"], *(r["affected_files"] or [])]).lower()]
        return rows

    def get_finding(self, pid: str, fid: str) -> dict | None:
        rows = self.q("SELECT * FROM findings WHERE id = ? AND project_id = ?", (fid, pid))
        return _finding(rows[0]) if rows else None

    def set_finding_status(self, pid: str, fid: str, status: str, note: str = "") -> bool:
        resolution = {"resolved": "manual", "ignored": "ignored", "open": None}[status]
        n = self.x("UPDATE findings SET status=?, resolution=?, status_note=?, status_changed_at=? "
                   "WHERE id=? AND project_id=?", (status, resolution, note[:500], time.time(), fid, pid))
        return n > 0

    def finding_counts(self, pid: str) -> dict:
        out = {"open": 0, "resolved": 0, "ignored": 0}
        for r in self.q("SELECT status, COUNT(*) c FROM findings WHERE project_id=? GROUP BY status", (pid,)):
            out[r["status"]] = r["c"]
        return out

    # ------------------------------------------------------------------ exclusions
    def add_exclusion(self, pid: str, rule: str, variable: str, file: str, reason: str) -> dict:
        eid = new_id("exc")
        self.x("INSERT INTO exclusions(id,project_id,rule,variable,file,reason,created_at) VALUES (?,?,?,?,?,?,?)",
               (eid, pid, rule, variable, file, reason[:500], time.time()))
        self.audit("exclusion.added", f"rule={rule} variable={variable} file={file}", pid)
        return {"id": eid, "rule": rule, "variable": variable, "file": file, "reason": reason}

    def list_exclusions(self, pid: str) -> list[dict]:
        return [dict(r) for r in self.q("SELECT * FROM exclusions WHERE project_id=? ORDER BY created_at", (pid,))]

    def delete_exclusion(self, pid: str, eid: str) -> bool:
        ok = self.x("DELETE FROM exclusions WHERE id=? AND project_id=?", (eid, pid)) > 0
        if ok:
            self.audit("exclusion.removed", eid, pid)
        return ok

    # ------------------------------------------------------------------ remediations
    def add_remediation(self, pid: str, rec: dict) -> str:
        rid = new_id("rem")
        self.x("INSERT INTO remediations(id,project_id,finding_id,file,before_sha,after_sha,backup_path,summary,status,"
               "created_at) VALUES (?,?,?,?,?,?,?,?,'applied',?)",
               (rid, pid, rec["finding_id"], rec["file"], rec["before_sha"], rec["after_sha"], rec["backup"],
                rec["summary"], time.time()))
        return rid

    def get_remediation(self, pid: str, rid: str) -> dict | None:
        rows = self.q("SELECT * FROM remediations WHERE id=? AND project_id=?", (rid, pid))
        return dict(rows[0]) if rows else None

    def list_remediations(self, pid: str) -> list[dict]:
        return [{k: r[k] for k in r.keys() if k != "backup_path"} for r in
                self.q("SELECT * FROM remediations WHERE project_id=? ORDER BY created_at DESC", (pid,))]

    def set_remediation_status(self, pid: str, rid: str, status: str) -> None:
        self.x("UPDATE remediations SET status=? WHERE id=? AND project_id=?", (status, rid, pid))

    # ------------------------------------------------------------------ audit / settings
    def list_audit(self, pid: str | None = None, limit: int = 100) -> list[dict]:
        if pid:
            rows = self.q("SELECT * FROM audit WHERE project_id=? OR project_id IS NULL ORDER BY id DESC LIMIT ?", (pid, limit))
        else:
            rows = self.q("SELECT * FROM audit ORDER BY id DESC LIMIT ?", (limit,))
        return [dict(r) for r in rows]

    def get_setting(self, key: str, default: Any = None) -> Any:
        rows = self.q("SELECT value FROM settings WHERE key=?", (key,))
        return json.loads(rows[0]["value"]) if rows else default

    def set_setting(self, key: str, value: Any) -> None:
        self.x("INSERT INTO settings(key,value) VALUES (?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
               (key, json.dumps(value)))


class _Tx:
    def __init__(self, s: Store):
        self.s = s

    def __enter__(self):
        self.s._lock.acquire()
        self.s._db.execute("BEGIN")
        return self.s._db

    def __exit__(self, et, ev, tb):
        try:
            self.s._db.execute("ROLLBACK" if et else "COMMIT")
        finally:
            self.s._lock.release()


def _project(r: sqlite3.Row) -> dict:
    d = dict(r)
    d["exclude_globs"] = json.loads(d["exclude_globs"])
    d["include_source"] = bool(d["include_source"])
    d["is_demo"] = bool(d["is_demo"])
    d.pop("root_path", None)  # absolute paths stay server-side; UI shows display_path
    return d


def _scan(r: sqlite3.Row, full: bool) -> dict:
    d = dict(r)
    for k in ("summary", "files", "skipped", "issues", "graph", "variables"):
        if not full and k not in ("summary",):
            d.pop(k, None)
            continue
        d[k] = json.loads(d[k]) if d.get(k) else None
    if d["finished_at"]:
        d["duration_ms"] = int((d["finished_at"] - d["started_at"]) * 1000)
    return d


def _finding(r: sqlite3.Row) -> dict:
    data = json.loads(r["data"])
    return {
        "id": r["id"], "fingerprint": r["fingerprint"], "rule": r["rule"], "category": r["category"],
        "severity": r["severity"], "title": r["title"], "variable": r["variable"], "status": r["status"],
        "resolution": r["resolution"], "status_note": r["status_note"], "first_seen": r["first_seen"],
        "last_seen": r["last_seen"], "first_scan_id": r["first_scan_id"], "last_scan_id": r["last_scan_id"],
        "status_changed_at": r["status_changed_at"],
        **{k: data.get(k) for k in ("explanation", "impact", "remediation", "locations", "affected_files", "evidence",
                                    "confidence", "environment", "fix", "tags")},
    }
