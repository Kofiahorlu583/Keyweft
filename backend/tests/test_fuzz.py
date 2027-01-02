"""Property-based tests: generated input must never crash the engine or leak a value."""
import re
import string
import tempfile
from pathlib import Path

from hypothesis import HealthCheck, assume, given, settings
from hypothesis import strategies as st

from keyweft.engine import ScanOptions, run_scan
from keyweft.redaction import redact_line, scrub_text
from keyweft.safefs import BoundaryError, clean_relative

FAST = settings(max_examples=60, deadline=None, derandomize=True, suppress_health_check=[HealthCheck.too_slow])
NAMES = (".env.example", ".env", "docker-compose.yml", "Dockerfile", ".github/workflows/ci.yml", ".gitlab-ci.yml")
# Text made of the characters these formats give meaning to finds more than random Unicode does.
noisy = st.text(alphabet=st.one_of(st.sampled_from("${}:=-#'\"\\\n\t []&*|>%@`!?,"), st.sampled_from("ABenvrusfom01"), st.characters(codec="utf-8")), max_size=300)


@FAST
@given(name=st.sampled_from(NAMES), text=noisy)
def test_arbitrary_file_content_never_crashes_a_scan(name, text):
    with tempfile.TemporaryDirectory() as d:
        target = Path(d) / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8", newline="")
        out = run_scan(Path(d), ScanOptions(include_source=True))
    assert 0 <= out.summary["health"] <= 100


secret = st.text(alphabet=string.ascii_letters + string.digits, min_size=12, max_size=40)


@FAST
@given(key=st.sampled_from(["API_KEY", "DB_PASSWORD", "JWT_SECRET", "PORT", "x"]), value=secret, quote=st.sampled_from(["", "'", '"']))
def test_real_env_lines_never_show_their_value(key, value, quote):
    assert value not in redact_line(f"{key}={quote}{value}{quote}", "dotenv", True)


@FAST
@given(user=secret, password=secret)
def test_url_credentials_are_always_scrubbed(user, password):
    assume(password not in user)
    assert password not in scrub_text(f"see postgres://{user}:{password}@db:5432/app for details")


@FAST
@given(path=st.text(alphabet="./\\aC:~ \x00", max_size=20))
def test_cleaned_paths_never_climb_out(path):
    try:
        rel = clean_relative(path)
    except BoundaryError:
        return
    assert ".." not in rel.split("/") and not rel.startswith("/") and not re.match(r"[A-Za-z]:", rel)
