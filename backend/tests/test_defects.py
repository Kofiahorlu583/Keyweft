"""One regression test per defect found in the QA cycle. IDs match qa/DEFECTS.md."""
import pytest
from fastapi.testclient import TestClient
from test_api import H, client, make_local, scan  # noqa: F401  (client is a fixture)

from keyweft.cli import main

DRIFT = {
    ".env.example": "JWT_SECRET=\nPORT=3000\n",
    "docker-compose.yml": "services:\n  api:\n    build: .\n    environment:\n      PORT: ${PORT}\n      Z_URL: ${Z_URL}\n",
}


def upload_project(client, **kw):
    r = client.post("/api/projects", json={"name": "up", "source_type": "upload", **kw}, headers=H)
    assert r.status_code == 201
    return r.json()["id"]


def upload(client, pid, files):
    return client.post(f"/api/projects/{pid}/upload", headers=H,
                       files=[("files", (p.rsplit("/", 1)[-1], data)) for p, data in files],
                       data={"paths": [p for p, _ in files]})


@pytest.mark.parametrize("name", ["café", "日本語", "Ünï-çödé 🚀", 'quo"te', "a\\b/c"])
@pytest.mark.parametrize("fmt", ["json", "csv", "md"])
def test_def_001_export_works_for_any_project_name(client, name, fmt):
    pid = client.post("/api/projects", json={"name": name, "source_type": "upload"}, headers=H).json()["id"]
    r = client.get(f"/api/projects/{pid}/export", params={"format": fmt})
    assert r.status_code == 200
    disposition = r.headers["content-disposition"]
    assert disposition.isascii() and f".{fmt}" in disposition


@pytest.mark.parametrize("value", ['"examples/*"', "5", "{a: b}", "[1, 2]", "true"])
def test_def_002_exclude_paths_of_the_wrong_type_never_passes_the_gate(project, capsys, value):
    # A plain string used to be read letter by letter. Its "*" excluded every
    # file, so a broken project scored 100/100 and the pipeline went green.
    root = project({**DRIFT, ".keyweft.yml": f"fail_on: low\nexclude_paths: {value}\n"})
    assert main(["scan", str(root)]) == 2
    assert "exclude_paths" in capsys.readouterr().err


@pytest.mark.parametrize("config", [
    "ignore: 5\n", "ignore: JWT_SECRET\n", "ignore:\n  - rule: 5\n", "ignore:\n  - variable: [A]\n",
    "a: " + "[" * 3000, "- a\n", "a: [\n",
])
def test_def_003_broken_config_is_a_usage_error_not_a_crash(project, capsys, config):
    root = project({**DRIFT, ".keyweft.yml": config})
    assert main(["scan", str(root)]) == 2
    err = capsys.readouterr().err
    assert err.startswith("keyweft:") and "Traceback" not in err


def test_def_003_config_path_that_is_a_folder(project, capsys):
    root = project(DRIFT)
    assert main(["scan", str(root), "--config", str(root)]) == 2
    assert capsys.readouterr().err.startswith("keyweft:")


@pytest.mark.parametrize("key", ["strict", "include_source"])
def test_def_004_flags_in_config_must_be_booleans(project, capsys, key):
    root = project({**DRIFT, ".keyweft.yml": f'{key}: "false"\n'})
    assert main(["scan", str(root)]) == 2
    assert key in capsys.readouterr().err


@pytest.mark.parametrize("files", [
    [("Dockerfile", b"FROM a"), ("Dockerfile/compose.yml", b"a: 1")],
    [("Dockerfile/compose.yml", b"a: 1"), ("Dockerfile", b"FROM a")],
    [(".env.example", b"A="), (".env.example", b"B=")],
])
def test_def_005_conflicting_upload_paths_are_rejected_cleanly(client, files):
    pid = upload_project(client)
    r = upload(client, pid, files)
    assert r.status_code == 200, r.text
    assert r.json()["accepted"] == [files[0][0]]
    assert [x["path"] for x in r.json()["rejected"]] == [files[1][0]]


@pytest.mark.parametrize("body", [{}, {"reason": "oops"}, {"rule": "**", "variable": "*", "file": "***"}])
def test_def_006_an_exclusion_cannot_hide_everything(client, tmp_path, body):
    from conftest import write
    root = tmp_path / "proj"
    root.mkdir()
    p = make_local(client, write(root, DRIFT))
    assert client.post(f"/api/projects/{p['id']}/exclusions", json=body, headers=H).status_code == 422
    assert scan(client, p["id"])["summary"]["findings"] > 0


@pytest.mark.parametrize("name", ["", "   ", "\t\n"])
def test_def_007_blank_project_names_are_refused(client, name):
    assert client.post("/api/projects", json={"name": name, "source_type": "upload"}, headers=H).status_code == 422
    pid = upload_project(client)
    assert client.patch(f"/api/projects/{pid}", json={"name": name}, headers=H).status_code == 422


def test_def_007_project_names_are_trimmed(client):
    r = client.post("/api/projects", json={"name": "  orders \r\n api  ", "source_type": "upload"}, headers=H)
    assert r.json()["name"] == "orders api"


def test_def_008_body_limit_applies_without_a_content_length(client):
    def chunks():
        yield b'{"name":"'
        for _ in range(3):
            yield b"a" * 1024 * 1024
        yield b'","source_type":"upload"}'
    r = client.post("/api/projects", content=chunks(), headers={**H, "Content-Type": "application/json"})
    assert r.status_code == 411


@pytest.mark.parametrize("severity", ["bogus", "HIGH", "high,bogus"])
def test_def_009_unknown_severity_filter_is_an_error(client, severity):
    # It used to be dropped silently, so the caller got every finding back.
    pid = upload_project(client)
    assert client.get(f"/api/projects/{pid}/findings", params={"severity": severity}).status_code == 422


def test_def_010_relative_project_paths_are_refused(client, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    r = client.post("/api/projects", json={"name": "p", "source_type": "local", "path": "."}, headers=H)
    assert r.status_code == 400 and "absolute" in r.json()["error"]


def test_def_011_rejected_upload_says_why(client):
    pid = upload_project(client)
    r = upload(client, pid, [(".env", b"#" * (1024 * 1024 + 1))])
    assert r.status_code == 422 and "Too large" in r.json()["error"]


def test_def_012_strict_reports_parse_errors_as_the_reason(project, capsys):
    root = project({"docker-compose.yml": "services: [\n", ".keyweft.yml": "strict: true\nfail_on: none\n"})
    assert main(["scan", str(root), "--no-color"]) == 1
    out = capsys.readouterr().out
    assert "FAILED" in out and "none configured" not in out


@pytest.mark.parametrize("q", ["affected_files", "fingerprint", "confidence", "null"])
def test_def_014_search_ignores_internal_field_names(client, q):
    # Search ran over the stored JSON, so field names matched every finding.
    demo = client.post("/api/projects/demo", headers=H).json()["id"]
    scan(client, demo)
    assert client.get(f"/api/projects/{demo}/findings", params={"q": q}).json() == []


def test_unhandled_errors_do_not_leak_details(tmp_path):
    from keyweft.api.app import create_app
    app = create_app(tmp_path / "d", testing=True)

    @app.get("/api/boom")
    def boom():
        raise RuntimeError("secret detail")
    app.router.routes.insert(0, app.router.routes.pop())
    r = TestClient(app, raise_server_exceptions=False).get("/api/boom")
    assert r.status_code == 500 and "secret detail" not in r.text
