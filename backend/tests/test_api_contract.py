"""API contract: boundary values, equivalence classes, status transitions and unknown ids."""
import csv
import io
import itertools

import pytest
from test_api import FAKE_SECRET, H, client, make_local, scan, wait_scan  # noqa: F401

VALID = {"name": "p", "source_type": "upload"}


@pytest.fixture
def demo(client):
    p = client.post("/api/projects/demo", headers=H).json()
    scan(client, p["id"])
    return p["id"]


def findings(client, pid, **params):
    r = client.get(f"/api/projects/{pid}/findings", params=params)
    assert r.status_code == 200, r.text
    return r.json()


# ------------------------------------------------------------- boundary values
@pytest.mark.parametrize("change,status", [
    ({"name": "x"}, 201), ({"name": "x" * 80}, 201), ({"name": "x" * 81}, 422), ({"name": None}, 422),
    ({"source_type": "git"}, 422), ({"source_type": "local"}, 422),
    ({"exclude_globs": ["a/*"] * 50}, 201), ({"exclude_globs": ["a/*"] * 51}, 422),
    ({"exclude_globs": ["x" * 200]}, 201), ({"exclude_globs": ["x" * 201]}, 422), ({"exclude_globs": ["a;rm"]}, 422),
])
def test_create_project_boundaries(client, change, status):
    assert client.post("/api/projects", json={**VALID, **change}, headers=H).status_code == status


@pytest.mark.parametrize("body,status", [
    ({"scan_retention": 4}, 422), ({"scan_retention": 5}, 200), ({"scan_retention": 1000}, 200), ({"scan_retention": 1001}, 422),
    ({"extra_sensitive_tokens": ["A"]}, 422), ({"extra_sensitive_tokens": ["AB"]}, 200),
    ({"extra_sensitive_tokens": ["A" * 40]}, 200), ({"extra_sensitive_tokens": ["A" * 41]}, 422),
    ({"extra_sensitive_tokens": ["A B"]}, 422), ({"extra_sensitive_tokens": ["AB"] * 51}, 422),
])
def test_settings_boundaries(client, body, status):
    try:
        assert client.put("/api/settings", json=body, headers=H).status_code == status
    finally:
        client.put("/api/settings", json={}, headers=H)  # the token list is process-wide


@pytest.mark.parametrize("size,status", [(0, 200), (1024 * 1024, 200), (1024 * 1024 + 1, 422)])
def test_upload_file_size_boundary(client, size, status):
    pid = client.post("/api/projects", json=VALID, headers=H).json()["id"]
    r = client.post(f"/api/projects/{pid}/upload", files=[("files", (".env", b"#" * size))], data={"paths": [".env"]}, headers=H)
    assert r.status_code == status


def test_upload_total_size_and_count_limits(client):
    pid = client.post("/api/projects", json=VALID, headers=H).json()["id"]

    def send(n, size):
        names = [f"s{i}/.env" for i in range(n)]
        return client.post(f"/api/projects/{pid}/upload", files=[("files", (".env", b"#" * size)) for _ in names],
                           data={"paths": names}, headers=H).status_code
    assert send(8, 1024 * 1024) == 200
    assert send(9, 1024 * 1024) == 413
    assert send(500, 1) == 200
    assert send(501, 1) == 413


@pytest.mark.parametrize("params,status", [
    ({"q": "x" * 120}, 200), ({"q": "x" * 121}, 422), ({"status": "closed"}, 422), ({"sort": "id"}, 422), ({"dir": "up"}, 422),
])
def test_findings_query_boundaries(client, demo, params, status):
    assert client.get(f"/api/projects/{demo}/findings", params=params).status_code == status


@pytest.mark.parametrize("limit,status", [(0, 422), (1, 200), (500, 200), (501, 422)])
def test_audit_limit_boundaries(client, limit, status):
    assert client.get("/api/audit", params={"limit": limit}).status_code == status


