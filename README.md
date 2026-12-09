# Keyweft

**Every variable. Every config. One consistent system.**

Keyweft is a configuration intelligence prototype. It reads the files that define a project’s environment (`.env` files, Docker Compose, Dockerfiles, CI workflows), maps how they relate, and flags drift between them before it turns into a failed deployment.

> **Status: early prototype.** The analysis engine and the UI work. The CLI, Git analysis, backend and automated tests do not exist yet. See [What works and what doesn’t](#what-works-and-what-doesnt).

## Run it

There is no install and no build step.

1. Download or clone this repo.
2. Open `index.html` in a recent browser (Chrome or Edge 123+, Firefox 120+, Safari 17.5+).
3. The app loads with a **demonstration workspace**: sample files with deliberate problems, scanned by the real engine.
4. To scan your own project, go to **Files** and choose **Open a project folder**.

## Privacy

- Files you open are read in your browser. Their contents are never uploaded or sent anywhere.
- The page requests the Inter and JetBrains Mono fonts from Google Fonts. If that fails, it falls back to system fonts. No configuration content is part of that request.
- Values that look like secrets are redacted in the UI (see [Secret redaction](#secret-redaction)).
- The app never executes scripts, Docker or CI pipelines. It only reads text.

## What it detects

| Finding | What it means | Severity |
|---|---|---|
| Missing variable | Declared in `.env.example` (or in every other environment) but absent from one environment file | Critical in production, high elsewhere, when Compose or Docker references it without a default. Otherwise high in production and medium elsewhere |
| Suspected rename | A variable missing from an environment, while a similarly named undocumented one appears there. Always labelled a suspicion, with a confidence percentage | Same as a missing variable |
| Undocumented variable | Declared in an environment file but not in `.env.example` | Medium |
| Orphaned reference | Compose or Docker references `${X}` or `${X:?msg}` but nothing declares `X` | Critical for `:?`, otherwise high |
| Default expression | `${X:-default}` where no env file declares `X`. Not counted as drift | Info |
| Duplicate declaration | The same variable declared twice in one file | High if the values differ, otherwise medium |
| Unused variable | Declared but with no detectable reference. Application code outside the scan scope may still use it | Low |
| Docker `ARG` without a default | The `ARG` has no default and Compose never supplies it | Medium |
| Missing `env_file` | Compose lists an `env_file` that is not in the workspace | High |
| CI: `env.X` not set | A workflow reads `${{ env.X }}` but never sets it | High |
| CI: undocumented secret | A workflow uses `secrets.X` or `vars.X` that is not in `.env.example`. Secrets live in the CI platform and cannot be verified here | Low |
| Value difference | Non-secret settings (names containing `LEVEL`, `MODE`, `DEBUG`, `PORT`, `REGION`, or `NODE_ENV`) that differ across environments. Often intentional | Info |

The three Compose forms are treated differently on purpose: `${X}` is a hard reference, `${X:-d}` has a default so a missing declaration is not an error, and `${X:?e}` fails startup if `X` is missing.

## Supported files

| Kind | Files |
|---|---|
| Environment | `.env`, `.env.example`, `.env.development`, `.env.staging`, `.env.production`, other `.env.*` |
| Docker | `docker-compose.yml`, `docker-compose.yaml`, `compose.yml`, `compose.yaml`, `Dockerfile` |
| CI | `.github/workflows/*.yml`, `.github/workflows/*.yaml`, `.gitlab-ci.yml` |
| Project config | `keyweft.yml` (suppressions only) |

Files over 256 KB are skipped and reported. `node_modules` and `.git` are ignored.

## The app

- **Overview:** health score with its full calculation, counts, and scan history showing new and resolved findings between scans.
- **Findings:** filter by severity, then inspect a finding’s explanation, evidence, source lines and proposed fix.
- **Configuration map:** declarations on the left, variables in the middle, consumers on the right. Colour and a symbol mark each variable’s worst open finding, and a dashed outline means it is never declared. Select a variable to isolate it, drag to pan, and scroll to zoom.
- **Environments:** variable-by-environment matrix with redacted values.
- **Files:** view and edit any file, then re-scan.

### Health score

Each open finding adds a weighted penalty: critical 10, high 5, medium 2, low 0.5, info 0.

```
health = 100 / (1 + penalty / 40)
```

Suppressed findings do not count. The Overview shows the exact breakdown.

### Fixes

Fixes are proposals. Each one shows a diff and does nothing until you click **Approve and apply**. Supported fixes are adding an empty placeholder (`NAME=`), renaming a declaration, and removing an earlier duplicate. Keyweft never invents a value. After a fix it keeps a backup you can undo, then re-scans.

**Important:** fixes edit the in-browser copy only. Nothing is written to your disk, and edits are lost when you reload the page.

### Suppressions

Add a `keyweft.yml` to the project root:

```yaml
ignore:
  - STRIPE_KEY  # consumed by app code outside the scan scope
```

Findings for that variable move to **suppressed** and show the reason. They stay reviewable under **Show suppressed** on the Findings screen.

### Secret redaction

A value is redacted when its variable name contains `SECRET`, `TOKEN`, `PASS`, `KEY`, `DSN` or `CRED`, when it is a URL with embedded credentials, or when it starts with a known token prefix (`sk_`, `ghp_`, `xox`). This is a heuristic and not proof either way, so treat it as a safety net rather than a guarantee.

## What works and what doesn’t

**Works**

- File discovery and parsing for the formats above
- Variable and reference extraction with default and required expression handling
- All detection rules in the table, with evidence and line numbers
- Explainable health score, scan history, suppressions, reviewable fixes with undo
- Relationship graph and environment matrix

**Known limits**

- Multiline `.env` values are not handled.
- Compose parsing is a line scanner, not a full YAML parser, so unusual formatting can be missed.
- Suppression supports variable names only. There are no path exclusions, expiry dates or severity overrides yet.
- Fixes never touch disk.
- There are no automated tests yet.
- The name “Keyweft” has not been checked for trademark or domain conflicts.

**Not built yet**

- CLI (`keyweft scan`), JSON and SARIF output, and CI exit codes
- Git-aware drift tracking and pull request comparison
- Backend and persistence, so history currently lives in memory
- Custom policies, a command palette, and report export

## Roadmap

1. Extract the engine into a standalone module with a test suite covering parsing accuracy and false positives.
2. Build the CLI on top of it, with JSON and SARIF output and configurable exit codes.
3. Serve the UI locally from the CLI so it can read and write project files directly.
4. Add Git history analysis and pull request baseline comparison.
5. Add GitHub Actions and GitLab CI integration examples.

## Project structure

```
index.html   the entire prototype: engine, UI, styles and sample workspace
README.md
```

The engine is the `analyze()` function and the `p*` parsers inside the `<script>` block. The sample workspace is the `SAMPLE` object at the top of that block.

## License

Not yet chosen. Until a license is added, all rights are reserved by the author.
