"""duplicate.* — the same name declared more than once in one scope."""
from __future__ import annotations

from collections import defaultdict

from ..models import Evidence, Finding, Severity
from .context import Context


def rule_duplicates(ctx: Context) -> list[Finding]:
    out: list[Finding] = []
    for r in ctx.results:
        groups: dict[tuple[str, str, str, str], list] = defaultdict(list)
        for d in r.declarations:
            # Overriding a merged-in key is what YAML merges are for, and every
            # CI step has its own env block, so neither is a duplicate.
            if d.kind in ("dotenv", "compose_env", "ci_env", "build_arg") and d.block != "merged":
                group = groups[(d.name, d.kind, d.scope, d.block)]
                if all(x.location.line != d.location.line for x in group):
                    group.append(d)
        for (name, kind, scope, _block), ds in sorted(groups.items()):
            if len(ds) < 2:
                continue
            fps = {d.value_fp for d in ds}
            differ = len(fps) > 1
            where = {"dotenv": "this file", "compose_env": f"service '{scope}'", "ci_env": f"the '{scope}' env block",
                     "build_arg": f"build args of '{scope}'"}[kind]
            out.append(Finding(
                rule="duplicate.declaration", category="duplicate",
                severity=Severity.MEDIUM if differ else Severity.LOW,
                title=f"{name} is declared {len(ds)}× in {r.file.path}",
                variable=name,
                explanation=f"{name} appears {len(ds)} times in {where}"
                            + (" with **different** values. Values were compared by keyed hash only; "
                               "nothing was stored." if differ else " with the same value."),
                impact=("Which value wins depends on the loader (most take the last one, some the first). "
                        "Editing the wrong line has no effect." if differ else
                        "Redundant. Someone may later edit only one copy."),
                remediation=f"Keep one declaration of {name} and delete the others.",
                locations=[d.location for d in ds], affected_files=[r.file.path],
                evidence=[Evidence(f"Declaration #{i + 1}", d.location) for i, d in enumerate(ds)],
                tags=["values-differ"] if differ else [],
            ))
    # Case variants across the project (Api_Key vs API_KEY)
    by_upper: dict[str, set[str]] = defaultdict(set)
    locs: dict[str, list] = defaultdict(list)
    for r in ctx.results:
        if r.file.kind.value == "source":
            continue
        for d in r.declarations:
            by_upper[d.name.upper()].add(d.name)
            locs[d.name].append(d.location)
        for ref in r.references:
            if ref.form.value not in ("shell", "code"):
                by_upper[ref.name.upper()].add(ref.name)
                locs[ref.name].append(ref.location)
    for upper, variants in sorted(by_upper.items()):
        if len(variants) < 2:
            continue
        names = sorted(variants)
        all_locs = [l for n in names for l in locs[n]][:12]
        out.append(Finding(
            rule="duplicate.case_variant", category="duplicate", severity=Severity.LOW,
            title=f"Case variants: {' / '.join(names)}",
            variable=names[0],
            explanation="These names differ only in letter case. Environment variables are case-sensitive on "
                        "Linux, so they are different variables there and can collide on Windows.",
            impact="A value set under one spelling is invisible under the other.",
            remediation=f"Use a single spelling, conventionally {upper}.",
            locations=all_locs, affected_files=sorted({l.file for l in all_locs}),
            evidence=[Evidence(f"Spelling '{n}'", locs[n][0]) for n in names],
        ))
    return out
