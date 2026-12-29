from __future__ import annotations

import shutil
import sys
import textwrap
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from keyweft.engine import ScanOptions, run_scan  # noqa: E402

SAMPLE = Path(__file__).resolve().parents[1] / "keyweft" / "sample_repo"


def write(root: Path, files: dict[str, str]) -> Path:
    for rel, content in files.items():
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(textwrap.dedent(content).lstrip("\n"), encoding="utf-8")
    return root


@pytest.fixture
def project(tmp_path):
    def make(files: dict[str, str]) -> Path:
        root = tmp_path / "proj"
        root.mkdir(exist_ok=True)
        return write(root, files)
    return make


@pytest.fixture
def scan():
    def run(root: Path, **kw):
        return run_scan(root, ScanOptions(**kw))
    return run


@pytest.fixture
def sample_copy(tmp_path):
    dst = tmp_path / "sample"
    shutil.copytree(SAMPLE, dst)
    return dst


def rules_of(out, rule: str):
    return [f for f in out.findings if f.rule == rule]


def by_var(out, rule: str) -> dict:
    return {f.variable: f for f in out.findings if f.rule == rule}
