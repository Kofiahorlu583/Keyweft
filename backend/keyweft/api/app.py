"""FastAPI application: routes and schemas.

All inputs are validated by Pydantic models with explicit bounds. Every
project-scoped route resolves the project first and 404s otherwise, so ids
from one project never reach data in another.
"""
from __future__ import annotations

import csv
import io
import json
import logging
import os
import shutil
import time
from collections import Counter
from pathlib import Path
from typing import Annotated, Literal
from urllib.parse import quote

from fastapi import FastAPI, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse
from pydantic import BaseModel, BeforeValidator, Field, field_validator

from .. import __version__
from ..discovery import classify, discover
from ..limits import DEFAULT_LIMITS
from ..models import FileKind
from ..parsers.source import SOURCE_EXTENSIONS
from ..redaction import (EXTRA_SENSITIVE_TOKENS, configure_sensitive_tokens, install_log_redaction, redact_line,
                         scrub_obj, scrub_text)
from ..remediation import RemediationError, apply as apply_fix, propose, undo as undo_fix
from ..rules import RULE_CATALOG
from ..safefs import (BoundaryError, FileRejected, clean_relative, is_within, read_text_capped, resolve_within,
                      validate_project_root)
from .security import LocalAPIGuard
from .service import Service, default_data_dir

log = logging.getLogger("keyweft")

GLOB_RE = r"^[A-Za-z0-9_\-.*?/\[\]!]{1,200}$"


# ---------------------------------------------------------------- schemas
def _tidy_name(v: object) -> object:
    """Collapse whitespace and line breaks, so a name is never blank or spread over lines."""
    return " ".join(v.split()) if isinstance(v, str) else v


ProjectName = Annotated[str, BeforeValidator(_tidy_name), Field(min_length=1, max_length=80)]


class ProjectCreate(BaseModel):
    name: ProjectName
    source_type: Literal["local", "upload"]
    path: str | None = Field(default=None, max_length=1024)
    include_source: bool = False
    exclude_globs: list[Annotated[str, Field(pattern=GLOB_RE)]] = Field(default_factory=list, max_length=50)


class ProjectPatch(BaseModel):
    name: ProjectName | None = None
    include_source: bool | None = None
    exclude_globs: list[Annotated[str, Field(pattern=GLOB_RE)]] | None = Field(default=None, max_length=50)


class StatusChange(BaseModel):
    status: Literal["open", "resolved", "ignored"]
    note: str = Field(default="", max_length=500)
    exclude_scope: Literal["none", "variable", "rule_variable", "rule"] = "none"


class ExclusionIn(BaseModel):
    rule: str = Field(default="*", pattern=GLOB_RE)
    variable: str = Field(default="*", pattern=GLOB_RE)
    file: str = Field(default="*", pattern=GLOB_RE)
    reason: str = Field(default="", max_length=500)


class ApplyIn(BaseModel):
    proposal_id: str = Field(min_length=8, max_length=64)
    approve: bool


class SettingsIn(BaseModel):
    extra_sensitive_tokens: list[Annotated[str, Field(pattern=r"^[A-Za-z0-9]{2,40}$")]] = Field(default_factory=list, max_length=50)
    scan_retention: int = Field(default=50, ge=5, le=1000)

    @field_validator("extra_sensitive_tokens")
    @classmethod
    def upper(cls, v: list[str]) -> list[str]:
        return sorted({t.upper() for t in v})


