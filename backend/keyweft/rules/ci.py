"""ci.* — CI jobs that run Docker Compose without providing what Compose needs."""
from __future__ import annotations

import posixpath
import re

from ..models import Evidence, Finding, Location, ParseResult, RefForm, Severity
from .context import Context


DEFAULT_COMPOSE_RE = re.compile(r"^(docker-)?compose(\.override)?\.ya?ml$")


def _compose_files(ctx: Context, call: dict) -> list[ParseResult]:
    """The Compose files one `docker compose` call reads; empty when that cannot be told."""
    where = call["dir"]
    if where is None:
        return []
    if not call["files"]:
        base = posixpath.normpath(where) if where else "."
        return [c for c in ctx.compose if (posixpath.dirname(c.file.path) or ".") == base
                and DEFAULT_COMPOSE_RE.match(posixpath.basename(c.file.path))]
    found = []
    for f in call["files"]:
        hit = ctx.by_path.get(posixpath.normpath(posixpath.join(where, f)))
        if hit is None or hit not in ctx.compose:
            return []
        found.append(hit)
    return found


def _committed_env(ctx: Context, files: list[ParseResult]) -> set[str]:
    """Names in a committed .env beside the Compose file, which Compose loads by itself."""
    out: set[str] = set()
    for c in files:
        env = ctx.by_path.get(posixpath.join(posixpath.dirname(c.file.path), ".env"))
        if env is not None:
            out |= {d.name for d in env.declarations}
    return out


def rule_ci_compose_inputs(ctx: Context) -> list[Finding]:
    out: list[Finding] = []
    if not ctx.compose or not ctx.ci:
        return out
    for r in ctx.ci:
        refs_by_job: dict[str, set[str]] = {}
        for ref in r.references:
            if ref.form == RefForm.EXPRESSION:
                refs_by_job.setdefault(ref.scope, set()).add(ref.name)
        for job in r.facts.get("jobs", []):
            env = set(job.get("env", []))
            if job.get("hidden") or job.get("writes_env") or "COMPOSE_FILE" in env:
                continue
            files: list[ParseResult] = []
            for call in job.get("compose", []):
                files += [f for f in _compose_files(ctx, call) if f not in files]
            if not files:
                continue
            # Names Compose takes from the job's environment with no fallback.
            need = {n: refs for n, refs in ctx.refs(files, {RefForm.PLAIN, RefForm.REQUIRED}).items()
                    if not ctx.is_builtin(n)}
            provided = (env | set(job.get("assigned", [])) | set(r.facts.get("exported", []))
                        | refs_by_job.get(job["id"], set()) | _committed_env(ctx, files))
            for name, refs in sorted(need.items()):
                if name in provided:
                    continue
                required = any(x.form == RefForm.REQUIRED for x in refs)
                job_loc = Location(r.file.path, job["line"], f"job {job['id']}")
                out.append(Finding(
                    rule="ci.compose_input_missing", category="ci",
                    severity=Severity.HIGH if required else Severity.MEDIUM,
                    title=f"CI job '{job['id']}' runs Docker but does not provide {name}",
                    variable=name,
                    explanation=f"Job '{job['id']}' in {r.file.path} runs Docker Compose. Compose reads "
                                f"{name} from the environment with no default, and the job neither sets it in "
                                f"an env block nor reads it from secrets or vars.",
                    impact=("Compose aborts in CI." if required else
                            "The CI stack runs with an empty value, so tests or deploys behave differently "
                            "from local."),
                    remediation=f"Add `{name}: ${{{{ secrets.{name} }}}}` (or vars.{name}) to the job's env, "
                                f"or give the Compose reference a default if CI does not need a real value.",
                    locations=[job_loc, *[x.location for x in refs[:3]]],
                    affected_files=sorted({r.file.path, *(x.location.file for x in refs)}),
                    evidence=[Evidence("Job runs Docker Compose", job_loc),
                              *[Evidence(f"Compose needs {name} ({x.form.value})", x.location, x.location.context)
                                for x in refs[:3]]],
                    environment="ci",
                ))
    return out


def rule_ci_undocumented(ctx: Context) -> list[Finding]:
    """CI env names that are not documented anywhere and not consumed by Compose."""
    out: list[Finding] = []
    if not ctx.baseline_is_template:
        return out
    compose_names = set(ctx.refs(ctx.compose).keys())
    for r in ctx.ci:
        seen = set()
        for d in r.declarations:
            if d.name in ctx.documented or d.name in ctx.commented or ctx.is_builtin(d.name) or d.name in seen:
                continue
            seen.add(d.name)
            if d.name not in compose_names:
                continue  # CI-internal variables are fine
            out.append(Finding(
                rule="ci.undocumented", category="ci", severity=Severity.LOW,
                title=f"CI sets {d.name} for Compose, but the template does not document it",
                variable=d.name,
                explanation=f"{r.file.path} provides {d.name}, which Compose consumes, but no environment "
                            f"template lists it. CI knows about it and local setups do not.",
                impact="Local and CI environments drift. Developers find out from a failing container.",
                remediation=f"Add `{d.name}=` to the environment template.",
                locations=[d.location], affected_files=sorted({r.file.path, *ctx.baseline_paths()}),
                evidence=[Evidence("Set in CI", d.location, d.location.context)],
                environment="ci",
            ))
    return out
