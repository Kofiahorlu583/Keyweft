"""unused.* — declared variables nothing appears to consume.

Three tiers, kept apart on purpose:

* ``unused.confirmed`` — source scanning is on, and no config file *or*
  application file references the name. "Confirmed" means confirmed
  **within the scanned scope**. Dynamic env access lowers the confidence.
* ``unused.potential`` — source scanning is off, nothing in config
  references it, and there is no Compose file (otherwise missing.compose
  covers the case). Code outside the scanner's scope may still read it.
* ``unused.dockerfile_arg`` — an ``ARG`` never expanded in its Dockerfile.
  RUN commands can still see it as an environment variable, so this is a
  potential finding.
"""
from __future__ import annotations

from ..models import Evidence, Finding, Location, RefForm, Severity
from .context import Context


def _config_consumers(ctx: Context) -> set[str]:
    names: set[str] = set()
    for group in (ctx.compose, ctx.dockerfiles, ctx.ci):
        names |= set(ctx.refs(group).keys())
        names |= set(ctx.decls(group).keys())
    # Interpolation inside other dotenv values (DATABASE_URL=...${DB_USER}...)
    for r in ctx.results:
        if r.file.kind.value == "dotenv":
            names |= {ref.name for ref in r.references}
    return names


def rule_unused(ctx: Context) -> list[Finding]:
    out: list[Finding] = []
    if not ctx.baseline:
        return out
    consumers = _config_consumers(ctx)
    code = ctx.code_refs()
    for name, decls in sorted(ctx.documented.items()):
        if name in consumers:
            continue
        loc = decls[0].location
        if ctx.source_scanning:
            if name in code:
                continue
            conf = 0.9 if ctx.dynamic_env_access == 0 else 0.6
            note = ("" if ctx.dynamic_env_access == 0 else
                    f" {ctx.dynamic_env_access} dynamic environment lookups were found in code. Those cannot "
                    f"be resolved statically, so confidence is lower.")
            out.append(Finding(
                rule="unused.confirmed", category="unused", severity=Severity.LOW,
                title=f"{name} is declared but never used",
                variable=name,
                explanation=f"{name} is declared in {loc.file}, and no Compose file, Dockerfile, CI workflow or "
                            f"scanned application file references it.{note}",
                impact="Dead configuration. People keep setting a value nothing reads, and real gaps are "
                       "harder to see.",
                remediation=f"Remove {name} from {loc.file} if it is obsolete.",
                locations=[d.location for d in decls], affected_files=sorted({d.location.file for d in decls}),
                evidence=[Evidence("Declared", d.location) for d in decls] +
                         [Evidence("Scope searched", None, "config files + application source")],
                confidence=conf, tags=["confirmed-in-scope"],
            ))
        elif not ctx.compose and not ctx.env_file_coverage(name):
            out.append(Finding(
                rule="unused.potential", category="unused", severity=Severity.INFO,
                title=f"{name} may be unused",
                variable=name,
                explanation=f"No supported configuration file references {name}. Application source was not "
                            f"scanned, so the app may still read it directly.",
                impact="Probably none. Shown so you can check.",
                remediation="Turn on source scanning for this project to confirm, or ignore if the app reads it.",
                locations=[d.location for d in decls], affected_files=sorted({d.location.file for d in decls}),
                evidence=[Evidence("Declared", d.location) for d in decls],
                confidence=0.4, tags=["outside-scope"],
            ))
    # Dockerfile ARGs never expanded
    for r in ctx.dockerfiles:
        used = {ref.name for ref in r.references}
        for d in r.declarations:
            if d.kind != "dockerfile_arg" or d.name in used:
                continue
            out.append(Finding(
                rule="unused.dockerfile_arg", category="unused", severity=Severity.INFO,
                title=f"ARG {d.name} is never expanded in {r.file.path}",
                variable=d.name,
                explanation=f"`ARG {d.name}` is declared, but no instruction in the Dockerfile references "
                            f"${d.name}. RUN commands still receive it as an environment variable, so tools "
                            f"such as npm or pip may read it implicitly.",
                impact="Usually harmless. Possibly a leftover after a refactor.",
                remediation=f"Remove the ARG if no build step needs it.",
                locations=[d.location], affected_files=[r.file.path],
                evidence=[Evidence("ARG declaration", d.location)], confidence=0.5,
            ))
    return out


def rule_build_args(ctx: Context) -> list[Finding]:
    """cross_file.build_arg — compose build.args the target Dockerfile never declares."""
    out: list[Finding] = []
    for c in ctx.compose:
        for svc in c.facts.get("services", []):
            b = svc.get("build")
            if not b or not b.get("args") or not b.get("dockerfile_path"):
                continue
            df = ctx.by_path.get(b["dockerfile_path"])
            if df is None:
                continue
            declared = {d.name for d in df.declarations if d.kind == "dockerfile_arg"}
            for a in b["args"]:
                if a["name"] in declared or ctx.is_builtin(a["name"]):
                    continue
                loc = Location(c.file.path, a["line"], f"service {svc['name']} build.args")
                out.append(Finding(
                    rule="cross_file.build_arg_unconsumed", category="cross_file", severity=Severity.MEDIUM,
                    title=f"Build arg {a['name']} is passed but {df.file.path} never declares it",
                    variable=a["name"],
                    explanation=f"Service '{svc['name']}' passes {a['name']} as a build arg, but there is no "
                                f"`ARG {a['name']}` in {df.file.path}. Docker ignores it and warns "
                                f"\"build-arg was not consumed\".",
                    impact="The value never reaches the build. Whatever it was meant to configure keeps its "
                           "default.",
                    remediation=f"Add `ARG {a['name']}` to {df.file.path} where it is needed, or remove it from "
                                f"build.args.",
                    locations=[loc], affected_files=sorted({c.file.path, df.file.path}),
                    evidence=[Evidence("Passed in build.args", loc),
                              Evidence("No matching ARG", Location(df.file.path, 0))],
                ))
    return out


__all__ = ["rule_unused", "rule_build_args", "RefForm"]
