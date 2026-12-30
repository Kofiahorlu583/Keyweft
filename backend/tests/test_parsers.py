from keyweft.limits import DEFAULT_LIMITS
from keyweft.models import FileKind, RefForm, SourceFile, ValueState
from keyweft.parsers.ci import parse_github_actions, parse_gitlab_ci
from keyweft.parsers.compose import parse_compose
from keyweft.parsers.dockerfile import parse_dockerfile
from keyweft.parsers.dotenv import parse_dotenv
from keyweft.parsers.interpolation import find_interpolations
from keyweft.parsers.source import parse_source


def sf(path, kind, role="", env=""):
    return SourceFile(path, kind, 0, "", role, env)


# ---------------------------------------------------------------- interpolation
def test_interpolation_forms():
    found = {(i.name, i.form) for i in find_interpolations(
        "${A} $B ${C:-x} ${D-y} ${E:?err} ${F?e} ${G:+alt} $$H ${{ secrets.I }}")}
    assert found == {("A", RefForm.PLAIN), ("B", RefForm.PLAIN), ("C", RefForm.DEFAULT), ("D", RefForm.DEFAULT),
                     ("E", RefForm.REQUIRED), ("F", RefForm.REQUIRED), ("G", RefForm.ALTERNATE)}


def test_nested_default_is_followed():
    names = [(i.name, i.form) for i in find_interpolations("${A:-${B:-fallback}}")]
    assert ("A", RefForm.DEFAULT) in names and ("B", RefForm.DEFAULT) in names


def test_unterminated_brace_is_ignored():
    assert find_interpolations("${UNCLOSED") == []


# ---------------------------------------------------------------- dotenv
def test_dotenv_comments_quotes_and_empty_values():
    text = '''
# comment
export A=1
B="quoted # not a comment"
C='single'
D=
E=value # inline comment
F="multi
line"
NOEQ
'''
    res = parse_dotenv(sf(".env.example", FileKind.DOTENV, "template"), text)
    names = [d.name for d in res.declarations]
    assert names == ["A", "B", "C", "D", "E", "F"]
    d = {x.name: x for x in res.declarations}
    assert d["D"].value_state == ValueState.EMPTY
    assert d["E"].preview == "value"
    assert d["F"].location.line == 8
    assert any("NOEQ" in i.message for i in res.issues)


def test_dotenv_duplicate_lines_are_kept():
    res = parse_dotenv(sf(".env", FileKind.DOTENV, "local"), "A=1\nA=2\n")
    assert [d.location.line for d in res.declarations] == [1, 2]
    assert res.declarations[0].value_fp != res.declarations[1].value_fp


def test_dotenv_never_previews_real_env_values():
    res = parse_dotenv(sf(".env", FileKind.DOTENV, "local"), "PORT=8080\n")
    assert res.declarations[0].preview is None


def test_dotenv_interpolation_inside_value_is_a_reference():
    res = parse_dotenv(sf(".env.example", FileKind.DOTENV, "template"), "URL=postgres://${DB_USER}@db\n")
    assert [r.name for r in res.references] == ["DB_USER"]


def test_dotenv_unterminated_quote_reports_issue():
    res = parse_dotenv(sf(".env", FileKind.DOTENV, "local"), "A='oops\nB=2\n")
    assert res.issues and "Unterminated" in res.issues[0].message
    assert {d.name for d in res.declarations} == {"A", "B"}


# ---------------------------------------------------------------- compose
COMPOSE = """
x-common: &common
  environment:
    SHARED: ${SHARED_VALUE}
services:
  api:
    <<: *common
    image: "app:${TAG:-latest}"
    env_file:
      - .env
      - path: ./extra.env
        required: false
    environment:
      - A=${A}
      - B
      - C=literal
    build:
      context: ./api
      dockerfile: Dockerfile.prod
      args:
        - VERSION=${VERSION:?}
  db:
    environment:
      PASSWORD: ${DB_PASSWORD:?set it}
      EMPTY:
"""


def test_compose_environment_list_and_map():
    res = parse_compose(sf("docker-compose.yml", FileKind.COMPOSE), COMPOSE, DEFAULT_LIMITS)
    assert not [i for i in res.issues if i.fatal]
    refs = {(r.name, r.form) for r in res.references}
    assert ("A", RefForm.PLAIN) in refs
    assert ("B", RefForm.PASSTHROUGH) in refs
    assert ("TAG", RefForm.DEFAULT) in refs
    assert ("VERSION", RefForm.REQUIRED) in refs
    assert ("DB_PASSWORD", RefForm.REQUIRED) in refs
    assert ("EMPTY", RefForm.PASSTHROUGH) in refs
    assert ("SHARED_VALUE", RefForm.PLAIN) in refs
    decl_names = {d.name for d in res.declarations if d.kind == "compose_env"}
    assert {"A", "B", "C", "PASSWORD", "EMPTY"} <= decl_names


