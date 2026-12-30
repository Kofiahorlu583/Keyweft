"""missing.compose — a documented variable never reaches Docker Compose."""
from __future__ import annotations

from ..models import Evidence, Finding, Location, RefForm, Severity
from .context import Context


def compose_mentions(ctx: Context) -> set[str]:
    names = set(ctx.refs(ctx.compose).keys())
    names |= set(ctx.decls(ctx.compose).keys())
    return names


def missing_in_compose(ctx: Context) -> dict[str, dict]:
    """Documented names that Compose does not deliver, with the reasons kept.

    Shared with the rename and unused rules so the three rules agree on one
    definition.
    """
    if not ctx.compose or not ctx.baseline:
        return {}
    if not _compose_runs_the_app(ctx):
        return {}
    mentions = compose_mentions(ctx)
    expected = {d.name for r in ctx.runtime_baseline() for d in r.declarations}
    docker_env = ctx.decls(ctx.dockerfiles, {"dockerfile_env"})
    docker_arg = ctx.decls(ctx.dockerfiles, {"dockerfile_arg"})
    ci_refs = ctx.refs(ctx.ci)
    ci_decls = ctx.decls(ctx.ci)
    code = ctx.code_refs()
    out: dict[str, dict] = {}
    for name, decls in ctx.documented.items():
        if name in mentions or name not in expected or ctx.is_builtin(name):
            continue
        if ctx.env_file_coverage(name):
            continue
        if name in docker_env or name in docker_arg:
            continue  # image default or build-time arg; handled by the build-arg rules
        used_in_code = name in code
        if ctx.source_scanning and not used_in_code:
            continue  # unused rule reports it with stronger evidence
        ci_seen = [x.location for x in ci_refs.get(name, [])] + [x.location for x in ci_decls.get(name, [])]
        out[name] = {"decls": decls, "code": code.get(name, []), "ci": ci_seen}
    return out


def _compose_runs_the_app(ctx: Context) -> bool:
    """False when Compose only starts ready-made images that share no variable
    with the template, such as a database for local development. The
    application then runs outside Compose and gets its variables elsewhere."""
    for c in ctx.compose:
        if any(r.name in ctx.documented for r in c.references):
            return True
        for svc in c.facts.get("services", []):
            if svc.get("build") or svc.get("env_files") or not svc.get("image"):
                return True
            if any(k["name"] in ctx.documented for k in svc.get("env_keys", [])):
                return True
    return False


def _pick_service(ctx: Context) -> tuple[str, dict] | None:
    """Service most likely to need template variables: the one already
    referencing the most documented names and having an environment block."""
    best = None
    for c in ctx.compose:
        refs_by_scope: dict[str, int] = {}
        for r in c.references:
            if r.name in ctx.documented:
                refs_by_scope[r.scope] = refs_by_scope.get(r.scope, 0) + 1
        for svc in c.facts.get("services", []):
            if not svc.get("environment_line"):
                continue
            score = (refs_by_scope.get(svc["name"], 0), 1 if svc.get("build") else 0)
            if best is None or score > best[0]:
                best = (score, c.file.path, svc)
    if best is None:
        return None
    return best[1], best[2]


