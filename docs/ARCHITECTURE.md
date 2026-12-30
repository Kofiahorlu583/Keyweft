# Architecture

Keyweft is one Python package (`backend/keyweft`) with three front doors: a CLI, a local
HTTP API, and a React web app that talks only to that API. All three run the same engine.

```
                ┌────────────── your machine ───────────────────────────────┐
  browser ──►   │  React app (Vite dev :5173, or served by the API)         │
                │        │  /api/* + X-Keyweft-Client                        │
                │        ▼                                                   │
  keyweft CLI ─►│  FastAPI app ── LocalAPIGuard (host, origin, token, CSP)   │
                │        │                                                   │
                │   Service ── ThreadPool (2 scan workers, cancel flags)     │
                │        │                                                   │
                │   engine.run_scan ─► discovery ─► parsers ─► rules         │
                │        │                                     │             │
                │   redaction (all output)              findings + graph     │
                │        │                                     │             │
                │   Store (SQLite, WAL) ◄──────────────────────┘             │
                │   remediation (preview ► approve ► hash check ► backup)    │
                └───────────────────────────────────────────────────────────┘
                      project folder (read-only unless a fix is approved)
```

## Packages

| Module | Responsibility |
| --- | --- |
| `limits.py` | Every numeric limit (`ScanLimits`) and the skip/deny lists |
| `safefs.py` | Root validation, `resolve_within` (realpath containment), capped reads, private directories |
| `discovery.py` | `classify()` names a file's kind and role; `discover()` walks iteratively with limits, symlink checks, excludes and cancellation |
| `parsers/` | One parser per format, each returning a `ParseResult` of declarations, references, env-file uses, issues and format-specific facts |
| `rules/` | Pure functions over a `Context`; each returns `Finding`s |
| `engine.py` | Orchestrates a scan, builds the health score, graph and variable matrix |
| `redaction.py` | Sensitive-name and value detection, value classification, `scrub_text`, `scrub_obj`, `redact_line`, the log filter |
| `remediation.py` | Fix proposals, approval, apply and undo |
| `store.py` | SQLite schema, finding lifecycle, queries |
| `api/` | `security.py` (guard middleware), `service.py` (data dirs, scan jobs, demo), `app.py` (routes) |
| `cli.py` | `keyweft scan` and `keyweft serve` |

## Data flow of a scan

1. **Root.** `validate_project_root` resolves the path and refuses roots, home, system
   folders and anything outside `KEYWEFT_ALLOWED_ROOTS`. Uploaded and demo projects live under
   the data directory and are checked to stay there.
2. **Discovery.** An iterative walk skips `SKIP_DIRS` (`node_modules`, `.git`, `vendor`,
   virtualenvs and others) and user excludes. Each candidate is resolved with `realpath`;
   anything outside the root is skipped with a reason. Count, depth and size limits are
   enforced here.
3. **Read.** `read_text_capped` re-checks containment just before reading (TOCTOU), enforces
   the per-file cap and the scan's byte budget, rejects NUL bytes and decodes UTF-8 with
   replacement. Files with over-long lines are skipped.
4. **Parse.** Each file goes to its parser:
   - *dotenv*: hand-written, line-numbered; handles `export`, quotes, multi-line values, duplicates.
   - *Compose*: `environment` as list or map, passthrough entries, `env_file`, `build.args`,
     `build.dockerfile`, and every `${...}` in any scalar.
   - *Dockerfile*: logical lines (continuations), `ARG`/`ENV` per stage, `$VAR`/`${VAR}`
     references, ignoring predefined args and shell builtins.
   - *GitHub Actions / GitLab CI*: workflow, job and step `env`/`variables`, `${{ env.X }}`,
     `secrets.X`, `vars.X`, shell references in `run`/`script`, and whether a job runs Docker.
   - *Source* (opt-in): pattern-based env reads per language, plus a count of dynamic lookups.

   YAML goes through `yaml_safe.compose_documents`, which builds a node graph with a limited
   loader (aliases, depth, node count) and never constructs Python objects. A parser
   exception becomes a fatal `ParseIssue` for that file only.
5. **Values.** Parsers hand values straight to `classify_value`. Only the resulting state
   (`empty`, `placeholder`, `set`, `secret`, `interpolated`) and an HMAC fingerprint are kept.
6. **Rules.** `run_rules` builds a `Context` (baseline = templates, or `.env` when there is
   no template; env-file coverage per service; built-in names) and runs every rule. It then
   links renames to the missing/orphaned findings they explain, de-duplicates, applies
   exclusions, and fingerprints each finding.
7. **Graph.** `build_graph` makes one node per configuration file (plus an "application code"
   node when source was scanned). An edge joins two files that share variables and carries
   the open findings that involve both.
8. **Persist.** `Store.sync_findings` matches findings by fingerprint against the project's
   existing ones (see lifecycle below) and records the scan summary.

Progress is reported through a callback (phase, files done) that the API exposes for
polling; a cancel flag is checked between files and between rules.

## Rules

| Rule | Category | Default severity |
| --- | --- | --- |
| `missing.compose` | missing | High if secret-like or read by code, Medium if CI sets it, else Low |
| `orphaned.compose` | orphaned | `${X:?}` High; `${X}` High if secret-like else Medium; passthrough Low; with a default Info |
| `orphaned.ci_env` | ci | Medium |
| `renamed.suspected` | renamed | Medium, with confidence |
| `unused.confirmed` | unused | Low (confidence 0.9, or 0.6 when dynamic lookups exist) |
| `unused.potential` | unused | Info (no source scan) |
| `unused.dockerfile_arg` | unused | Info |
| `duplicate.declaration` | duplicate | Medium if values differ, else Low |
| `duplicate.case_variant` | duplicate | Low |
| `ci.compose_input_missing` | ci | High when Compose requires it (`${X:?}`), else Medium |
| `ci.undocumented` | ci | Low |
| `cross_file.environment_missing` | cross_file | High for secret-like names in production-like files, Medium for other production-like files, else Low |
| `cross_file.environment_undocumented` | cross_file | Low |
| `cross_file.build_arg_unconsumed` | cross_file | Medium |
| `project.no_template` | missing | Medium |

