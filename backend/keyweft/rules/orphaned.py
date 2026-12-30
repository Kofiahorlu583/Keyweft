"""orphaned.* — variables consumed by Compose or CI that no template declares."""
from __future__ import annotations

from collections import defaultdict

from ..models import Evidence, Finding, RefForm, Severity
from ..redaction import is_sensitive_name
from .context import Context
from .missing import template_append

FORM_TEXT = {
    RefForm.REQUIRED: "required (`${VAR:?}`). Compose refuses to start when it is unset",
    RefForm.PLAIN: "plain (`${VAR}`). Compose substitutes an empty string and prints a warning",
    RefForm.PASSTHROUGH: "passthrough (`- VAR`). The container gets nothing when the host does not set it",
    RefForm.DEFAULT: "defaulted (`${VAR:-x}`). A fallback is used when it is unset",
    RefForm.ALTERNATE: "alternate (`${VAR:+x}`). Only substituted when it is set",
}


def orphaned_compose_names(ctx: Context) -> dict[str, list]:
    out: dict[str, list] = defaultdict(list)
    if not ctx.baseline:
        return out
    for name, refs in ctx.refs(ctx.compose).items():
        if name in ctx.documented or ctx.is_builtin(name):
            continue
        # A commented-out template line documents an optional setting, but not one Compose insists on.
        if name in ctx.commented and all(r.form != RefForm.REQUIRED for r in refs):
            continue
        refs = [r for r in refs if r.form != RefForm.ALTERNATE]
        if refs:
            out[name] = refs
    return out


def rule_orphaned_compose(ctx: Context) -> list[Finding]:
    out: list[Finding] = []
    local_names = {d.name for r in ctx.locals for d in r.declarations}
    for name, refs in sorted(orphaned_compose_names(ctx).items()):
        forms = {r.form for r in refs}
        secret = is_sensitive_name(name)
        if RefForm.REQUIRED in forms:
            sev, strongest = Severity.HIGH, RefForm.REQUIRED
        elif RefForm.PLAIN in forms:
            sev, strongest = (Severity.HIGH if secret else Severity.MEDIUM), RefForm.PLAIN
        elif RefForm.PASSTHROUGH in forms:
            sev, strongest = Severity.LOW, RefForm.PASSTHROUGH
        else:
            sev, strongest = Severity.INFO, RefForm.DEFAULT
        ev = [Evidence(f"Referenced ({r.form.value})", r.location, r.location.context) for r in refs]
        if name in local_names and ctx.baseline_is_template:
            ev.append(Evidence("Present in local .env only", None,
                               "It works on the machine that has it, not on a fresh checkout"))
        tmpl = ", ".join(ctx.baseline_paths())
        if strongest == RefForm.DEFAULT:
            title = f"{name} has a Compose default but is not documented"
            impact = "No breakage: Compose falls back to the default. Operators cannot discover the override."
        else:
            title = f"{name} is referenced in Compose but not declared in {tmpl}"
            impact = ("Compose will fail to start." if strongest == RefForm.REQUIRED else
                      "The variable is left out of the container unless the host sets it. That is often "
                      "intended for optional settings, but nobody can discover it."
                      if strongest == RefForm.PASSTHROUGH else
                      "The service starts with an empty value, a classic \"works on my machine\" failure.")
        out.append(Finding(
            rule="orphaned.compose", category="orphaned", severity=sev, title=title, variable=name,
            explanation=f"Compose interpolates {name} from the host environment and the reference is "
                        f"{FORM_TEXT[strongest]}. No environment template declares it.",
            impact=impact,
            remediation=f"Declare {name} in {tmpl} so every environment knows to provide it, or remove the "
                        f"reference if it is obsolete.",
            locations=[r.location for r in refs],
            affected_files=sorted({r.location.file for r in refs} | set(ctx.baseline_paths())),
            evidence=ev, fix=template_append(ctx, name),
            tags=["has-default"] if strongest == RefForm.DEFAULT else [],
        ))
    return out


def rule_orphaned_ci_env(ctx: Context) -> list[Finding]:
    """`${{ env.X }}` where X is never set in the workflow → evaluates to ''."""
    out: list[Finding] = []
    for r in ctx.ci:
        if r.facts.get("ci") != "github":
            continue
        declared = {d.name for d in r.declarations} | set(r.facts.get("exported", []))
        missing: dict[str, list] = defaultdict(list)
        for ref in r.references:
            if ref.form == RefForm.EXPRESSION and ref.namespace == "env" and ref.name not in declared \
                    and not ctx.is_builtin(ref.name):
                missing[ref.name].append(ref)
        for name, refs in sorted(missing.items()):
            out.append(Finding(
                rule="orphaned.ci_env", category="ci", severity=Severity.MEDIUM,
                title=f"Workflow reads env.{name}, but nothing in the workflow sets it",
                variable=name,
                explanation=f"`${{{{ env.{name} }}}}` resolves against env blocks at the workflow, job or step "
                            f"level. None of them in {r.file.path} declares {name}, and no "
                            f"script there writes it to GITHUB_ENV. An action the workflow uses could still set it.",
                impact="The expression evaluates to an empty string, silently.",
                remediation=f"Add {name} to an env block (for example `{name}: ${{{{ secrets.{name} }}}}`), "
                            f"or use `secrets.{name}` / `vars.{name}` directly.",
                locations=[x.location for x in refs], affected_files=[r.file.path],
                evidence=[Evidence("Expression reference", x.location, x.location.context) for x in refs],
            ))
    return out
