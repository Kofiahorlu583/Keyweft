import json
import time

import pytest
from fastapi.testclient import TestClient

from keyweft.api.app import create_app

H = {"X-Keyweft-Client": "test"}
FAKE_SECRET = "sk_live_" + "51HQZxQZxQZxQZxQZxQZxQZx"


@pytest.fixture
def client(tmp_path):
    app = create_app(tmp_path / "data", testing=True)
    with TestClient(app) as c:
        c.svc = app.state.svc
        yield c


def wait_scan(client, pid, sid, timeout=20):
    end = time.time() + timeout
    while time.time() < end:
        s = client.get(f"/api/projects/{pid}/scans/{sid}").json()
        if s["status"] != "running":
            return s
        time.sleep(0.05)
    raise AssertionError("scan did not finish")


def make_local(client, root, **kw):
    r = client.post("/api/projects", json={"name": "p", "source_type": "local", "path": str(root), **kw}, headers=H)
    assert r.status_code == 201, r.text
    return r.json()


def scan(client, pid):
    r = client.post(f"/api/projects/{pid}/scans", headers=H)
    assert r.status_code == 202, r.text
    return wait_scan(client, pid, r.json()["id"])


# ---------------------------------------------------------------- user journey
def test_full_journey_with_demo_workspace(client):
    demo = client.post("/api/projects/demo", headers=H).json()
    assert demo["is_demo"] and "root_path" not in demo
    s = scan(client, demo["id"])
    assert s["status"] == "completed" and s["summary"]["findings"] >= 10

    ov = client.get(f"/api/projects/{demo['id']}/overview").json()
    assert ov["health"] is not None and ov["most_affected"] and len(ov["trend"]) == 1

    findings = client.get(f"/api/projects/{demo['id']}/findings", params={"q": "JWT_SECRET"}).json()
    jwt = next(f for f in findings if f["rule"] == "missing.compose")
    detail = client.get(f"/api/projects/{demo['id']}/findings/{jwt['id']}").json()
    assert detail["fix"]["type"] == "compose_add_env"

    # investigate: view both affected files
    for path in detail["affected_files"]:
        v = client.get(f"/api/projects/{demo['id']}/files/view", params={"path": path})
        assert v.status_code == 200 and v.json()["lines"]

    # approved remediation
    prev = client.post(f"/api/projects/{demo['id']}/findings/{jwt['id']}/remediation/preview", headers=H).json()
    added = [d for d in prev["diff"] if d["op"] == "+"]
    assert len(added) == 1 and "JWT_SECRET=${JWT_SECRET}" in added[0]["text"]
    bad = client.post(f"/api/projects/{demo['id']}/remediation/apply",
                      json={"proposal_id": prev["proposal_id"], "approve": False}, headers=H)
    assert bad.status_code == 409
    ok = client.post(f"/api/projects/{demo['id']}/remediation/apply",
                     json={"proposal_id": prev["proposal_id"], "approve": True}, headers=H).json()
    assert ok["rescan_id"]
    wait_scan(client, demo["id"], ok["rescan_id"])
    after = client.get(f"/api/projects/{demo['id']}/findings/{jwt['id']}").json()
    assert after["status"] == "resolved" and after["resolution"] == "no_longer_detected"

    # undo restores the finding
    u = client.post(f"/api/projects/{demo['id']}/remediations/{ok['remediation_id']}/undo", headers=H).json()
    wait_scan(client, demo["id"], u["rescan_id"])
    again = client.get(f"/api/projects/{demo['id']}/findings/{jwt['id']}").json()
    assert again["status"] == "open" and again["resolution"] == "regressed"

    scans = client.get(f"/api/projects/{demo['id']}/scans").json()
    assert len(scans) == 3 and {s["trigger"] for s in scans} == {"manual", "remediation", "undo"}


def test_mark_resolved_ignore_and_exclusion(client, tmp_path):
    root = tmp_path / "p"
    root.mkdir()
    (root / ".env.example").write_text("A=\nB=\n")
    (root / "docker-compose.yml").write_text("services:\n  x:\n    environment:\n      - Z=1\n")
    p = make_local(client, root)
    scan(client, p["id"])
    fs = {f["variable"]: f for f in client.get(f"/api/projects/{p['id']}/findings").json()}
    r = client.post(f"/api/projects/{p['id']}/findings/{fs['A']['id']}/status",
                    json={"status": "ignored", "note": "used by cron only", "exclude_scope": "variable"}, headers=H)
    assert r.json()["status"] == "ignored" and r.json()["exclusion"]["variable"] == "A"
    scan(client, p["id"])
    open_vars = {f["variable"] for f in client.get(f"/api/projects/{p['id']}/findings").json()}
    assert "A" not in open_vars and "B" in open_vars
    # manual resolve without fixing → regresses on next scan
    client.post(f"/api/projects/{p['id']}/findings/{fs['B']['id']}/status", json={"status": "resolved"}, headers=H)
    scan(client, p["id"])
    assert client.get(f"/api/projects/{p['id']}/findings/{fs['B']['id']}").json()["resolution"] == "regressed"