# ---------------------------------------------------------------- app factory
def create_app(data_dir: Path | None = None, testing: bool = False) -> FastAPI:
    install_log_redaction()
    data_dir = data_dir or default_data_dir()
    svc = Service(data_dir)
    settings = svc.store.get_setting("settings", {"extra_sensitive_tokens": [], "scan_retention": 50})
    configure_sensitive_tokens(settings.get("extra_sensitive_tokens", []))

    app = FastAPI(title="Keyweft", version=__version__, docs_url="/api/docs" if testing or os.environ.get("KEYWEFT_DEV") else None,
                  redoc_url=None, openapi_url="/api/openapi.json" if testing or os.environ.get("KEYWEFT_DEV") else None)
    app.state.svc = svc
    app.add_middleware(LocalAPIGuard, testing=testing)

    # ------------------------------------------------------------ errors
    @app.exception_handler(RequestValidationError)
    async def _validation(_req: Request, exc: RequestValidationError):
        fields = [".".join(str(p) for p in e.get("loc", [])[1:]) for e in exc.errors()]
        return JSONResponse({"error": "Invalid request.", "code": "validation", "fields": fields}, status_code=422)

    @app.exception_handler(BoundaryError)
    async def _boundary(_req: Request, exc: BoundaryError):
        svc.store.audit("security.boundary_violation", scrub_text(str(exc)))
        return JSONResponse({"error": str(exc), "code": "boundary"}, status_code=400)

    @app.exception_handler(HTTPException)
    async def _http(_req: Request, exc: HTTPException):
        return JSONResponse({"error": str(exc.detail), "code": "http_" + str(exc.status_code)}, status_code=exc.status_code)

    @app.exception_handler(Exception)
    async def _unhandled(_req: Request, exc: Exception):
        log.error("unhandled error: %s", type(exc).__name__)
        return JSONResponse({"error": "Internal error.", "code": "internal"}, status_code=500)

    def project_or_404(pid: str) -> dict:
        p = svc.store.get_project(pid)
        if p is None:
            raise HTTPException(404, "Project not found.")
        return p

    # ------------------------------------------------------------ meta
    @app.get("/api/health")
    def health():
        return {"ok": True, "version": __version__}

    @app.get("/api/meta")
    def meta():
        return {
            "version": __version__, "rules": RULE_CATALOG,
            "limits": {"max_file_kib": DEFAULT_LIMITS.max_file_bytes // 1024,
                       "max_config_files": DEFAULT_LIMITS.max_config_files, "max_depth": DEFAULT_LIMITS.max_depth,
                       "max_total_mib": DEFAULT_LIMITS.max_total_bytes // (1024 * 1024)},
            "token_required": bool(os.environ.get("KEYWEFT_API_TOKEN")),
            "network": "Keyweft makes no outbound network requests.",
        }

    # ------------------------------------------------------------ projects
    @app.get("/api/projects")
    def list_projects():
        out = []
        for p in svc.store.list_projects():
            p["finding_counts"] = svc.store.finding_counts(p["id"])
            last = svc.store.latest_completed_scan(p["id"])
            p["last_scan"] = ({"id": last["id"], "finished_at": last["finished_at"], "summary": last["summary"]}
                              if last else None)
            running = svc.store.running_scan(p["id"])
            p["running_scan_id"] = running["id"] if running else None
            out.append(p)
        return out

    @app.post("/api/projects", status_code=201)
    def create_project(body: ProjectCreate):
        if body.source_type == "local":
            if not body.path:
                raise HTTPException(422, "A folder path is required for local projects.")
            if not os.path.isabs(os.path.expanduser(body.path)):
                # A relative path would be resolved against wherever the server was started.
                raise BoundaryError("Enter an absolute folder path.")
            root = validate_project_root(body.path)
            p = svc.store.create_project(body.name, "local", str(root), str(root), body.include_source, body.exclude_globs)
        else:
            p = svc.store.create_project(body.name, "upload", "", "Uploaded files", body.include_source, body.exclude_globs)
            root = svc.managed_root("upload", p["id"])
            svc.store.update_project(p["id"], root_path=str(root))
            p = svc.store.get_project(p["id"])
        return p

    @app.post("/api/projects/demo", status_code=201)
    def create_demo():
        existing = [p for p in svc.store.list_projects() if p["is_demo"]]
        if existing:
            return existing[0]
        p = svc.create_demo()
        svc.store.audit("project.demo_created", p["name"], p["id"])
        return p

    @app.get("/api/projects/{pid}")
    def get_project(pid: str):
        p = project_or_404(pid)
        p["finding_counts"] = svc.store.finding_counts(pid)
        return p

    @app.patch("/api/projects/{pid}")
    def patch_project(pid: str, body: ProjectPatch):
        project_or_404(pid)
        fields = {k: v for k, v in body.model_dump().items() if v is not None}
        if fields:
            svc.store.update_project(pid, **fields)
            svc.store.audit("project.updated", ", ".join(sorted(fields)), pid)
        return svc.store.get_project(pid)

    @app.delete("/api/projects/{pid}")
    def delete_project(pid: str):
        p = project_or_404(pid)
        if svc.store.running_scan(pid):
            raise HTTPException(409, "Cancel the running scan before deleting the project.")
        svc.delete_project_data(pid)
        svc.store.delete_project(pid)
        svc.store.audit("project.deleted", p["name"])
        return {"deleted": True}

    @app.post("/api/projects/{pid}/upload")
    async def upload(pid: str, files: list[UploadFile] = File(...), paths: list[str] = Form(...)):
        p = project_or_404(pid)
        if p["source_type"] != "upload":
            raise HTTPException(400, "This project scans a local folder; uploads are not accepted.")
        if len(files) != len(paths) or not files:
            raise HTTPException(422, "Each file needs a relative path.")
        if len(files) > 500:
            raise HTTPException(413, "Too many files (max 500).")
        root = svc.managed_root("upload", pid)
        staged: list[tuple[str, bytes]] = []
        rejected: list[dict] = []
        taken: dict[str, str] = {}  # normalised path -> "file" or "dir"
        total = 0
        for f, raw_rel in zip(files, paths):
            try:
                rel = clean_relative(raw_rel)
            except BoundaryError:
                rejected.append({"path": raw_rel[:200], "reason": "Invalid path"})
                continue
            supported = classify(rel) is not None or (p["include_source"] and os.path.splitext(rel)[1].lower() in SOURCE_EXTENSIONS)
            if not supported:
                rejected.append({"path": rel, "reason": "Not a supported configuration file"})
                continue
            data = await f.read(DEFAULT_LIMITS.max_file_bytes + 1)
            if len(data) > DEFAULT_LIMITS.max_file_bytes:
                rejected.append({"path": rel, "reason": "Too large"})
                continue
            if b"\x00" in data[:8192]:
                rejected.append({"path": rel, "reason": "Binary file"})
                continue
            key = os.path.normcase(rel).replace("\\", "/")
            parents = [key[:i] for i, ch in enumerate(key) if ch == "/"]
            if key in taken or any(taken.get(d) == "file" for d in parents):
                rejected.append({"path": rel, "reason": "Conflicts with another file in this upload"})
                continue
            total += len(data)
            if total > DEFAULT_LIMITS.max_total_bytes:
                raise HTTPException(413, "Upload exceeds the total size limit.")
            taken[key] = "file"
            taken.update((d, "dir") for d in parents)
            staged.append((rel, data))
        if not staged:
            # Keep the previous upload intact when nothing usable arrived.
            reasons = ", ".join(sorted({r["reason"].lower() for r in rejected})).capitalize()
            raise HTTPException(422, f"No usable configuration files in this upload. {reasons}. The previous upload was kept.")
        # Replace previous upload atomically-enough: clear then write.
        for child in root.iterdir():
            if child.is_dir():
                shutil.rmtree(child)
            else:
                child.unlink()
        for rel, data in staged:
            target = resolve_within(root, rel) if (root / rel).exists() else _safe_new_path(root, rel)
            target.parent.mkdir(parents=True, exist_ok=True)
            with open(target, "wb") as fh:
                fh.write(data)
            try:
                os.chmod(target, 0o600)
            except OSError:
                pass
        svc.store.audit("project.uploaded", f"{len(staged)} files accepted, {len(rejected)} rejected", pid)
        return {"accepted": [r for r, _ in staged], "rejected": rejected}

    @app.get("/api/projects/{pid}/discover")
    def discover_preview(pid: str):
        p = project_or_404(pid)
        root = svc.root_for(pid)
        d = discover(root, DEFAULT_LIMITS, include_source=False, exclude_globs=p["exclude_globs"])
        return {"files": [{"path": c.rel, "kind": c.kind.value, "role": c.role, "size": c.size} for c in d.files],
                "skipped": d.skipped, "truncated": d.truncated}

    # ------------------------------------------------------------ scans
    @app.post("/api/projects/{pid}/scans", status_code=202)
    def start_scan(pid: str):
        project_or_404(pid)
        try:
            sid = svc.start_scan(pid)
        except RuntimeError as e:
            raise HTTPException(409, str(e))
        return svc.store.get_scan(pid, sid, full=False)

    @app.get("/api/projects/{pid}/scans")
    def list_scans(pid: str, limit: int = Query(50, ge=1, le=200)):
        project_or_404(pid)
        return svc.store.list_scans(pid, limit)

    @app.get("/api/projects/{pid}/scans/{sid}")
    def get_scan(pid: str, sid: str, full: bool = False):
        project_or_404(pid)
        s = svc.store.get_scan(pid, sid, full=full)
        if not s:
            raise HTTPException(404, "Scan not found.")
        return s

    @app.post("/api/projects/{pid}/scans/{sid}/cancel")
    def cancel_scan(pid: str, sid: str):
        project_or_404(pid)
        s = svc.store.get_scan(pid, sid, full=False)
        if not s:
            raise HTTPException(404, "Scan not found.")
        if s["status"] != "running":
            raise HTTPException(409, "Scan is not running.")
        svc.cancel_scan(sid)
        return {"cancelling": True}

    # ------------------------------------------------------------ overview & graph
    @app.get("/api/projects/{pid}/overview")
    def overview(pid: str):
        p = project_or_404(pid)
        last = svc.store.latest_completed_scan(pid)
        open_findings = svc.store.list_findings(pid, status="open")
        file_counts: Counter = Counter()
        for f in open_findings:
            for path in f["affected_files"]:
                file_counts[path] += 1
        sev_counts = Counter(f["severity"] for f in open_findings)
        scans = list(reversed(svc.store.list_scans(pid, 30)))
        trend = [{"id": s["id"], "at": s["started_at"], "health": (s["summary"] or {}).get("health"),
                  "findings": (s["summary"] or {}).get("findings"), "by_severity": (s["summary"] or {}).get("by_severity")}
                 for s in scans if s["status"] == "completed" and s["summary"]]
        from ..engine import SEVERITY_WEIGHTS
        from ..models import Severity
        penalty = sum(SEVERITY_WEIGHTS[Severity(f["severity"])] for f in open_findings)
        return {
            "project": p,
            "last_scan": ({k: last[k] for k in ("id", "status", "started_at", "finished_at", "summary", "duration_ms")}
                          if last else None),
            "files": last["files"] if last else [],
            "open_by_severity": {s: sev_counts.get(s, 0) for s in ("critical", "high", "medium", "low", "info")},
            "health": int(round(100 - min(100.0, penalty))) if last else None,
            "finding_counts": svc.store.finding_counts(pid),
            "most_affected": [{"path": k, "open": v} for k, v in file_counts.most_common(6)],
            "latest_findings": sorted(open_findings, key=lambda f: -f["first_seen"])[:6],
            "trend": trend,
            "recent_scans": svc.store.list_scans(pid, 6),
            "activity": svc.store.list_audit(pid, 12),
        }

    @app.get("/api/projects/{pid}/graph")
    def graph(pid: str):
        project_or_404(pid)
        last = svc.store.latest_completed_scan(pid)
        if not last:
            return {"scan_id": None, "nodes": [], "edges": [], "variables": []}
        open_fps = {f["fingerprint"]: f for f in svc.store.list_findings(pid, status="open")}
        g = last["graph"] or {"nodes": [], "edges": []}
        # Reflect current status: drift only for findings that are still open.
        for e in g["edges"]:
            e["drift"] = [dict(d, id=open_fps[d["finding"]]["id"]) for d in e["drift"] if d["finding"] in open_fps]
        return {"scan_id": last["id"], "nodes": g["nodes"], "edges": g["edges"], "variables": last["variables"] or []}

    # ------------------------------------------------------------ findings
    @app.get("/api/projects/{pid}/findings")
    def list_findings(pid: str, status: str = Query("open", pattern="^(open|resolved|ignored|all)$"),
                      severity: str | None = Query(None, max_length=100), category: str | None = Query(None, max_length=200),
                      q: str | None = Query(None, max_length=120),
                      sort: str = Query("severity", pattern="^(severity|last_seen|first_seen|variable|category|title)$"),
                      dir: str = Query("asc", pattern="^(asc|desc)$"), file: str | None = Query(None, max_length=512)):
        project_or_404(pid)
        sev = [s for s in (severity or "").split(",") if s] or None
        if sev and not set(sev) <= {"critical", "high", "medium", "low", "info"}:
            raise HTTPException(422, "Unknown severity. Use critical, high, medium, low or info.")
        cat = [c for c in (category or "").split(",") if c] or None
        return svc.store.list_findings(pid, status=status, severity=sev, category=cat, q=q, sort=sort,
                                       direction=dir, file=file)

    @app.get("/api/projects/{pid}/findings/{fid}")
    def get_finding(pid: str, fid: str):
        project_or_404(pid)
        f = svc.store.get_finding(pid, fid)
        if not f:
            raise HTTPException(404, "Finding not found.")
        f["remediations"] = [r for r in svc.store.list_remediations(pid) if r["finding_id"] == fid]
        return f

    @app.post("/api/projects/{pid}/findings/{fid}/status")
    def set_status(pid: str, fid: str, body: StatusChange):
        project_or_404(pid)
        f = svc.store.get_finding(pid, fid)
        if not f:
            raise HTTPException(404, "Finding not found.")
        svc.store.set_finding_status(pid, fid, body.status, body.note)
        exclusion = None
        if body.status == "ignored" and body.exclude_scope != "none":
            rule = f["rule"] if body.exclude_scope in ("rule_variable", "rule") else "*"
            variable = f["variable"] if body.exclude_scope in ("variable", "rule_variable") else "*"
            exclusion = svc.store.add_exclusion(pid, rule, variable, "*", body.note or "Ignored from finding")
        svc.store.audit(f"finding.{body.status}", f"{f['title']}" + (f" — {body.note}" if body.note else ""), pid)
        out = svc.store.get_finding(pid, fid)
        out["exclusion"] = exclusion
        return out

    @app.get("/api/projects/{pid}/files/view")
    def view_file(pid: str, path: str = Query(..., max_length=1024)):
        project_or_404(pid)
        root = svc.root_for(pid)
        rel = clean_relative(path)
        cls = classify(rel)
        if cls is None:
            raise HTTPException(400, "Only supported configuration files can be viewed.")
        target = resolve_within(root, rel)
        try:
            text, _raw = read_text_capped(target, DEFAULT_LIMITS.max_file_bytes)
        except FileRejected as e:
            raise HTTPException(400, str(e))
        kind, role, _env = cls
        redact_all = kind == FileKind.DOTENV and role != "template"
        lines = [redact_line(l, kind.value, redact_all) for l in text.splitlines()[:5000]]
        return {"path": rel, "kind": kind.value, "role": role, "lines": lines, "fully_masked": redact_all}

    # ------------------------------------------------------------ remediation
    @app.post("/api/projects/{pid}/findings/{fid}/remediation/preview")
    def preview_fix(pid: str, fid: str):
        project_or_404(pid)
        f = svc.store.get_finding(pid, fid)
        if not f:
            raise HTTPException(404, "Finding not found.")
        if not f.get("fix"):
            raise HTTPException(400, "This finding has no automatic remediation.")
        try:
            prop = propose(svc.root_for(pid), pid, fid, f["fix"], f["affected_files"])
        except (RemediationError, FileRejected) as e:
            raise HTTPException(409, str(e))
        return {"proposal_id": prop.id, "file": prop.file, "summary": prop.summary, "diff": prop.diff,
                "before_sha": prop.before_sha[:12], "expires_in": 600,
                "notes": ["Only one line is added. Nothing is removed.",
                          "No secret value is written. The entry is empty or an interpolation.",
                          "A backup is stored outside the project and the change can be undone."]}

    @app.post("/api/projects/{pid}/remediation/apply")
    def apply_remediation(pid: str, body: ApplyIn):
        project_or_404(pid)
        from ..remediation import get_proposal
        prop = get_proposal(body.proposal_id)
        if prop is None or prop.project_id != pid:
            raise HTTPException(404, "Preview expired or unknown.")
        try:
            rec = apply_fix(svc.root_for(pid), body.proposal_id, body.approve, svc.backup_dir(pid))
        except RemediationError as e:
            raise HTTPException(409, str(e))
        rid = svc.store.add_remediation(pid, rec)
        svc.store.audit("remediation.applied", f"{rec['file']}: {rec['summary']}", pid)
        sid = None
        try:
            sid = svc.start_scan(pid, "remediation")
        except RuntimeError:
            pass
        return {"remediation_id": rid, "file": rec["file"], "rescan_id": sid}

    @app.post("/api/projects/{pid}/remediations/{rid}/undo")
    def undo_remediation(pid: str, rid: str):
        project_or_404(pid)
        rec = svc.store.get_remediation(pid, rid)
        if not rec or rec["status"] != "applied":
            raise HTTPException(404, "Nothing to undo.")
        try:
            undo_fix(svc.root_for(pid), rec["file"], rec["after_sha"], Path(rec["backup_path"]), svc.backup_dir(pid))
        except RemediationError as e:
            raise HTTPException(409, str(e))
        svc.store.set_remediation_status(pid, rid, "undone")
        svc.store.audit("remediation.undone", rec["file"], pid)
        sid = None
        try:
            sid = svc.start_scan(pid, "undo")
        except RuntimeError:
            pass
        return {"undone": True, "rescan_id": sid}

    @app.get("/api/projects/{pid}/remediations")
    def list_remediations(pid: str):
        project_or_404(pid)
        return svc.store.list_remediations(pid)

    # ------------------------------------------------------------ exclusions
    @app.get("/api/projects/{pid}/exclusions")
    def list_exclusions(pid: str):
        project_or_404(pid)
        return svc.store.list_exclusions(pid)

    @app.post("/api/projects/{pid}/exclusions", status_code=201)
    def add_exclusion(pid: str, body: ExclusionIn):
        project_or_404(pid)
        if not any(g.strip("*") for g in (body.rule, body.variable, body.file)):
            raise HTTPException(422, "This would hide every finding. Name a rule, variable or file.")
        return svc.store.add_exclusion(pid, body.rule, body.variable, body.file, body.reason)

    @app.delete("/api/projects/{pid}/exclusions/{eid}")
    def delete_exclusion(pid: str, eid: str):
        project_or_404(pid)
        if not svc.store.delete_exclusion(pid, eid):
            raise HTTPException(404, "Exclusion not found.")
        return {"deleted": True}

    # ------------------------------------------------------------ export
    @app.get("/api/projects/{pid}/export")
    def export(pid: str, format: str = Query("json", pattern="^(json|csv|md)$"),
               status: str = Query("open", pattern="^(open|resolved|ignored|all)$")):
        p = project_or_404(pid)
        rows = svc.store.list_findings(pid, status=status)
        svc.store.audit("findings.exported", f"{format}, {len(rows)} findings", pid)
        fname = f"keyweft-{p['name'].lower().replace(' ', '-')[:40]}.{format}"
        # Header values are ASCII only: a plain fallback name, plus the real one percent-encoded (RFC 6266).
        safe = _safe_filename(fname)
        ascii_name = safe.encode("ascii", "ignore").decode()
        headers = {"Content-Disposition": f"attachment; filename=\"{ascii_name}\"; filename*=UTF-8''{quote(safe)}"}
        if format == "json":
            body = json.dumps(scrub_obj({"project": p["name"], "exported_at": time.time(), "findings": rows}), indent=2)
            return PlainTextResponse(body, media_type="application/json", headers=headers)
        if format == "csv":
            buf = io.StringIO()
            w = csv.writer(buf)
            w.writerow(["severity", "category", "rule", "variable", "title", "status", "files", "remediation"])
            for f in rows:
                w.writerow([_csv_safe(x) for x in (f["severity"], f["category"], f["rule"], f["variable"], f["title"],
                                                   f["status"], " ".join(f["affected_files"]), f["remediation"])])
            return PlainTextResponse(scrub_text(buf.getvalue()), media_type="text/csv", headers=headers)
        lines = [f"# Keyweft findings: {p['name']}", "", f"{len(rows)} {status} findings.", "",
                 "| Severity | Variable | Finding | Files |", "|---|---|---|---|"]
        for f in rows:
            lines.append(f"| {f['severity']} | `{f['variable']}` | {f['title'].replace('|', '/')} | "
                         f"{', '.join(f['affected_files'])} |")
        return PlainTextResponse(scrub_text("\n".join(lines) + "\n"), media_type="text/markdown", headers=headers)

    # ------------------------------------------------------------ audit, notifications, settings
    @app.get("/api/audit")
    def audit(project_id: str | None = Query(None, max_length=40), limit: int = Query(100, ge=1, le=500)):
        if project_id:
            project_or_404(project_id)
        return svc.store.list_audit(project_id, limit)

    @app.get("/api/notifications")
    def notifications(project_id: str | None = Query(None, max_length=40)):
        events = [e for e in svc.store.list_audit(project_id, 40)
                  if e["action"] in ("scan.completed", "scan.failed", "scan.cancelled", "remediation.applied",
                                     "remediation.undone", "project.created", "project.demo_created")]
        return events[:15]

    @app.get("/api/settings")
    def get_settings():
        return svc.store.get_setting("settings", {"extra_sensitive_tokens": [], "scan_retention": 50})

    @app.put("/api/settings")
    def put_settings(body: SettingsIn):
        data = body.model_dump()
        svc.store.set_setting("settings", data)
        configure_sensitive_tokens(data["extra_sensitive_tokens"])
        svc.store.audit("settings.updated", f"secret tokens: {len(EXTRA_SENSITIVE_TOKENS)}, retention: {data['scan_retention']}")
        return data

    @app.delete("/api/data")
    def wipe(confirm: str = Query(..., max_length=20)):
        if confirm != "DELETE":
            raise HTTPException(400, "Pass confirm=DELETE to erase all Keyweft data.")
        for p in svc.store.list_projects():
            svc.delete_project_data(p["id"])
            svc.store.delete_project(p["id"])
        svc.store.x("DELETE FROM audit")
        svc.store.audit("data.erased", "All projects, scans, findings, uploads and backups deleted")
        return {"erased": True}

    # ------------------------------------------------------------ static frontend (single-port mode)
    dist = Path(os.environ.get("KEYWEFT_FRONTEND_DIST", Path(__file__).resolve().parents[3] / "frontend" / "dist"))
    if dist.is_dir():
        @app.get("/{full_path:path}", include_in_schema=False)
        def spa(full_path: str):
            if full_path.startswith("api/"):
                raise HTTPException(404, "Not found.")
            if full_path:
                try:
                    candidate = resolve_within(dist, full_path)
                    if candidate.is_file():
                        # Hashed build assets never change; everything else is revalidated.
                        immutable = full_path.startswith("assets/")
                        return FileResponse(candidate, headers={"Cache-Control": "public, max-age=31536000, immutable" if immutable else "no-cache"})
                except BoundaryError:
                    pass
            return FileResponse(dist / "index.html", headers={"Cache-Control": "no-cache"})

    return app


def _safe_new_path(root: Path, rel: str) -> Path:
    target = root / rel
    # Parent dirs may not exist yet; check containment lexically, then by realpath of nearest parent.
    resolved_parent = Path(os.path.realpath(target.parent if target.parent.exists() else root))
    if not is_within(Path(os.path.realpath(root)), resolved_parent):
        raise BoundaryError("Upload path escapes the project.")
    return target


def _csv_safe(v) -> str:
    s = "" if v is None else str(v)
    return "'" + s if s[:1] in ("=", "+", "-", "@", "\t", "\r") else s  # CSV formula injection


def _safe_filename(s: str) -> str:
    return "".join(c for c in s if c.isalnum() or c in "-_.") or "export"
