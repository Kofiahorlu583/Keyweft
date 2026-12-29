import ast
import os
import sys
from pathlib import Path

import pytest

from keyweft.discovery import discover
from keyweft.limits import DEFAULT_LIMITS, ScanLimits
from keyweft.models import FileKind, SourceFile
from keyweft.parsers.compose import parse_compose
from keyweft.safefs import BoundaryError, clean_relative, resolve_within, validate_project_root

PKG = Path(__file__).resolve().parents[1] / "keyweft"


@pytest.mark.parametrize("bad", ["../etc/passwd", "a/../../x", "/etc/passwd", "C:\\Windows\\win.ini", "..\\..\\x",
                                 "a\x00b", ""])
def test_path_traversal_rejected(bad):
    with pytest.raises(BoundaryError):
        clean_relative(bad)


def test_resolve_within_blocks_escape(tmp_path):
    (tmp_path / "proj").mkdir()
    with pytest.raises(BoundaryError):
        resolve_within(tmp_path / "proj", "../outside.txt")
    assert resolve_within(tmp_path / "proj", "ok/.env").name == ".env"


def _can_symlink(tmp_path) -> bool:
    try:
        (tmp_path / "probe_target").write_text("x")
        os.symlink(tmp_path / "probe_target", tmp_path / "probe_link")
        return True
    except (OSError, NotImplementedError):
        return False


def test_symlink_outside_root_is_skipped(tmp_path):
    if not _can_symlink(tmp_path):
        pytest.skip("symlinks not permitted on this system")
    outside = tmp_path / "secret.env"
    outside.write_text("SECRET=1\n")
    root = tmp_path / "proj"
    root.mkdir()
    os.symlink(outside, root / ".env")
    d = discover(root, DEFAULT_LIMITS)
    assert d.files == []
    assert any("outside" in s["reason"] for s in d.skipped)


def test_symlink_resolve_within_blocks(tmp_path):
    if not _can_symlink(tmp_path):
        pytest.skip("symlinks not permitted on this system")
    (tmp_path / "outside").mkdir()
    root = tmp_path / "proj"
    root.mkdir()
    os.symlink(tmp_path / "outside", root / "link", target_is_directory=True)
    with pytest.raises(BoundaryError):
        resolve_within(root, "link/x.env")


def test_system_directory_rejected():
    targets = [os.environ.get("SystemRoot", "C:\\Windows")] if sys.platform == "win32" else ["/etc", "/usr"]
    for t in targets:
        with pytest.raises(BoundaryError):
            validate_project_root(t)
    with pytest.raises(BoundaryError):
        validate_project_root(os.path.expanduser("~"))
    with pytest.raises(BoundaryError):
        validate_project_root(os.path.abspath(os.sep))


def test_allowed_roots_env(tmp_path, monkeypatch):
    a = tmp_path / "a"
    b = tmp_path / "b"
    a.mkdir()
    b.mkdir()
    monkeypatch.setenv("KEYWEFT_ALLOWED_ROOTS", str(a))
    validate_project_root(str(a))
    with pytest.raises(BoundaryError):
        validate_project_root(str(b))


def test_yaml_alias_bomb_rejected():
    bomb = "a: &a [x,x,x,x,x,x,x,x,x]\n"
    prev = "a"
    for i in range(1, 9):
        name = f"l{i}"
        bomb += f"{name}: &{name} [" + ",".join([f"*{prev}"] * 9) + "]\n"
        prev = name
    res = parse_compose(SourceFile("compose.yml", FileKind.COMPOSE, 0, ""), bomb, DEFAULT_LIMITS)
    assert res.issues and res.issues[0].fatal and "aliases" in res.issues[0].message


def test_deeply_nested_yaml():
    deep = "services:\n" + "".join("  " * (i + 1) + f"k{i}:\n" for i in range(80)) + "  " * 81 + "v: 1\n"
    res = parse_compose(SourceFile("compose.yml", FileKind.COMPOSE, 0, ""), deep, DEFAULT_LIMITS)
    assert res.issues and res.issues[0].fatal


