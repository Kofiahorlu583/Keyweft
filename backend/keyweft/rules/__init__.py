"""Rule registry, exclusion handling and finding fingerprints."""
from __future__ import annotations

import fnmatch
import hashlib
from dataclasses import dataclass
from typing import Callable

from ..models import Evidence, Finding, Location, Severity
from .ci import rule_ci_compose_inputs, rule_ci_undocumented
from .context import Context
from .duplicates import rule_duplicates
from .missing import rule_missing_compose, rule_missing_production
from .orphaned import rule_orphaned_ci_env, rule_orphaned_compose
from .renamed import rule_renamed
from .unused import rule_build_args, rule_unused

Rule = Callable[[Context], list[Finding]]

RULES: list[tuple[str, Rule]] = [
    ("missing", rule_missing_compose),
    ("orphaned", rule_orphaned_compose),
    ("orphaned", rule_orphaned_ci_env),
    ("renamed", rule_renamed),
    ("unused", rule_unused),
    ("duplicate", rule_duplicates),
    ("ci", rule_ci_compose_inputs),
    ("ci", rule_ci_undocumented),
    ("cross_file", rule_missing_production),
    ("cross_file", rule_build_args),
]

RULE_CATALOG = [
    {"id": "missing.compose", "category": "missing", "summary": "Documented variable never reaches Docker Compose"},
    {"id": "orphaned.compose", "category": "orphaned", "summary": "Compose interpolates a variable no template declares"},
    {"id": "orphaned.ci_env", "category": "ci", "summary": "Workflow reads env.X that is never set"},
    {"id": "renamed.suspected", "category": "renamed", "summary": "Undocumented name closely resembles a documented one"},
    {"id": "unused.confirmed", "category": "unused", "summary": "Declared, and unused in config and scanned source"},
    {"id": "unused.potential", "category": "unused", "summary": "Declared, unused in config; source not scanned"},
    {"id": "unused.dockerfile_arg", "category": "unused", "summary": "Dockerfile ARG never expanded"},
    {"id": "duplicate.declaration", "category": "duplicate", "summary": "Same name declared twice in one scope"},
    {"id": "duplicate.case_variant", "category": "duplicate", "summary": "Names differing only by case"},
    {"id": "ci.compose_input_missing", "category": "ci", "summary": "CI job runs Docker without a needed variable"},
    {"id": "ci.undocumented", "category": "ci", "summary": "CI provides a Compose variable the template lacks"},
    {"id": "cross_file.environment_missing", "category": "cross_file", "summary": "Template key absent from an environment file"},
    {"id": "cross_file.environment_undocumented", "category": "cross_file", "summary": "Environment file key absent from template"},
    {"id": "cross_file.build_arg_unconsumed", "category": "cross_file", "summary": "build.args value the Dockerfile never declares"},
    {"id": "project.no_template", "category": "missing", "summary": "No environment template found"},
]


@dataclass
class Exclusion:
    rule: str = "*"          # glob over rule id
    variable: str = "*"      # glob over variable name
    file: str = "*"          # glob over any affected file
    reason: str = ""

    def matches(self, f: Finding) -> bool:
        if not fnmatch.fnmatchcase(f.rule, self.rule or "*"):
            return False
        if not fnmatch.fnmatchcase(f.variable, self.variable or "*"):
            return False
        if self.file and self.file != "*":
            return any(fnmatch.fnmatchcase(p, self.file) for p in f.affected_files)
        return True


def fingerprint(f: Finding) -> str:
    """Stable across scans: independent of line numbers and wording."""
    extra = ",".join(sorted(t for t in f.tags if t.startswith("from:")))
    basis = "|".join([f.rule, f.variable, ",".join(sorted(f.affected_files)), extra])
    return hashlib.sha256(basis.encode()).hexdigest()[:20]


def run_rules(ctx: Context, exclusions: list[Exclusion] | None = None) -> tuple[list[Finding], list[Finding]]:
    """Returns (active, suppressed)."""
    findings: list[Finding] = []
    if not ctx.baseline and (ctx.compose or ctx.ci or ctx.dockerfiles):
        findings.append(Finding(
            rule="project.no_template", category="missing", severity=Severity.MEDIUM,
            title="No environment template (.env.example) found",
            variable="*",
            explanation="Keyweft compares every source against a documented baseline, normally .env.example. "
                        "None was found, so cross-file checks that need a baseline were skipped.",
            impact="Nobody, Keyweft included, can tell which variables a fresh environment needs.",
            remediation="Commit a .env.example listing every variable with empty or placeholder values.",
            locations=[Location(".", 0)], affected_files=[], evidence=[],
        ))
    for _cat, rule in RULES:
        findings.extend(rule(ctx))
    # Cross-link suspected renames with their missing/orphaned halves.
    renames = [(next((t[5:] for t in f.tags if t.startswith("from:")), ""), f.variable)
               for f in findings if f.rule == "renamed.suspected"]
    for f in findings:
        for old, new in renames:
            if (f.rule == "missing.compose" and f.variable == old) or (f.rule == "orphaned.compose" and f.variable == new):
                f.evidence.append(Evidence("Possibly a rename", None, f"{old} → {new}. See the suspected-rename finding"))
                if "rename-suspect" not in f.tags:
                    f.tags.append("rename-suspect")
    for f in findings:
        f.fingerprint = fingerprint(f)
    # De-duplicate identical fingerprints (keep the most severe)
    uniq: dict[str, Finding] = {}
    for f in findings:
        cur = uniq.get(f.fingerprint)
        if cur is None or f.severity.rank < cur.severity.rank:
            uniq[f.fingerprint] = f
    active, suppressed = [], []
    for f in uniq.values():
        (suppressed if any(e.matches(f) for e in (exclusions or [])) else active).append(f)
    key = lambda f: (f.severity.rank, f.category, f.variable)
    return sorted(active, key=key), sorted(suppressed, key=key)
