"""ci.* — CI jobs that run Docker without providing what Compose needs."""
from __future__ import annotations

from ..models import Evidence, Finding, Location, RefForm, Severity
from .context import Context


def rule_ci_compose_inputs(ctx: Context) -> list[Finding]:
    out: list[Finding] = []
    if not ctx.compose or not ctx.ci:
        return out
    # Names Compose takes from the host env with no fallback.
    need: dict[str, list] = {}
    for name, refs in ctx.refs(ctx.compose, {RefForm.PLAIN, RefForm.REQUIRED}).items():
        if ctx.is_builtin(name):
            continue
        need[name] = refs
    if not need:
        return out
    for r in ctx.ci:
        refs_by_job: dict[str, set[str]] = {}
        for ref in r.references:
            refs_by_job.setdefault(ref.scope, set()).add(ref.name)
        for job in r.facts.get("jobs", []):
            if not job.get("runs_docker") or job.get("hidden"):
                continue
            provided = set(job.get("env", [])) | refs_by_job.get(job["id"], set())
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
                    explanation=f"Job '{job['id']}' in {r.file.path} invokes Docker/Compose. Compose reads "
                                f"{name} from the environment with no default, and the job neither sets it in "
                                f"an env block nor reads it from secrets or vars.",
                    impact=("Compose aborts in CI." if required else
                            "The CI stack runs with an empty value, so tests or deploys behave differently "
                            "from local."),
                    remediation=f"Add `{name}: ${{{{ secrets.{name} }}}}` (or vars.{name}) to the job's env, "
                                f"or give the Compose reference a default if CI does not need a real value.",
                    locations=[job_loc, *[x.location for x in refs[:3]]],
                    affected_files=sorted({r.file.path, *(x.location.file for x in refs)}),
                    evidence=[Evidence("Job runs Docker", job_loc),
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
            if d.name in ctx.documented or ctx.is_builtin(d.name) or d.name in seen:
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
