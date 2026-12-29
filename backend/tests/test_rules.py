from conftest import by_var, rules_of

from keyweft.models import Severity
from keyweft.rules import Exclusion
from keyweft.rules.similarity import similarity

BASE_TEMPLATE = """
DATABASE_URL=
REDIS_URL=
JWT_SECRET=
"""


def test_missing_variable_spec_example(project, scan):
    root = project({".env.example": BASE_TEMPLATE, "docker-compose.yml": """
services:
  api:
    environment:
      - DATABASE_URL=${DATABASE_URL}
      - REDIS_URL=${REDIS_URL}
"""})
    out = scan(root)
    missing = by_var(out, "missing.compose")
    assert set(missing) == {"JWT_SECRET"}
    f = missing["JWT_SECRET"]
    assert f.severity == Severity.HIGH
    assert f.title == "JWT_SECRET is missing from Docker Compose"
    assert set(f.affected_files) == {".env.example", "docker-compose.yml"}
    assert f.fix and f.fix["type"] == "compose_add_env" and f.fix["service"] == "api"


def test_env_file_covers_template_variables(project, scan):
    root = project({".env.example": BASE_TEMPLATE, "docker-compose.yml": """
services:
  api:
    env_file: .env
"""})
    assert rules_of(scan(root), "missing.compose") == []


def test_env_file_present_only_covers_its_keys(project, scan):
    root = project({".env.example": BASE_TEMPLATE, "app.env": "DATABASE_URL=\nREDIS_URL=\n",
                    "docker-compose.yml": "services:\n  api:\n    env_file: app.env\n"})
    assert set(by_var(scan(root), "missing.compose")) == {"JWT_SECRET"}


def test_orphaned_reference_semantics(project, scan):
    root = project({".env.example": "A=\n", "docker-compose.yml": """
services:
  api:
    environment:
      - A=${A}
      - REQ=${REQ:?must be set}
      - PLAIN=${PLAIN}
      - DEF=${DEF:-x}
      - ALT=${ALT:+y}
      - PASS
"""})
    o = by_var(scan(root), "orphaned.compose")
    assert o["REQ"].severity == Severity.HIGH
    assert o["PLAIN"].severity == Severity.MEDIUM
    assert o["DEF"].severity == Severity.INFO and "has-default" in o["DEF"].tags
    assert o["PASS"].severity == Severity.MEDIUM
    assert "ALT" not in o and "A" not in o


def test_suspected_rename_with_confidence(project, scan):
    root = project({".env.example": "DATABASE_URL=\nREDIS_URL=\n", "docker-compose.yml": """
services:
  api:
    environment:
      - DB_CONNECTION_URL=${DB_CONNECTION_URL}
      - REDIS_URL=${REDIS_URL}
"""})
    out = scan(root)
    r = rules_of(out, "renamed.suspected")
    assert len(r) == 1
    assert r[0].title == "Suspected rename: DATABASE_URL → DB_CONNECTION_URL"
    assert 0.6 <= r[0].confidence < 0.95
    assert "suspicion" in r[0].explanation
    # both halves remain, cross-linked
    assert "rename-suspect" in by_var(out, "missing.compose")["DATABASE_URL"].tags


def test_unrelated_names_are_not_renames():
    assert similarity("REDIS_URL", "DATABASE_URL") is None          # only generic token shared
    s = similarity("SMTP_HOST", "SMTP_PORT")
    assert s is None or s.score < 0.6
    assert similarity("STRIPE_KEY", "STRIPE_API_KEY").score >= 0.6
    assert similarity("DATABSE_URL", "DATABASE_URL").score >= 0.8  # typo


def test_ci_value_mapping_raises_rename_confidence(project, scan):
    root = project({".env.example": "DATABASE_URL=\n", ".github/workflows/d.yml": """
on: push
jobs:
  deploy:
    runs-on: ubuntu-latest
    env:
      DB_CONNECTION_URL: ${{ secrets.DATABASE_URL }}
    steps:
      - run: echo ok
"""})
    r = rules_of(scan(root), "renamed.suspected")
    assert r and r[0].confidence >= 0.85
    assert any("secrets/vars.DATABASE_URL" in e.label for e in r[0].evidence)


def test_duplicates_with_different_and_same_values(project, scan):
    root = project({".env.example": "A=1\nA=2\nB=x\nB=x\n"})
    d = {f.variable: f for f in rules_of(scan(root), "duplicate.declaration")}
    assert d["A"].severity == Severity.MEDIUM and "values-differ" in d["A"].tags
    assert d["B"].severity == Severity.LOW


def test_case_variants(project, scan):
    root = project({".env.example": "API_KEY=\nApi_Key=\n"})
    assert rules_of(scan(root), "duplicate.case_variant")


def test_unused_tiers(project, scan):
    files = {".env.example": "USED=\nDEAD=\n", "src/app.py": 'import os\nos.environ["USED"]\n'}
    root = project(files)
    without = scan(root)
    with_src = scan(root, include_source=True)
    assert {f.variable for f in rules_of(without, "unused.potential")} == {"USED", "DEAD"}
    confirmed = by_var(with_src, "unused.confirmed")
    assert set(confirmed) == {"DEAD"} and confirmed["DEAD"].confidence == 0.9


def test_unused_confidence_drops_with_dynamic_access(project, scan):
    root = project({".env.example": "DEAD=\n", "app.py": "import os\nos.environ[name]\n"})
    f = by_var(scan(root, include_source=True), "unused.confirmed")["DEAD"]
    assert f.confidence == 0.6