def test_discovery_limits(tmp_path):
    root = tmp_path / "proj"
    d = root
    for i in range(6):
        d = d / f"d{i}"
    d.mkdir(parents=True)
    (d / ".env").write_text("A=1\n")
    (root / "big").mkdir()
    (root / "big" / ".env").write_text("A=" + "x" * 3000 + "\n")
    for i in range(5):
        (root / f".env.e{i}").write_text("A=1\n")
    lim = ScanLimits(max_depth=3, max_file_bytes=1024, max_config_files=3)
    res = discover(root, lim)
    reasons = " ".join(s["reason"] for s in res.skipped)
    assert "Deeper than 3" in reasons and "Larger than" in reasons and "limit" in reasons
    assert len(res.files) == 3


def test_skip_dirs_and_key_files(tmp_path):
    root = tmp_path / "p"
    (root / "node_modules" / "x").mkdir(parents=True)
    (root / "node_modules" / "x" / ".env").write_text("A=1")
    (root / "server.key").write_text("-----BEGIN PRIVATE KEY-----")
    (root / ".env").write_text("A=1")
    assert [c.rel for c in discover(root, DEFAULT_LIMITS).files] == [".env"]


def test_invalid_encoding_does_not_crash(tmp_path, scan):
    root = tmp_path / "p"
    root.mkdir()
    (root / ".env.example").write_bytes(b"A=\xff\xfe\xfa\nB=ok\n")
    (root / "docker-compose.yml").write_bytes(b"services:\n  a:\n    environment:\n      - A=${A}\n      - C=\xff\n")
    out = scan(root)
    assert out.summary["files"] == 2


def test_binary_file_skipped(tmp_path, scan):
    root = tmp_path / "p"
    root.mkdir()
    (root / ".env").write_bytes(b"A=1\x00\x00binary")
    out = scan(root)
    assert out.summary["files"] == 0 and any("Binary" in s["reason"] for s in out.skipped)


def test_malicious_content_is_never_executed(tmp_path, scan):
    marker = tmp_path / "pwned"
    root = tmp_path / "p"
    root.mkdir()
    (root / ".env.example").write_text(f"A=$(touch {marker})\nB=`touch {marker}`\n")
    (root / "docker-compose.yml").write_text(
        f"services:\n  a:\n    command: sh -c 'touch {marker}'\n    environment:\n      - X=!!python/object/apply:os.system ['touch {marker}']\n")
    (root / "evil.yml").write_text("!!python/object/apply:os.system ['echo hi']\n")
    scan(root)
    assert not marker.exists()


def test_engine_never_spawns_processes():
    """Static guarantee: no module in the engine imports subprocess / os.system / eval."""
    banned_calls = {"system", "popen", "spawnl", "spawnv", "execv", "execl", "eval", "exec"}
    for py in PKG.rglob("*.py"):
        if "sample_repo" in py.parts:
            continue
        tree = ast.parse(py.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, (ast.Import, ast.ImportFrom)):
                names = [a.name for a in node.names] + ([node.module] if isinstance(node, ast.ImportFrom) and node.module else [])
                assert not any(n and n.split(".")[0] in ("subprocess", "pty", "pickle", "marshal") for n in names), py
            if isinstance(node, ast.Call):
                fn = node.func
                name = fn.attr if isinstance(fn, ast.Attribute) else fn.id if isinstance(fn, ast.Name) else ""
                assert name not in banned_calls, f"{py}: {name}"
                if name in ("load", "load_all", "unsafe_load", "full_load") and isinstance(fn, ast.Attribute) \
                        and isinstance(fn.value, ast.Name) and fn.value.id == "yaml":
                    pytest.fail(f"{py}: unsafe yaml.{name}")


def test_upload_target_rejects_sibling_with_shared_prefix(tmp_path):
    """/data/p1 must not accept a parent that resolves into /data/p10."""
    import pytest
    from keyweft.api.app import _safe_new_path
    from keyweft.safefs import BoundaryError

    root, sibling = tmp_path / "p1", tmp_path / "p10"
    root.mkdir()
    sibling.mkdir()
    try:
        (root / "link").symlink_to(sibling, target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip("symlinks not permitted on this system")
    with pytest.raises(BoundaryError):
        _safe_new_path(root, "link/.env")


@pytest.mark.parametrize("method", ["update_project", "update_scan"])
def test_store_updates_reject_unknown_columns(tmp_path, method):
    """Column names are interpolated into SQL, so only allow-listed ones may pass."""
    from keyweft.store import Store
    store = Store(tmp_path / "t.db")
    with pytest.raises(ValueError):
        getattr(store, method)("id", **{"name = 'x' --": "y"})