# ------------------------------------------------------------- search, filter, sort
def test_filters_combine_and_partition(client, demo):
    every = findings(client, demo)
    by_sev = {s: findings(client, demo, severity=s) for s in ("critical", "high", "medium", "low", "info")}
    assert sum(map(len, by_sev.values())) == len(every)
    assert all(f["severity"] == s for s, fs in by_sev.items() for f in fs)
    both = findings(client, demo, severity="high,medium")
    assert len(both) == len(by_sev["high"]) + len(by_sev["medium"])
    category = every[0]["category"]
    assert all(f["category"] == category for f in findings(client, demo, category=category))
    path = every[0]["affected_files"][0]
    assert all(path in f["affected_files"] for f in findings(client, demo, file=path))


@pytest.mark.parametrize("q", ["%", "_%_", "' OR 1=1 --", "\\"])
def test_search_treats_sql_characters_as_text(client, demo, q):
    assert findings(client, demo, q=q) == []


@pytest.mark.parametrize("q", ["jwt_secret", "compose", "missing.compose"])
def test_search_covers_variable_title_rule_and_files(client, demo, q):
    hits = findings(client, demo, q=q)
    assert hits
    assert all(q in " ".join([f["variable"], f["title"], f["rule"], f["category"], *f["affected_files"]]).lower() for f in hits)


@pytest.mark.parametrize("sort", ["variable", "category", "title", "first_seen", "last_seen"])
def test_sort_directions_mirror_each_other(client, demo, sort):
    up = [f[sort] for f in findings(client, demo, sort=sort, dir="asc")]
    down = [f[sort] for f in findings(client, demo, sort=sort, dir="desc")]
    key = (lambda v: v.lower()) if isinstance(up[0], str) else None
    assert sorted(up, key=key) == sorted(down, key=key)
    assert [key(v) if key else v for v in up] == sorted([key(v) if key else v for v in up])
    assert [key(v) if key else v for v in down] == sorted([key(v) if key else v for v in down], reverse=True)


# ------------------------------------------------------------- finding status (state transitions)
@pytest.mark.parametrize("start,end", list(itertools.product(["open", "resolved", "ignored"], repeat=2)))
def test_every_status_transition(client, demo, start, end):
    fid = findings(client, demo)[0]["id"]
    for status in (start, end):
        r = client.post(f"/api/projects/{demo}/findings/{fid}/status", json={"status": status}, headers=H)
        assert r.status_code == 200 and r.json()["status"] == status


def test_rescan_reopens_resolved_but_keeps_ignored(client, demo):
    a, b = findings(client, demo)[:2]
    client.post(f"/api/projects/{demo}/findings/{a['id']}/status", json={"status": "resolved"}, headers=H)
    client.post(f"/api/projects/{demo}/findings/{b['id']}/status", json={"status": "ignored"}, headers=H)
    scan(client, demo)
    status = {f["id"]: f["status"] for f in findings(client, demo, status="all")}
    assert status[a["id"]] == "open", "the problem is still in the files, so it must come back"
    assert status[b["id"]] == "ignored"


# ------------------------------------------------------------- export
def test_csv_export_matches_the_findings(client, demo):
    rows = list(csv.DictReader(io.StringIO(client.get(f"/api/projects/{demo}/export", params={"format": "csv"}).text)))
    assert sorted(r["variable"] for r in rows) == sorted(f["variable"] for f in findings(client, demo))


def test_csv_export_neutralises_spreadsheet_formulas():
    from keyweft.api.app import _csv_safe
    for bad in ("=1+1", "+1", "-1", "@SUM(A1)", "\t=1", "\r=1"):
        assert _csv_safe(bad).startswith("'")


@pytest.mark.parametrize("fmt", ["json", "csv", "md"])
def test_exports_contain_no_secret_values(client, tmp_path, fmt):
    root = tmp_path / "proj"
    root.mkdir()
    (root / ".env.production").write_text(f"API_KEY={FAKE_SECRET}\nAPI_KEY=other-{FAKE_SECRET}\n")
    pid = make_local(client, root)["id"]
    scan(client, pid)
    r = client.get(f"/api/projects/{pid}/export", params={"format": fmt, "status": "all"})
    assert "API_KEY" in r.text and FAKE_SECRET not in r.text