Severities can be checked against the rule code in `backend/keyweft/rules/`.

### What is deliberately not reported

These rules were tuned by scanning the configuration files of 12 public projects and checking
the results by hand.

- `ci.compose_input_missing` looks only at jobs that run `docker compose`, and only at the files
  that call reads (`-f`, or the default names in its working directory). Image builds do not
  count. Names from a committed `.env`, from the script itself or from `$GITHUB_ENV` count as
  provided. Jobs that write or choose an env file are skipped, since its contents are unknown.
- `missing.compose` is skipped when Compose only starts supporting images such as a database.
- `cross_file.environment_missing` compares a file with the template in its own folder, and only
  when the file already holds at least half of that template (a quarter for production and
  staging). Shorter files are treated as overrides.
- `duplicate.declaration` ignores YAML merge overrides and separate CI steps.
- A template line such as `# SMTP_HOST=` counts as documentation, unless Compose requires the
  variable with `${X:?}`.

The cost is that some real drift is missed: a production file with under a quarter of the
template's names is not compared, for example.

### Rename detection

Candidates are pairs where one name lost its declaration or references and another appeared.
Names are split into tokens, common abbreviations are expanded (`DB`↔`DATABASE`,
`CONN`↔`CONNECTION`, ...), and generic tokens (`URL`, `HOST`, `KEY`, ...) count for less.
The score combines token overlap with sequence similarity; pairs under 0.60 are dropped,
and names that differ by a letter or two in one word are treated as likely typos. Two names that
each carry their own distinctive word (`S3_ACCESS_KEY`, `LINEAR_ACCESS_KEY`) never match, and a
new name is paired only with its closest candidate. In CI, a similar name alone is not enough:
the value must read the old name, or the names must differ by a typo. A CI mapping such
as `DB_CONNECTION_URL: ${{ secrets.DATABASE_URL }}` adds 0.25 (0.2 when merged into an
existing finding, capped at 0.97). Confidence is always shown.

## Health score

```
penalty = 15·critical + 6·high + 2·medium + 0.5·low      (open findings only)
health  = 100 − min(100, penalty)
```

Info findings, ignored findings and suppressed findings do not count. Adding clean files does
not move the score; fixing or deliberately ignoring findings does. A separate *consistency*
figure is the share of all mapped variables that have no open finding.

## Finding lifecycle

- **Fingerprint** = SHA-256 of `rule | variable | sorted affected files | from-tags`. It is
  stable across scans and independent of line numbers.
- **New** findings are `open`.
- A finding no longer detected becomes `resolved` with resolution `no_longer_detected`.
- A finding the user resolved that is detected again reopens as `open` with the `regressed` flag.
- `ignored` findings stay ignored. Ignoring can also create an exclusion (this finding, this
  variable, or this rule) that suppresses future matches and is counted in the scan summary.

## Remediation

1. `propose` builds a one-line insertion for a fix the rule attached (`compose_add_env` or
   `dotenv_append`), verifies the target file is one of the finding's affected files, records
   the file's SHA-256 and returns a redacted diff. Proposals expire after 10 minutes.
2. `apply` requires `approve: true`, re-reads the file and compares the hash, writes a `0600`
   backup outside the project, then replaces the file atomically (temp file + `os.replace`).
3. A rescan runs immediately so the finding's status reflects the new state.
4. `undo` restores the backup only if the file still has the post-apply hash.

## Storage

SQLite in WAL mode at `<data dir>/keyweft.db`, with tables `projects`, `scans`, `findings`,
`exclusions`, `remediations`, `audit`, `settings` and `meta`. Every query is parameterised;
list endpoints accept sort keys from an allow-list and escape `LIKE` patterns. The API never
returns a project's absolute root path, only a display path.

The data directory also holds `uploads/<project>`, `workspaces/<project>` (the demo copy) and
`backups/<project>`, all created owner-only.

## API

All routes are under `/api` and return JSON. Main groups: `projects` (CRUD, demo, upload,
discover), `scans` (start, list, get, cancel), `overview`, `graph`, `findings` (list, get,
status), `files/view` (redacted file content), `remediation` (preview, apply, undo, list),
`exclusions`, `export` (json, csv, md), `audit`, `notifications`, `settings`, and
`DELETE /api/data?confirm=DELETE`. `LocalAPIGuard` runs before every route; see
[SECURITY.md](../SECURITY.md).

## Frontend

React 19 + TypeScript, React Router, Tailwind CSS v4 with CSS variables for both themes, and
lucide-react icons. No chart or graph library: the health chart and the configuration map
are hand-written SVG and HTML. `lib/api.ts` is the only place that calls the API and always
sends `X-Keyweft-Client: web`. `lib/state.tsx` holds the theme, project list, selected
project and active-scan polling. The browser stores only the theme and the selected project id.

The configuration map lays layers (environment, runtime, build, CI/CD, application) out
left-to-right or top-to-bottom, whichever fits the visible area at the larger scale, and
offers a variable × file matrix as an accessible alternative.
