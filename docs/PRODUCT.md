# Keyweft — Product Definition

> Every variable. Every config. One consistent system.

## 1. Research notes

These notes come from working knowledge of the reference products' public
interfaces and repositories. They were **not** re-browsed live while this
version was built, so check them against the current sites before using
them in positioning material.

| Product | What it does well | What Keyweft takes from it | What Keyweft avoids |
|---|---|---|---|
| Linear | Dense, quiet chrome; keyboard-first; small type with strict hierarchy; status shown by small glyphs, not big badges | Compact 13px UI type, 1px borders, a muted surface ladder, `⌘K`-style search | Purple brand gradients |
| Sentry | Investigation flow: issue list → issue detail with context, first/last seen, and the evidence behind the alert | Findings list → detail page with *evidence*, *why we flagged this*, first/last detected, status workflow | Overloaded detail pages with many tabs |
| Vercel | Monochrome; a single accent; clear deployment states; quiet empty states | Monochrome neutral ladder, a single accent, state-driven colour only | Huge hero type that takes over the screen |
| Railway | A project canvas where services are nodes | A configuration map made of file nodes in clear layers | Free-form canvases that become spaghetti |
| Snyk | Severity taxonomy, fix guidance next to each issue | Five-level severity, a suggested fix on every finding | Marketing-heavy dashboards and vanity charts |
| driftctl (archived) | Compares declared state with real state; output a CI can read | "Declared vs referenced" mental model; JSON output and exit codes | Cloud-only scope |
| dotenv-linter | Fast, single-purpose; checks one dotenv file at a time (duplicate keys, ordering, quoting) | Duplicate and case-variant checks, low noise | Checking one file at a time — Keyweft compares files **with each other** |

**Gap Keyweft fills.** Linters check one file at a time. Secret scanners
look for leaked values. Infrastructure drift tools compare IaC with the
cloud. Nothing popular checks whether `.env.example`, Compose, Dockerfiles
and CI workflows **agree with each other** about which variables exist.
That cross-file relationship is Keyweft's core idea: the *weft*.

## 2. Positioning

For engineering teams that ship containerised services through CI. Keyweft
is a local-first static analyser that maps every environment variable
across dotenv templates, Docker Compose, Dockerfiles and CI workflows, and
explains where they disagree, before a deploy fails. Secret scanners look
for leaked values. Keyweft looks at the **relationships** between files and
never needs the values.

## 3. Personas

1. **Priya — Backend engineer.** Adds `JWT_SECRET` to the app and to
   `.env.example`, and forgets Compose. She needs a quick local check before
   she opens a PR.
2. **Marcus — Platform / DevOps engineer.** Owns twelve repos' CI. He needs a
   CLI with JSON output, strict mode and exit codes so drift fails the
   pipeline by policy, not by accident.
3. **Lena — Tech lead / reviewer.** Joins a legacy service. She needs the
   map: which files share which variables, and where the gaps are.

## 4. Primary journeys

1. **First run (demo):** Landing → "Analyze a project" → Onboarding → "Use
   demo workspace" → scan runs → Overview → first finding.
2. **Real project:** Projects → New → local folder path *or* folder upload →
   discovery preview → scan → findings.
3. **Investigate:** Findings (filter by severity or category) → Finding
   detail → side-by-side evidence → suggested fix → preview the diff →
   approve → rescan → finding auto-closes.
4. **Triage noise:** Finding → Ignore (with reason and scope) → an exclusion
   rule is stored → later scans respect it.
5. **CI:** `python -m keyweft scan . --format json --strict --fail-on high`.

## 5. Information architecture

```
/                 Landing
/welcome          Onboarding (7 steps, skippable)
/app              Overview (project-scoped)
/app/projects     Project list · create · delete · scan scope
/app/map          Configuration map (graph ↔ matrix)
/app/findings     Findings list (search, filter, sort)
/app/findings/:id Finding investigation
/app/scans        Scan history · scan detail
/app/integrations CLI (available) · GitHub/GitLab (planned, not connected)
/app/settings     Theme · secret-detection rules · exclusions · data & deletion · audit log
```

## 6. MVP scope (built)

- Discovery: `.env*`, Compose (4 names), `Dockerfile*`, GitHub Actions,
  GitLab CI. Optional: application source references (opt-in per project).
- Rules: missing, orphaned, suspected rename, unused (three tiers),
  duplicate / case-variant, CI inconsistency, cross-environment drift,
  unused build args, unconsumed build args.
- Findings lifecycle: open / resolved / ignored, auto-resolve when the
  finding is no longer detected, reopen on regression.
- Approved remediation with a diff preview, hash check, backup and undo,
  for two safe change types.
- CLI with text/JSON output, `--strict`, `--fail-on`, and `.keyweft.yml`
  ignore rules.

## 7. Not in the MVP

- GitHub / GitLab app integrations (the architecture is ready, nothing is
  connected; the UI says so).
- Multi-user authentication and RBAC (single-user, local only; see
  `SECURITY.md`).
- Kubernetes manifests, Helm, Terraform variables.
