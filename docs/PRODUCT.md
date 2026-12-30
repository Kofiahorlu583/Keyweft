# Keyweft — Product Definition

> Every variable. Every config. One consistent system.

## 1. Positioning

For engineering teams that ship containerised services through CI. Keyweft
is a local-first static analyser that maps every environment variable
across dotenv templates, Docker Compose, Dockerfiles and CI workflows, and
explains where they disagree, before a deploy fails. Secret scanners look
for leaked values. Keyweft looks at the **relationships** between files and
never needs the values.

## 2. Personas

These are invented examples, not real users.

1. **Priya — Backend engineer.** Adds `JWT_SECRET` to the app and to
   `.env.example`, and forgets Compose. She needs a quick local check before
   she opens a PR.
2. **Marcus — Platform / DevOps engineer.** Owns twelve repos' CI. He needs a
   CLI with JSON output, strict mode and exit codes so drift fails the
   pipeline by policy, not by accident.
3. **Lena — Tech lead / reviewer.** Joins a legacy service. She needs the
   map: which files share which variables, and where the gaps are.

## 3. Primary journeys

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

## 4. Information architecture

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

## 5. MVP scope (built)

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

## 6. Not in the MVP

- GitHub / GitLab app integrations (the architecture is ready, nothing is
  connected; the UI says so).
- Multi-user authentication and RBAC (single-user, local only; see
  `SECURITY.md`).
- Kubernetes manifests, Helm, Terraform variables.