def rule_missing_compose(ctx: Context) -> list[Finding]:
    out: list[Finding] = []
    missing = missing_in_compose(ctx)
    if not missing:
        return out
    target = _pick_service(ctx)
    compose_path = target[0] if target else ctx.compose[0].file.path
    for name, info in sorted(missing.items()):
        decls = info["decls"]
        d0 = decls[0]
        code_refs = info["code"]
        secret = any(d.is_secret_like for d in decls)
        ci_locs = info["ci"]
        # Without a secret-like name, a read in code or a value in CI, nothing
        # says the variable is required; many templates list optional settings.
        sev = Severity.HIGH if (secret or code_refs) else Severity.MEDIUM if ci_locs else Severity.LOW
        ev = [Evidence("Declared in template", d.location, f"value: {d.value_state.value}") for d in decls]
        ev.append(Evidence("No reference in Compose", Location(compose_path, 0),
                           "No ${" + name + "} interpolation, environment entry or covering env_file"))
        for r in code_refs[:3]:
            ev.append(Evidence("Read by application code", r.location))
        for loc in ci_locs[:2]:
            ev.append(Evidence("Also provided in CI", loc, loc.context))
        fix = None
        if target:
            path, svc = target
            line_text = f"{name}=${{{name}}}" if svc["environment_style"] == "list" else f"{name}: ${{{name}}}"
            fix = {"type": "compose_add_env", "file": path, "service": svc["name"], "entry": line_text,
                   "summary": f"Add {name} to the environment of service '{svc['name']}'"}
        explanation = (f"{name} is declared in {d0.location.file} but no Compose service references it, and no "
                       f"env_file that would carry it is loaded.")
        if ci_locs:
            explanation += (" CI provides it, which suggests the application needs it at runtime. If it is only "
                            "used by CI tooling, exclude this finding.")
        if not ctx.source_scanning and not code_refs:
            explanation += (" Application source was not scanned, so the variable may also be unused. If the "
                            "app does not read it, remove it from the template instead.")
        out.append(Finding(
            rule="missing.compose", category="missing", severity=sev,
            title=f"{name} is missing from Docker Compose",
            variable=name, explanation=explanation,
            impact="Containers start without this variable. Code that reads it gets an empty value or crashes "
                   "at startup, and it typically fails only after deploy.",
            remediation=f"Add {name} to the relevant service's environment, for example `- {name}=${{{name}}}`, "
                        f"or add an env_file. If the service does not need it, exclude this finding.",
            locations=[d.location for d in decls] + [Location(compose_path, 0)],
            affected_files=sorted({d.location.file for d in decls} | {compose_path}),
            evidence=ev, environment=d0.scope or "example", fix=fix,
            tags=["secret-like"] if secret else [],
        ))
    return out


def rule_missing_production(ctx: Context) -> list[Finding]:
    """cross_file.environment — template keys absent from a committed environment file."""
    out: list[Finding] = []
    if not ctx.baseline_is_template:
        return out
    for envr in ctx.env_files + ctx.locals:
        names = {d.name for d in envr.declarations}
        env_name = envr.file.env_name or "local"
        prodlike = env_name in ("production", "prod", "staging", "stage")
        template = ctx.template_for(envr)
        wanted: dict[str, list] = {}
        for d in template.declarations if template else []:
            wanted.setdefault(d.name, []).append(d)
        # A file that sets only a few of the template's names is a set of
        # overrides (typical for .env.test), not a copy that fell behind.
        overlap = len(names & set(wanted)) / len(wanted) if wanted else 0.0
        if overlap < (0.25 if prodlike else 0.5):
            wanted = {}
        for name, decls in sorted(wanted.items()):
            if name in names:
                continue
            secret = any(d.is_secret_like for d in decls)
            sev = Severity.HIGH if (prodlike and secret) else Severity.MEDIUM if prodlike else Severity.LOW
            out.append(Finding(
                rule="cross_file.environment_missing", category="cross_file", severity=sev,
                title=f"{name} is not set in {envr.file.path}",
                variable=name,
                explanation=f"The template declares {name}, but the '{env_name}' environment file does not.",
                impact=f"Anything loading {envr.file.path} runs without {name}.",
                remediation=f"Add {name}= to {envr.file.path}, or remove it from the template if it is obsolete.",
                locations=[decls[0].location, Location(envr.file.path, 0)],
                affected_files=sorted({decls[0].location.file, envr.file.path}),
                evidence=[Evidence("Declared in template", decls[0].location),
                          Evidence(f"Absent from {env_name} environment", Location(envr.file.path, 0))],
                environment=env_name,
            ))
        for d in envr.declarations:
            if d.name in ctx.documented or d.name in ctx.commented or ctx.is_builtin(d.name):
                continue
            out.append(Finding(
                rule="cross_file.environment_undocumented", category="cross_file", severity=Severity.LOW,
                title=f"{d.name} is set in {envr.file.path} but not documented",
                variable=d.name,
                explanation=f"{d.name} appears in the '{env_name}' environment file but not in the template.",
                impact="New developers and new environments will not know the variable exists.",
                remediation=f"Add `{d.name}=` to the template with a comment describing it.",
                locations=[d.location], affected_files=sorted({d.location.file, *ctx.baseline_paths()}),
                evidence=[Evidence(f"Declared in {env_name} environment", d.location)],
                environment=env_name,
                fix=_template_append(ctx, d.name),
            ))
    return out


def _template_append(ctx: Context, name: str) -> dict | None:
    t = ctx.primary_baseline()
    if t is None or not ctx.baseline_is_template:
        return None
    return {"type": "dotenv_append", "file": t.file.path, "entry": f"{name}=",
            "summary": f"Document {name} in {t.file.path} (empty value; never a real secret)"}


template_append = _template_append
HOST = {RefForm.PLAIN, RefForm.REQUIRED, RefForm.PASSTHROUGH}