def test_export_rejects_unknown_format(client, demo):
    assert client.get(f"/api/projects/{demo}/export", params={"format": "xml"}).status_code == 422


# ------------------------------------------------------------- remediation rules
def test_remediation_needs_approval_and_runs_once(client, demo):
    fid = next(f["id"] for f in findings(client, demo) if f["fix"])
    proposal = client.post(f"/api/projects/{demo}/findings/{fid}/remediation/preview", headers=H).json()["proposal_id"]

    def apply(approve):
        return client.post(f"/api/projects/{demo}/remediation/apply", json={"proposal_id": proposal, "approve": approve}, headers=H)
    assert apply(False).status_code == 409
    done = apply(True)
    assert done.status_code == 200
    assert apply(True).status_code == 404, "a used preview cannot be applied again"
    wait_scan(client, demo, done.json()["rescan_id"])
    undo = f"/api/projects/{demo}/remediations/{done.json()['remediation_id']}/undo"
    assert client.post(undo, headers=H).status_code == 200
    assert client.post(undo, headers=H).status_code == 404


def test_finding_without_a_fix_has_no_preview(client, demo):
    fid = next(f["id"] for f in findings(client, demo) if not f["fix"])
    assert client.post(f"/api/projects/{demo}/findings/{fid}/remediation/preview", headers=H).status_code == 400


# ------------------------------------------------------------- lifecycle and unknown ids
def test_exclusion_lifecycle(client, demo):
    before = len(findings(client, demo))
    ex = client.post(f"/api/projects/{demo}/exclusions", json={"variable": "JWT_*", "reason": "test"}, headers=H).json()
    scan(client, demo)
    assert not [f for f in findings(client, demo) if f["variable"].startswith("JWT_")]
    assert client.delete(f"/api/projects/{demo}/exclusions/{ex['id']}", headers=H).status_code == 200
    assert client.delete(f"/api/projects/{demo}/exclusions/{ex['id']}", headers=H).status_code == 404
    scan(client, demo)
    assert len(findings(client, demo)) == before


def test_wipe_needs_the_exact_word_and_erases_everything(client, demo):
    for bad in ("delete", "", "DELETE "):
        assert client.delete("/api/data", params={"confirm": bad}, headers=H).status_code == 400
    assert client.get("/api/projects").json()
    assert client.delete("/api/data", params={"confirm": "DELETE"}, headers=H).status_code == 200
    assert client.get("/api/projects").json() == []
    assert [e["action"] for e in client.get("/api/audit").json()] == ["data.erased"]


@pytest.mark.parametrize("method,path", [
    ("GET", ""), ("PATCH", ""), ("DELETE", ""), ("GET", "/overview"), ("GET", "/graph"), ("GET", "/findings"), ("GET", "/findings/x"),
    ("GET", "/scans"), ("GET", "/scans/x"), ("POST", "/scans"), ("GET", "/discover"), ("GET", "/exclusions"), ("GET", "/export"),
    ("GET", "/remediations"), ("GET", "/files/view?path=.env"), ("POST", "/remediations/x/undo"),
])
def test_unknown_project_is_404_everywhere(client, method, path):
    body = {"json": {}} if method == "PATCH" else {}
    r = client.request(method, f"/api/projects/prj_missing{path}", headers=H, **body)
    assert r.status_code == 404 and r.json()["error"] == "Project not found."


@pytest.mark.parametrize("method,path", [
    ("POST", "/api/projects"), ("POST", "/api/projects/demo"), ("PATCH", "/api/projects/x"), ("DELETE", "/api/projects/x"),
    ("POST", "/api/projects/x/scans"), ("PUT", "/api/settings"), ("DELETE", "/api/data?confirm=DELETE"),
])
def test_every_state_change_needs_the_client_header(client, method, path):
    assert client.request(method, path).status_code == 403
