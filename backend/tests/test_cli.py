import json

from conftest import SAMPLE

from keyweft.cli import main


def test_no_policy_never_fails(capsys):
    assert main(["scan", str(SAMPLE), "--no-color"]) == 0
    assert "policy: none configured" in capsys.readouterr().out


def test_fail_on_threshold(capsys):
    assert main(["scan", str(SAMPLE), "--fail-on", "critical"]) == 0
    assert main(["scan", str(SAMPLE), "--fail-on", "high"]) == 1


def test_json_output_is_valid(capsys):
    main(["scan", str(SAMPLE), "--format", "json", "--strict"])
    doc = json.loads(capsys.readouterr().out)
    assert doc["policy"]["strict"] and not doc["policy"]["passed"]
    assert all("fingerprint" in f for f in doc["findings"])


def test_config_file_ignores(tmp_path, capsys):
    root = tmp_path / "p"
    root.mkdir()
    (root / ".env.example").write_text("A=\n")
    (root / "docker-compose.yml").write_text("services:\n  s:\n    environment:\n      - Z=1\n")
    assert main(["scan", str(root), "--fail-on", "low"]) == 1
    (root / ".keyweft.yml").write_text("fail_on: low\nignore:\n  - rule: missing.*\n    variable: A\n    reason: cron only\n")
    assert main(["scan", str(root)]) == 0


def test_bad_config_and_path(tmp_path, capsys):
    root = tmp_path / "p"
    root.mkdir()
    (root / ".keyweft.yml").write_text("unknown_key: 1\n")
    assert main(["scan", str(root)]) == 2
    assert main(["scan", str(tmp_path / "missing")]) == 2
