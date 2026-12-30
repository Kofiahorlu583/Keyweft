"""renamed.suspected — an undocumented name that closely resembles a documented one."""
from __future__ import annotations

import re

from ..models import Evidence, Finding, Severity
from .context import Context
from .missing import missing_in_compose
from .orphaned import orphaned_compose_names
from .similarity import THRESHOLD, similarity

SECRET_REF = re.compile(r"secrets\.([A-Za-z_][A-Za-z0-9_]*)|vars\.([A-Za-z_][A-Za-z0-9_]*)")


def rule_renamed(ctx: Context) -> list[Finding]:
    out: list[Finding] = []
    if not ctx.baseline:
        return out
    seen: dict[tuple[str, str], Finding] = {}

    # 1) Compose: orphaned references vs documented names Compose does not deliver.
    orphans = orphaned_compose_names(ctx)
    missing = missing_in_compose(ctx)
    for new, refs in orphans.items():
        # A name can only have been renamed from one other name: keep the closest.
        scored = [(s.score, old, s) for old in missing if (s := similarity(old, new)) and s.score >= THRESHOLD]
        for _score, old, sim in sorted(scored, key=lambda t: (-t[0], t[1]))[:1]:
            decl = ctx.documented[old][0]
            seen[(old, new)] = _finding(old, new, sim.score, sim.explain(),
                                [Evidence(f"{old} declared in template", decl.location),
                                 Evidence(f"{new} referenced in Compose", refs[0].location, refs[0].location.context),
                                 Evidence(f"{old} is not referenced in Compose", None),
                                 Evidence("Name similarity", None, sim.explain())],
                                [decl.location, *[r.location for r in refs]])
            out.append(seen[(old, new)])

    # 2) CI: env names declared in workflows that are not documented. Workflows
    # hold many names of their own, so a similar name is not enough: the value
    # must read the old name, or the two must differ by a misspelling.
    for r in ctx.ci:
        names_by_scope: dict[str, set[str]] = {}
        for d in r.declarations:
            names_by_scope.setdefault(d.scope, set()).add(d.name)
        wf_names = names_by_scope.get("workflow", set()) | names_by_scope.get("global", set())
        for d in r.declarations:
            ci_names = names_by_scope.get(d.scope, set()) | wf_names
            new = d.name
            if new in ctx.documented or new in ctx.commented or ctx.is_builtin(new):
                continue
            # Value evidence: DB_CONNECTION_URL: ${{ secrets.DATABASE_URL }}
            evid_old = None
            for ref in r.references:
                if ref.location.line == d.location.line and ref.namespace in ("secrets", "vars") \
                        and ref.name in ctx.documented and ref.name != new:
                    evid_old = ref.name
            for old in ctx.documented:
                if old in ci_names:
                    continue
                if (old, new) in seen:
                    if evid_old == old:
                        f = seen[(old, new)]
                        f.evidence.append(Evidence(f"CI maps {new} from secrets/vars.{old}", d.location,
                                                   "The CI value reads the old name, which corroborates the rename"))
                        f.locations.append(d.location)
                        f.affected_files = sorted(set(f.affected_files) | {d.location.file})
                        f.confidence = min(0.97, round((f.confidence or 0) + 0.2, 3))
                    continue
                if new.endswith("_" + old) or new.startswith(old + "_"):
                    continue  # a deliberate prefix or suffix, e.g. DUMMY_DATABASE_URL
                sim = similarity(old, new)
                if evid_old != old and not (sim and sim.typo):
                    continue
                score = sim.score if sim else 0.0
                bonus = 0.25 if evid_old == old else 0.0
                if score + bonus < THRESHOLD or (sim is None and not bonus):
                    continue
                ev = [Evidence(f"{old} declared in template", ctx.documented[old][0].location),
                      Evidence(f"{new} set in CI env", d.location, d.location.context)]
                if bonus:
                    ev.append(Evidence(f"CI maps {new} from secrets/vars.{old}", d.location,
                                       "The value reads the old name, so this is strong evidence of a rename"))
                if sim:
                    ev.append(Evidence("Name similarity", None, sim.explain()))
                seen[(old, new)] = _finding(old, new, min(0.97, round(score + bonus, 3)),
                                            sim.explain() if sim else "value mapping", ev,
                                            [ctx.documented[old][0].location, d.location])
                out.append(seen[(old, new)])
    return out


def _finding(old: str, new: str, conf: float, why: str, ev, locs) -> Finding:
    return Finding(
        rule="renamed.suspected", category="renamed", severity=Severity.MEDIUM,
        title=f"Suspected rename: {old} → {new}",
        variable=new,
        explanation=f"{new} is used where {old} is documented, and {old} is not used there. The names are "
                    f"similar ({why}). This is a suspicion based on names and placement, not a confirmed "
                    f"rename.",
        impact=f"If this is a rename, one side was not updated. Code expecting {old} or {new} gets nothing.",
        remediation=f"Settle on one name. Either rename {new} back to {old}, or update the template (and every "
                    f"consumer) to {new}. If they are unrelated, ignore this finding.",
        locations=locs, affected_files=sorted({l.file for l in locs}),
        evidence=ev, confidence=conf, tags=[f"from:{old}"],
    )
