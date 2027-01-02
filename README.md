# Keyweft

[![Checks](https://github.com/Kofiahorlu583/Keyweft/actions/workflows/security.yml/badge.svg)](https://github.com/Kofiahorlu583/Keyweft/actions/workflows/security.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

**Every variable. Every config. One consistent system.**

Someone renames `DATABASE_URL` in one file and not in another, and the deploy breaks.
Keyweft reads your `.env` templates, Docker Compose files, Dockerfiles and CI pipelines
together, and shows where they disagree before a deploy finds out.

![The configuration map in Keyweft: files as nodes, with dashed lines where shared variables have drifted](docs/images/map.png)

> **Early version.** Keyweft has automated tests, but it has seen few real-world projects
> so far. Expect some false alarms, and please [report them](#feedback).

- **Runs on your machine.** The API listens on `127.0.0.1`; there is no telemetry and no external service.
- **Static analysis only.** Nothing from a scanned repository is executed.
- **Values are not stored.** Variable values are classified (empty, placeholder, set, secret-like) and discarded.
- **Changes need approval.** Fixes are shown as a diff, need explicit approval, are backed up and can be undone.

## Quick start

You need Python 3.11 or newer. Install the command-line tool and scan a project:

```bash
pip install "git+https://github.com/Kofiahorlu583/Keyweft.git#subdirectory=backend"
keyweft scan path/to/your/project
```

```text
HIGH     DATABASE_URL is missing from Docker Compose
         .env.example:9  [missing.compose]
HIGH     DB_CONNECTION_URL is referenced in Compose but not declared in .env.example
         docker-compose.yml:14  [orphaned.compose]
```

The scan only reads files. To use the web app shown here, see [Run it locally](#run-it-locally).

| Every finding shows its evidence | Fixes are previewed before anything is written |
| --- | --- |
| ![A finding page with the affected files side by side](docs/images/finding.png) | ![A one-line change shown as a diff, waiting for approval](docs/images/fix.png) |

The screenshots show the built-in demo project.

## Contents

| Path | What it is |
| --- | --- |
| `backend/` | Python package `keyweft`: parsers, rule engine, SQLite store, FastAPI app and CLI |
| `backend/keyweft/sample_repo/` | The "Acme Orders API" demo repository used by onboarding and tests |
| `frontend/` | React + TypeScript web app (Vite, Tailwind CSS v4) |
| `docs/PRODUCT.md` | Who it is for, main journeys, scope and non-goals |
| `docs/DESIGN.md` | Design tokens, the weft mark, typography and components |
| `docs/ARCHITECTURE.md` | Components, data flow, rules, scoring and storage |
| `docs/THREAT_MODEL.md` | Assets, trust boundaries, threats and mitigations |
| `SECURITY.md` | Security model summary and how to report a vulnerability |
| `index.html` | The earlier single-file browser prototype, kept for reference. It is separate from the app |

## Requirements

- Python 3.11 or newer (developed and tested on 3.14)
- Node.js 20.19+ or 22.12+, for the web app

## Run it locally

Clone the repository, then install the backend and its test dependencies (a virtual environment is recommended):

```bash
cd backend
python -m pip install -e ".[test]"
```

Start the API on `127.0.0.1:8765`:

```bash
keyweft serve --port 8765
```

In a second terminal, start the web app on `127.0.0.1:5173` (it proxies `/api` to the backend):

```bash
cd frontend
npm ci
npm run dev
```

Open <http://127.0.0.1:5173>, choose **Analyze a project**, and start with the demo workspace.

### Single-port mode

Build the frontend once and the API serves it as well:

```bash
cd frontend && npm run build
keyweft serve            # then open http://127.0.0.1:8765
```

The API looks for `frontend/dist` next to the backend source. When Keyweft is installed
from a wheel, point `KEYWEFT_FRONTEND_DIST` at a built `dist` folder.

## CLI

```bash
keyweft scan PATH [--format text|json] [--fail-on SEVERITY] [--strict]
                  [--include-source] [--config FILE] [--no-color]
```

| Exit code | Meaning |
| --- | --- |
| 0 | Scan completed; policy passed or no policy configured |
| 1 | Policy failed: findings at or above `--fail-on`, or parse errors with `--strict` |
| 2 | Usage or configuration error |

A `.keyweft.yml` at the repository root can set `fail_on`, `strict`, `include_source`,
`exclude_paths` and reviewed `ignore` entries, so CI and teammates share the same policy.

Keyweft is not published to PyPI. In CI, install it from your copy of this repository,
for example:

```yaml
- run: pip install "git+https://github.com/Kofiahorlu583/Keyweft.git#subdirectory=backend"
- run: keyweft scan . --fail-on high
```

## What it detects

| Category | Rules |
| --- | --- |
| Missing | `missing.compose`, `project.no_template` |
| Orphaned | `orphaned.compose` (severity depends on the interpolation form) |
| Suspected rename | `renamed.suspected`, with a confidence built from name similarity and CI value mappings |
| Unused | `unused.confirmed` (needs source scanning), `unused.potential`, `unused.dockerfile_arg` |
| Duplicates | `duplicate.declaration`, `duplicate.case_variant` |
| CI/CD | `ci.compose_input_missing`, `ci.undocumented`, `orphaned.ci_env` |
| Cross-file | `cross_file.environment_missing`, `cross_file.environment_undocumented`, `cross_file.build_arg_unconsumed` |

Supported inputs: dotenv files (`.env`, `.env.*`, `*.env`, templates such as
`.env.example`), Compose files (including overrides), Dockerfiles (`Dockerfile`,
`Dockerfile.*`, `*.dockerfile`), GitHub Actions workflows, GitLab CI, and, when you opt in,
application source in common languages (environment reads only).

The **health score** is `100 - min(100, 15*critical + 6*high + 2*medium + 0.5*low)` over open findings.

## Configuration

| Variable | Purpose |
| --- | --- |
| `KEYWEFT_DATA_DIR` | Where the database, managed copies and backups live. Default: `%LOCALAPPDATA%\Keyweft` on Windows, `~/Library/Application Support/Keyweft` on macOS, `$XDG_DATA_HOME/keyweft` (or `~/.local/share/keyweft`) elsewhere |
| `KEYWEFT_ALLOWED_ROOTS` | Path list (`os.pathsep`-separated). When set, local projects must live under one of these folders |
| `KEYWEFT_ALLOWED_HOSTS` | Extra host names the API accepts, comma-separated. Defaults to `localhost`, `127.0.0.1` and `::1` only |
| `KEYWEFT_API_TOKEN` | Requires `Authorization: Bearer <token>` on every API call. Meant for scripted use; the web app does not send it yet |
| `KEYWEFT_DEV` | Enables the OpenAPI docs at `/api/docs` |
| `KEYWEFT_FRONTEND_DIST` | Built frontend to serve in single-port mode |

## Tests

```bash
cd backend && python -m pytest
cd frontend && npm run build   # type-check and production build
```

The backend suite covers parsers, rules, redaction, the API's contract and security guard,
path safety, remediation, the CLI, generated (fuzz) input and time budgets. Three symlink tests are skipped on systems that do
not allow creating symlinks (typically Windows without Developer Mode).

The test plan, test cases, defect log and test report are in [`qa/`](qa/).

### End-to-end tests

```bash
cd frontend
npx playwright install chromium   # once; or set PW_CHANNEL=msedge / chrome to use an installed browser
npm run test:e2e
```

Playwright starts its own API (port 8775) and Vite dev server (port 5183), so a dev
instance on the usual ports can keep running. Each run uses a new, empty data
directory under the system temp folder; your real Keyweft data is never touched.
The suite covers:

- the landing page: required copy, section anchors, FAQ, theme toggle, and that it makes
  no requests to other hosts;
- onboarding with the demo workspace through to the first finding;
- remediation: the diff preview, approval required before writing, apply with automatic
  rescan, and undo restoring the original file; ignoring and reopening a finding;
- the overview, findings filters, the configuration map (graph and matrix) and every
  sidebar page;
- folder upload and local projects, including a folder outside `KEYWEFT_ALLOWED_ROOTS`
  being refused. An uploaded `.env.production` holds fake secrets, generated at run time,
  and the test checks that none of them appear in any page or any API response;
- the API refusing state changes without the client header or from a foreign origin;
- projects, settings, exclusions, exports and erasing all data;
- what the app shows when the API is slow, failing or stopped;
- accessibility: axe's WCAG 2.2 A and AA rules on 13 screens in both themes, and keyboard use;
- phone-sized layouts not scrolling sideways.

Tests run one at a time because they share a data directory. Failed runs keep a
trace in `frontend/test-results/`; open it with `npx playwright show-trace <file>`.

## Known limitations

- Kubernetes manifests, Helm charts, Terraform, Bazel and similar are not read.
- Rename detection is heuristic. It reports a confidence and should be reviewed.
- Source scanning uses patterns, not a language parser. Dynamic access such as
  `process.env[name]` is counted and lowers confidence in "unused" findings rather than
  being resolved.
- Compose `extends`, profiles and multiple `-f` merges are not evaluated; each file is read on its own.
- Automatic fixes cover two cases only: adding a Compose `environment` entry and adding an
  empty template entry. Everything else is guidance.
- The web app does not support `KEYWEFT_API_TOKEN` yet.
- Firefox and WebKit (the engine in Safari) are tested on the read-only screens only. Safari itself is not tested.
- On Windows, very deep project or data paths can exceed the 260-character path limit.
  Keep `KEYWEFT_DATA_DIR` short or enable long paths in Windows.
- No independent security audit has been performed and Keyweft holds no certifications.

## Feedback

Bug reports and false alarms are welcome in
[Issues](https://github.com/Kofiahorlu583/Keyweft/issues). Include the rule name (for
example `missing.compose`) and a small made-up example that shows the problem.

**Never paste a real `.env` file or secret into an issue.** For security problems, follow
[SECURITY.md](SECURITY.md) instead.

## License

[MIT](LICENSE)
