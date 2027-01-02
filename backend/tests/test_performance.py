"""Speed budgets. They are set several times above measured times, so they catch
a real slowdown (an algorithm going quadratic) and not a busy build machine."""
import time

from test_api import client, make_local, scan  # noqa: F401


def big_project(root, services):
    for i in range(services):
        d = root / f"svc{i:03d}"
        d.mkdir()
        names = [f"S{i}_VAR_{n}" for n in range(20)]
        (d / ".env.example").write_text("".join(f"{n}=\n" for n in names))
        env = "".join(f"      {n}: ${{{n}}}\n" for n in names[1:])
        (d / "docker-compose.yml").write_text(f"services:\n  app{i}:\n    build: .\n    environment:\n{env}")
    return root


def test_scan_of_a_large_monorepo_stays_within_budget(tmp_path):
    from keyweft.engine import ScanOptions, run_scan
    root = tmp_path / "big"
    root.mkdir()
    big_project(root, 140)  # 280 config files, 2,800 variables: close to the 300-file limit
    t = time.perf_counter()
    out = run_scan(root, ScanOptions())
    took = time.perf_counter() - t
    assert out.summary["files"] == 280
    assert took < 20, f"scan took {took:.1f} s"


def test_read_endpoints_respond_quickly(client, tmp_path):
    root = tmp_path / "proj"
    root.mkdir()
    pid = make_local(client, big_project(root, 30))["id"]
    scan(client, pid)
    for path in ("findings?status=all", "overview", "graph", "export?format=csv"):
        t = time.perf_counter()
        assert client.get(f"/api/projects/{pid}/{path}").status_code == 200
        took = time.perf_counter() - t
        assert took < 2, f"{path} took {took:.2f} s"