def test_scan_history_and_trend(client, tmp_path):
    root = tmp_path / "p"
    root.mkdir()
    (root / ".env.example").write_text("A=\n")
    (root / "docker-compose.yml").write_text("services:\n  x:\n    environment:\n      - Z=1\n")
    p = make_local(client, root)
    scan(client, p["id"])
    (root / "docker-compose.yml").write_text("services:\n  x:\n    environment:\n      - A=${A}\n")
    s2 = scan(client, p["id"])
    assert s2["summary"]["resolved"] >= 1
    ov = client.get(f"/api/projects/{p['id']}/overview").json()
    assert [t["health"] for t in ov["trend"]][-1] == 100


def test_upload_project(client):
    p = client.post("/api/projects", json={"name": "up", "source_type": "upload"}, headers=H).json()
    files = [("files", (".env.example", b"A=\n")), ("files", ("compose.yml", b"services:\n  s:\n    environment:\n      - B=${B}\n")),
             ("files", ("x.txt", b"nope")), ("files", ("evil", b"A=1"))]
    data = {"paths": [".env.example", "compose.yml", "notes/x.txt", "../../evil.env"]}
    r = client.post(f"/api/projects/{p['id']}/upload", files=files, data=data, headers=H).json()
    assert sorted(r["accepted"]) == [".env.example", "compose.yml"]
    assert {x["reason"] for x in r["rejected"]} == {"Not a supported configuration file", "Invalid path"}
    s = scan(client, p["id"])
    assert s["summary"]["files"] == 2



def test_rejected_reupload_keeps_previous_files(client):
    p = client.post("/api/projects", json={"name": "up2", "source_type": "upload"}, headers=H).json()
    ok = client.post(f"/api/projects/{p['id']}/upload", files=[("files", (".env.example", b"A=\n"))],
                     data={"paths": [".env.example"]}, headers=H)
    assert ok.status_code == 200
    bad = client.post(f"/api/projects/{p['id']}/upload", files=[("files", ("x.txt", b"nope"))],
                      data={"paths": ["x.txt"]}, headers=H)
    assert bad.status_code == 422
    assert scan(client, p["id"])["summary"]["files"] == 1

def test_cancel_and_conflict(client, tmp_path):
    root = tmp_path / "p"
    root.mkdir()
    (root / ".env").write_text("A=1\n")
    p = make_local(client, root)
    sid = client.svc.store.create_scan(p["id"])  # simulate a running scan
    assert client.post(f"/api/projects/{p['id']}/scans", headers=H).status_code == 409
    client.svc.store.update_scan(sid, status="cancelled")
    assert client.post(f"/api/projects/{p['id']}/scans/{sid}/cancel", headers=H).status_code == 409


# ---------------------------------------------------------------- security
def test_api_never_returns_secret(client, tmp_path):
    root = tmp_path / "p"
    root.mkdir()
    (root / ".env.example").write_text("STRIPE_API_KEY=\n")
    (root / ".env").write_text(f"STRIPE_API_KEY={FAKE_SECRET}\nPORT=8080\nSTRIPE_API_KEY={FAKE_SECRET}x\n")
    (root / "docker-compose.yml").write_text(f"services:\n  a:\n    environment:\n      - TOKEN={FAKE_SECRET}\n")
    p = make_local(client, root)
    scan(client, p["id"])
    pid = p["id"]
    blobs = [client.get(u).text for u in (
        f"/api/projects/{pid}/findings?status=all", f"/api/projects/{pid}/overview", f"/api/projects/{pid}/graph",
        f"/api/projects/{pid}/files/view?path=.env", f"/api/projects/{pid}/files/view?path=docker-compose.yml",
        f"/api/projects/{pid}/export?format=json", f"/api/projects/{pid}/export?format=csv",
        f"/api/projects/{pid}/export?format=md", f"/api/audit")]
    last = client.svc.store.latest_completed_scan(pid)
    blobs.append(json.dumps(last))
    for b in blobs:
        assert FAKE_SECRET not in b
        assert "8080" not in b or "files/view" in b  # .env values fully masked
    view = client.get(f"/api/projects/{pid}/files/view?path=.env").json()
    assert view["fully_masked"] and all("8080" not in l for l in view["lines"])
    # the database contains no values at all
    raw = (client.svc.data_dir / "keyweft.db").read_bytes()
    assert FAKE_SECRET.encode() not in raw


def test_foreign_origin_rejected(client):
    r = client.post("/api/projects/demo", headers={**H, "Origin": "https://evil.example"})
    assert r.status_code == 403
    r = client.post("/api/projects/demo")  # no client header (simple cross-site form post)
    assert r.status_code == 403 and r.json()["code"] == "missing_client_header"


def test_bad_host_rejected(client):
    r = client.get("/api/health", headers={"Host": "attacker.example:8765"})
    assert r.status_code == 421