def test_dockerfile_arg_and_build_args(project, scan):
    root = project({".env.example": "X=\n", "Dockerfile": "FROM alpine\nARG USED\nARG IDLE\nRUN echo $USED\n",
                    "docker-compose.yml": """
services:
  api:
    build:
      context: .
      args:
        USED: "1"
        NOT_DECLARED: "2"
    environment:
      - X=${X}
"""})
    out = scan(root)
    assert set(by_var(out, "unused.dockerfile_arg")) == {"IDLE"}
    assert set(by_var(out, "cross_file.build_arg_unconsumed")) == {"NOT_DECLARED"}


def test_ci_job_running_compose_without_inputs(project, scan):
    root = project({".env.example": "A=\nB=\n", "docker-compose.yml": """
services:
  api:
    environment:
      - A=${A:?}
      - B=${B}
      - C=${C:-default}
""", ".github/workflows/deploy.yml": """
on: push
jobs:
  deploy:
    runs-on: ubuntu-latest
    env:
      B: ${{ secrets.B }}
    steps:
      - run: docker compose up -d
  lint:
    runs-on: ubuntu-latest
    steps:
      - run: npm run lint
"""})
    ci = rules_of(scan(root), "ci.compose_input_missing")
    assert [(f.variable, f.severity) for f in ci] == [("A", Severity.HIGH)]


def test_orphaned_ci_env_expression(project, scan):
    root = project({".github/workflows/a.yml": """
on: push
env:
  SET_HERE: x
jobs:
  j:
    runs-on: ubuntu-latest
    steps:
      - run: echo ${{ env.SET_HERE }} ${{ env.NOT_SET }}
"""})
    assert set(by_var(scan(root), "orphaned.ci_env")) == {"NOT_SET"}


def test_environment_file_drift(project, scan):
    root = project({".env.example": "A=\nJWT_SECRET=\n", ".env.production": "A=1\nEXTRA=2\n"})
    out = scan(root)
    miss = by_var(out, "cross_file.environment_missing")
    assert miss["JWT_SECRET"].severity == Severity.HIGH
    assert set(by_var(out, "cross_file.environment_undocumented")) == {"EXTRA"}


def test_no_template_finding(project, scan):
    root = project({"docker-compose.yml": "services:\n  a:\n    environment:\n      - X=${X}\n"})
    assert rules_of(scan(root), "project.no_template")


def test_builtins_are_never_reported(project, scan):
    root = project({".env.example": "A=\n", "docker-compose.yml": """
services:
  api:
    environment:
      - A=${A}
      - HTTP_PROXY=${HTTP_PROXY}
      - SHA=${GITHUB_SHA}
"""})
    assert by_var(scan(root), "orphaned.compose") == {}


def test_exclusions_suppress(project, scan):
    root = project({".env.example": BASE_TEMPLATE, "docker-compose.yml": "services:\n  api:\n    environment:\n      - X=1\n"})
    from keyweft.engine import ScanOptions, run_scan
    out = run_scan(root, ScanOptions(exclusions=[Exclusion("missing.*", "JWT_*")]))
    assert "JWT_SECRET" not in {f.variable for f in out.findings}
    assert "JWT_SECRET" in {f.variable for f in out.suppressed}


def test_fingerprints_are_stable_across_line_moves(project, scan):
    root = project({".env.example": "JWT_SECRET=\n", "docker-compose.yml": "services:\n  a:\n    environment:\n      - X=1\n"})
    fp1 = by_var(scan(root), "missing.compose")["JWT_SECRET"].fingerprint
    (root / ".env.example").write_text("# moved\n\nJWT_SECRET=\n")
    fp2 = by_var(scan(root), "missing.compose")["JWT_SECRET"].fingerprint
    assert fp1 == fp2


def test_consistent_project_has_no_findings(project, scan):
    """False-positive guard: a correct project yields nothing."""
    root = project({
        ".env.example": "DATABASE_URL=\nPORT=8080\n",
        "docker-compose.yml": "services:\n  api:\n    build: .\n    environment:\n      - DATABASE_URL=${DATABASE_URL}\n      - PORT=${PORT:-8080}\n",
        "Dockerfile": "FROM node:20\nENV NODE_ENV=production\nCMD [\"node\", \"server.js\"]\n",
        ".github/workflows/ci.yml": """
on: push
jobs:
  deploy:
    runs-on: ubuntu-latest
    env:
      DATABASE_URL: ${{ secrets.DATABASE_URL }}
    steps:
      - run: docker compose up -d
""",
    })
    out = scan(root)
    assert out.findings == [], [f.title for f in out.findings]
    assert out.summary["health"] == 100


def test_sample_repo_expected_findings(sample_copy, scan):
    out = scan(sample_copy, include_source=True)
    rules = {(f.rule, f.variable) for f in out.findings}
    expected = {
        ("missing.compose", "JWT_SECRET"), ("missing.compose", "DATABASE_URL"),
        ("orphaned.compose", "S3_BUCKET"), ("orphaned.compose", "QUEUE_CONCURRENCY"),
        ("orphaned.compose", "OTEL_EXPORTER_ENDPOINT"),
        ("renamed.suspected", "DB_CONNECTION_URL"), ("duplicate.declaration", "LOG_LEVEL"),
        ("unused.confirmed", "LEGACY_REPORTS_BUCKET"), ("unused.dockerfile_arg", "NPM_TOKEN"),
        ("cross_file.build_arg_unconsumed", "NODE_ENV"), ("orphaned.ci_env", "HEALTHCHECK_URL"),
        ("ci.compose_input_missing", "QUEUE_CONCURRENCY"),
    }
    assert expected <= rules, expected - rules
    assert out.summary["parse_errors"] == 0