def test_compose_env_file_and_build_facts():
    res = parse_compose(sf("deploy/docker-compose.yml", FileKind.COMPOSE), COMPOSE, DEFAULT_LIMITS)
    paths = {u.path for u in res.env_files}
    assert paths == {"deploy/.env", "deploy/extra.env"}
    api = next(s for s in res.facts["services"] if s["name"] == "api")
    assert api["build"]["dockerfile_path"] == "deploy/api/Dockerfile.prod"
    assert api["environment_style"] == "list"


def test_compose_line_numbers():
    res = parse_compose(sf("docker-compose.yml", FileKind.COMPOSE), COMPOSE, DEFAULT_LIMITS)
    a = next(r for r in res.references if r.name == "A")
    assert a.location.line == 14


def test_compose_dollar_escape_is_not_a_reference():
    res = parse_compose(sf("compose.yml", FileKind.COMPOSE),
                        "services:\n  a:\n    command: echo $$HOME\n", DEFAULT_LIMITS)
    assert res.references == []


def test_malformed_compose_reports_fatal_issue():
    res = parse_compose(sf("compose.yml", FileKind.COMPOSE), "services: [unclosed\n", DEFAULT_LIMITS)
    assert res.issues and res.issues[0].fatal


# ---------------------------------------------------------------- dockerfile
DOCKERFILE = """
# syntax=docker/dockerfile:1
ARG BASE=node:20
FROM ${BASE} AS build
ARG TOKEN
ARG UNUSED_ARG=1
ENV A=1 B="two words" \\
    C=3
ENV LEGACY value with spaces
RUN echo $TOKEN && echo ${HOME}
FROM alpine
EXPOSE ${PORT}
"""


def test_dockerfile_args_envs_and_refs():
    res = parse_dockerfile(sf("Dockerfile", FileKind.DOCKERFILE), DOCKERFILE)
    args = {d.name for d in res.declarations if d.kind == "dockerfile_arg"}
    envs = {d.name for d in res.declarations if d.kind == "dockerfile_env"}
    assert args == {"BASE", "TOKEN", "UNUSED_ARG"}
    assert envs == {"A", "B", "C", "LEGACY"}
    refs = {r.name for r in res.references}
    assert {"BASE", "TOKEN", "PORT"} <= refs
    assert "HOME" not in refs  # shell builtin
    c = next(d for d in res.declarations if d.name == "C")
    assert c.location.line == 7  # continuation keeps the logical line start
    assert [s["name"] for s in res.facts["stages"]] == ["build", "#1"]


# ---------------------------------------------------------------- CI
GHA = """
name: CI
on: push
env:
  WF_LEVEL: x
jobs:
  deploy:
    runs-on: ubuntu-latest
    env:
      DB_URL: ${{ secrets.DATABASE_URL }}
    steps:
      - name: Up
        env:
          STEP_VAR: ${{ vars.SOMETHING }}
        run: |
          docker compose up -d
          echo "$CUSTOM_THING $GITHUB_SHA"
          curl ${{ env.MISSING }}
"""


def test_github_actions_extraction():
    res = parse_github_actions(sf(".github/workflows/ci.yml", FileKind.GITHUB_ACTIONS), GHA, DEFAULT_LIMITS)
    decls = {d.name: d.scope for d in res.declarations}
    assert decls == {"WF_LEVEL": "workflow", "DB_URL": "deploy", "STEP_VAR": "deploy"}
    exprs = {(r.namespace, r.name) for r in res.references if r.form == RefForm.EXPRESSION}
    assert {("secrets", "DATABASE_URL"), ("vars", "SOMETHING"), ("env", "MISSING")} <= exprs
    shell = {r.name for r in res.references if r.form == RefForm.SHELL}
    assert shell == {"CUSTOM_THING"}  # GITHUB_SHA is builtin
    assert len(res.facts["jobs"][0]["compose"]) == 1
    curl = next(r for r in res.references if r.name == "MISSING")
    assert curl.location.line == 18


def test_gitlab_ci_extraction():
    text = """
variables:
  GLOBAL_X: "1"
  WITH_DESC:
    value: "abc"
    description: documented
build:
  variables:
    JOB_VAR: y
  script:
    - docker build --build-arg TOKEN=$NPM_TOKEN .
    - echo $CI_COMMIT_SHA
  rules:
    - if: $DEPLOY_ENABLED == "true"
"""
    res = parse_gitlab_ci(sf(".gitlab-ci.yml", FileKind.GITLAB_CI), text, DEFAULT_LIMITS)
    assert {d.name for d in res.declarations} == {"GLOBAL_X", "WITH_DESC", "JOB_VAR"}
    refs = {r.name for r in res.references}
    assert {"NPM_TOKEN", "DEPLOY_ENABLED"} <= refs and "CI_COMMIT_SHA" not in refs
    assert res.facts["jobs"][0]["compose"] == []  # an image build is not a Compose run


# ---------------------------------------------------------------- source
def test_source_reference_patterns():
    text = 'a = os.environ["A_ONE"]\nb = os.getenv("B_TWO")\nc = process.env.C_THREE\nd = os.environ[name]\n'
    res = parse_source(sf("app.py", FileKind.SOURCE), text)
    assert {r.name for r in res.references} == {"A_ONE", "B_TWO", "C_THREE"}
    assert res.facts["dynamic_env_access"] == 1