def test_token_required_when_configured(client, monkeypatch):
    monkeypatch.setenv("KEYWEFT_API_TOKEN", "t0k3n-for-tests")
    assert client.get("/api/projects").status_code == 401
    assert client.get("/api/projects", headers={"Authorization": "Bearer t0k3n-for-tests"}).status_code == 200


def test_security_headers(client):
    r = client.get("/api/health")
    assert "frame-ancestors 'none'" in r.headers["content-security-policy"]
    assert r.headers["x-content-type-options"] == "nosniff" and r.headers["cache-control"] == "no-store"


def test_cross_project_isolation(client, tmp_path):
    a, b = tmp_path / "a", tmp_path / "b"
    for d in (a, b):
        d.mkdir()
        (d / ".env.example").write_text("A=\n")
        (d / "docker-compose.yml").write_text("services:\n  s:\n    environment:\n      - Z=1\n")
    pa, pb = make_local(client, a), make_local(client, b)
    sa = scan(client, pa["id"])
    fa = client.get(f"/api/projects/{pa['id']}/findings").json()[0]
    assert client.get(f"/api/projects/{pb['id']}/findings/{fa['id']}").status_code == 404
    assert client.get(f"/api/projects/{pb['id']}/scans/{sa['id']}").status_code == 404
    assert client.post(f"/api/projects/{pb['id']}/findings/{fa['id']}/status", json={"status": "resolved"},
                       headers=H).status_code == 404


def test_file_view_traversal_and_unsupported(client, tmp_path):
    root = tmp_path / "p"
    root.mkdir()
    (root / ".env").write_text("A=1\n")
    (tmp_path / "outside.env").write_text("X=1\n")
    p = make_local(client, root)
    for bad in ("../outside.env", "..%2Foutside.env", "/etc/passwd", "C:/Windows/win.ini"):
        r = client.get(f"/api/projects/{p['id']}/files/view", params={"path": bad})
        assert r.status_code == 400, bad
    (root / "notes.txt").write_text("hello")
    assert client.get(f"/api/projects/{p['id']}/files/view", params={"path": "notes.txt"}).status_code == 400


def test_system_path_project_rejected(client):
    import os
    import sys
    bad = os.environ.get("SystemRoot", "C:\\Windows") if sys.platform == "win32" else "/etc"
    r = client.post("/api/projects", json={"name": "x", "source_type": "local", "path": bad}, headers=H)
    assert r.status_code == 400 and r.json()["code"] == "boundary"


def test_sort_param_injection(client):
    demo = client.post("/api/projects/demo", headers=H).json()
    r = client.get(f"/api/projects/{demo['id']}/findings", params={"sort": "severity; DROP TABLE findings"})
    assert r.status_code == 422
    r = client.get(f"/api/projects/{demo['id']}/findings", params={"q": "' OR 1=1 --"})
    assert r.status_code == 200 and r.json() == []


def test_errors_are_generic(client):
    r = client.post("/api/projects", json={"name": "", "source_type": "nope"}, headers=H)
    assert r.status_code == 422 and set(r.json()) == {"error", "code", "fields"}
    assert "Traceback" not in r.text


def test_remediation_refuses_concurrent_edit(client):
    demo = client.post("/api/projects/demo", headers=H).json()
    scan(client, demo["id"])
    f = next(x for x in client.get(f"/api/projects/{demo['id']}/findings").json() if x["rule"] == "missing.compose")
    prev = client.post(f"/api/projects/{demo['id']}/findings/{f['id']}/remediation/preview", headers=H).json()
    root = client.svc.root_for(demo["id"])
    target = root / prev["file"]
    target.write_text(target.read_text() + "\n# edited by someone else\n")
    r = client.post(f"/api/projects/{demo['id']}/remediation/apply",
                    json={"proposal_id": prev["proposal_id"], "approve": True}, headers=H)
    assert r.status_code == 409 and "changed" in r.json()["error"]


def test_delete_project_removes_data(client):
    demo = client.post("/api/projects/demo", headers=H).json()
    scan(client, demo["id"])
    root = client.svc.root_for(demo["id"])
    assert root.exists()
    assert client.delete(f"/api/projects/{demo['id']}", headers=H).json()["deleted"]
    assert not root.exists()
    assert client.get(f"/api/projects/{demo['id']}").status_code == 404
    assert client.svc.store.q("SELECT COUNT(*) c FROM findings WHERE project_id=?", (demo["id"],))[0]["c"] == 0


def test_settings_extra_tokens(client):
    r = client.put("/api/settings", json={"extra_sensitive_tokens": ["internal"], "scan_retention": 20}, headers=H)
    assert r.json()["extra_sensitive_tokens"] == ["INTERNAL"]
    from keyweft.redaction import is_sensitive_name
    assert is_sensitive_name("INTERNAL_HOSTNAME")
    client.put("/api/settings", json={"extra_sensitive_tokens": []}, headers=H)
    assert not is_sensitive_name("INTERNAL_HOSTNAME")
