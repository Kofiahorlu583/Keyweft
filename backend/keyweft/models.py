"""Core data model for the analysis engine.

Everything here is value-free by construction: a ``Declaration`` records the
*state* of a value (empty / set / secret / placeholder) and at most a short
redacted preview, never the raw value.
"""
from __future__ import annotations

from dataclasses import dataclass, field, asdict
from enum import Enum
from typing import Any


class FileKind(str, Enum):
    DOTENV = "dotenv"
    COMPOSE = "compose"
    DOCKERFILE = "dockerfile"
    GITHUB_ACTIONS = "github_actions"
    GITLAB_CI = "gitlab_ci"
    SOURCE = "source"


class DotenvRole(str, Enum):
    TEMPLATE = "template"      # .env.example / .sample / .template / .dist
    LOCAL = "local"            # .env
    ENVIRONMENT = "environment"  # .env.production, .env.staging, ...


class RefForm(str, Enum):
    """How a variable is referenced. Semantics differ:

    plain       ${VAR} / $VAR     -> empty string + warning if unset
    default     ${VAR:-x} ${VAR-x} -> falls back to x
    required    ${VAR:?e} ${VAR?e} -> hard error if unset
    alternate   ${VAR:+x}         -> x only when set; never errors
    passthrough compose `- VAR`   -> copied from host env if set
    expression  ${{ secrets.VAR }} / ${{ vars.VAR }} / ${{ env.VAR }}
    shell       $VAR inside a CI `run:` / `script:` block (weak evidence)
    code        os.environ["VAR"], process.env.VAR, ... (opt-in)
    """
    PLAIN = "plain"
    DEFAULT = "default"
    REQUIRED = "required"
    ALTERNATE = "alternate"
    PASSTHROUGH = "passthrough"
    EXPRESSION = "expression"
    SHELL = "shell"
    CODE = "code"


class ValueState(str, Enum):
    EMPTY = "empty"
    SET = "set"
    PLACEHOLDER = "placeholder"
    SECRET = "secret"
    INTERPOLATED = "interpolated"


class Severity(str, Enum):
    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"
    INFO = "info"

    @property
    def rank(self) -> int:
        return SEVERITY_ORDER.index(self)


SEVERITY_ORDER = [Severity.CRITICAL, Severity.HIGH, Severity.MEDIUM, Severity.LOW, Severity.INFO]


@dataclass
class Location:
    file: str           # project-relative POSIX path
    line: int           # 1-based; 0 when unknown
    context: str = ""   # e.g. "service api", "job deploy / step 3"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class Declaration:
    """A place where a variable is *defined* (given a name, maybe a value)."""
    name: str
    location: Location
    kind: str                      # dotenv | compose_env | dockerfile_env | dockerfile_arg | ci_env | build_arg
    value_state: ValueState
    preview: str | None = None     # redacted, short, only for non-sensitive template values
    value_fp: str | None = None    # short keyed hash for equality checks (never reversible to value)
    scope: str = ""                # dotenv environment name (example, production) or service/job
    block: str = ""                # the mapping that holds it; "merged" when it came in through a YAML merge key
    is_secret_like: bool = False


@dataclass
class Reference:
    """A place where a variable is *consumed*."""
    name: str
    location: Location
    form: RefForm
    has_default: bool = False
    namespace: str = ""            # secrets | vars | env (GitHub expressions), "" otherwise
    scope: str = ""                # service / job / step


@dataclass
class EnvFileUse:
    """A compose service loading an env_file (covers every key in it)."""
    service: str
    path: str                      # project-relative (may not exist)
    location: Location
    exists: bool = False


@dataclass
class ParseIssue:
    file: str
    line: int
    message: str                   # already scrubbed
    fatal: bool = False


@dataclass
class SourceFile:
    path: str                      # project-relative POSIX
    kind: FileKind
    size: int
    sha256: str
    role: str = ""                 # dotenv role or "" ; compose services listed in meta
    env_name: str = ""             # for dotenv: example / local / production ...
    meta: dict[str, Any] = field(default_factory=dict)


@dataclass
class ParseResult:
    file: SourceFile
    declarations: list[Declaration] = field(default_factory=list)
    references: list[Reference] = field(default_factory=list)
    env_files: list[EnvFileUse] = field(default_factory=list)
    issues: list[ParseIssue] = field(default_factory=list)
    # Generic per-file facts rules may need (e.g. compose services, "runs docker compose")
    facts: dict[str, Any] = field(default_factory=dict)


@dataclass
class Evidence:
    label: str
    location: Location | None = None
    detail: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {"label": self.label, "detail": self.detail,
                "location": self.location.to_dict() if self.location else None}


@dataclass
class Finding:
    rule: str                      # rule id, e.g. "missing.compose"
    category: str                  # missing | orphaned | renamed | unused | duplicate | ci | cross_file
    severity: Severity
    title: str
    variable: str
    explanation: str               # why the engine flagged this
    impact: str                    # why it matters
    remediation: str
    locations: list[Location]
    affected_files: list[str]
    evidence: list[Evidence] = field(default_factory=list)
    confidence: float | None = None
    environment: str = ""
    fix: dict[str, Any] | None = None  # machine-applicable remediation descriptor
    tags: list[str] = field(default_factory=list)
    fingerprint: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "rule": self.rule, "category": self.category, "severity": self.severity.value,
            "title": self.title, "variable": self.variable, "explanation": self.explanation,
            "impact": self.impact, "remediation": self.remediation,
            "locations": [l.to_dict() for l in self.locations],
            "affected_files": self.affected_files,
            "evidence": [e.to_dict() for e in self.evidence],
            "confidence": self.confidence, "environment": self.environment,
            "fix": self.fix, "tags": self.tags, "fingerprint": self.fingerprint,
        }
