# Keyweft Threat Model

Status: living document. Method: STRIDE per trust boundary, checked against
the OWASP ASVS and OWASP Top 10 categories where they apply. Keyweft has
**not** been independently penetration-tested or certified.

## 1. Assets

| Asset | Sensitivity |
|---|---|
| Values in scanned files (`.env`, CI env blocks) | **Critical**: credentials, DSNs, tokens |
| Scanned file contents in general | High: infrastructure topology |
| Uploaded project copies (`data/uploads/`) | High |
| Scan metadata (variable names, paths, line numbers) | Medium |
| Findings, exclusions, audit log | Medium |
| Remediation backups (`data/backups/`) | High: these are copies of user files |
| User's filesystem integrity | Critical |

## 2. Trust boundaries and data flow

```
 ┌──────────── Browser (untrusted origin space) ───────────┐
 │  Keyweft UI (same-origin)       other websites  ✗        │
 └───────────────┬─────────────────────────────────────────┘
                 │ HTTP on 127.0.0.1 only
     TB1 ════════╪═══ Host check · Origin check · X-Keyweft-Client header
                 │    · optional bearer token · Pydantic schemas · size limits
 ┌───────────────▼──────────── Keyweft API (FastAPI) ───────┐
 │  projects · scans · findings · remediation · settings    │
 │        │                     │                           │
 │        ▼                     ▼                           │
 │  Redaction service ◄── every outward string passes here  │
 │        ▲                                                 │
 │  Scan engine: discovery → parsers → graph → rules        │
 └────────┬────────────────────────────┬────────────────────┘
     TB2 ═╪══ path canonicalisation,    ╪═ TB3: SQLite (parameterised),
          │   symlink boundary, limits  │  no raw values stored
          ▼                             ▼
 ┌──────── Project directory (untrusted content) ┐   data/ (0700 where the OS supports it)
 └───────────────────────────────────────────────┘
```

Nothing crosses the machine boundary. Keyweft makes **no** outbound network
requests: no telemetry, no AI services, no font CDNs.

## 3. Threats and mitigations

| # | Threat (STRIDE) | Mitigation | Verified by |
|---|---|---|---|
| T1 | Path traversal from a project path or file id (T, I) | `safefs.resolve_within` canonicalises and checks containment. File access through the API uses stored relative paths only. Uploads reject `..`, absolute paths and drive letters | `test_security.py::test_path_traversal_*` |
| T2 | A symlink escapes the project (I) | Discovery never follows symlinks out of the root; resolved targets are checked for containment | `test_symlink_outside_root_is_skipped` |
| T3 | Scanning system directories (I) | Deny list (drive roots, `/etc`, `C:\Windows`, the home directory root, …) plus optional `KEYWEFT_ALLOWED_ROOTS` | `test_system_directory_rejected` |
| T4 | YAML billion-laughs or deep nesting (D) | A custom SafeLoader caps aliases at 64, node depth at 64 and total nodes at 200k; file size is capped at 1 MiB | `test_yaml_alias_bomb_rejected`, `test_deeply_nested_yaml` |
| T5 | Huge repos, too many files (D) | Limits: 2,000 files visited, 300 config files, depth 12, 1 MiB per file, 8 MiB total; one scan per project at a time | `test_discovery_limits` |
| T6 | Code execution from content (E) | Parsers are pure text and YAML safe-load. No `subprocess`, `eval` or Docker calls anywhere in the engine | `test_engine_never_spawns_processes` |
| T7 | Secrets leaking into UI, API, logs or exports (I) | Values are **never persisted**. Variables are stored with a `value_state` only. The file-view endpoint redacts on read. A logging filter scrubs secret patterns. Exports pass through the same redactor | `test_redaction.py`, `test_api_never_returns_secret` |
| T8 | A malicious website calls the local API (CSRF / DNS rebinding) (S, T) | Bound to 127.0.0.1. `Host` allow-list. State-changing requests need a same-origin `Origin` and the custom `X-Keyweft-Client` header, so cross-origin calls fail CORS preflight | `test_foreign_origin_rejected`, `test_bad_host_rejected` |
| T9 | Another local process calls the API (S) | Optional `KEYWEFT_API_TOKEN` bearer token. **Limitation:** a process running as the same OS user can read Keyweft's data directory anyway | Documented |
| T10 | Unauthorised file modification (T) | Remediation needs a preview id, `approve: true`, and a matching sha256 of the file taken at preview time. The target must be in the project and in the finding's affected files. A backup is written first; undo checks the post-apply hash | `test_remediation_*` |
| T11 | SQL injection (T) | Only parameterised `sqlite3` queries; sort columns come from an allow-list | `test_sort_param_injection` |
| T12 | Error messages leak paths or secrets (I) | A global exception handler returns `{error, code}`. Parse errors are passed through `scrub_text` | `test_errors_are_generic` |
| T13 | XSS through file content or variable names (T) | React escaping only; no `dangerouslySetInnerHTML`; a strict CSP on the served app | Code review, CSP header test |
| T14 | Cross-project leakage (I) | Every query is scoped by `project_id`. A finding or file id from one project returns 404 under another | `test_cross_project_isolation` |
| T15 | Supply-chain compromise (E) | Few dependencies: fastapi, pydantic, pyyaml, uvicorn; react, react-router, lucide. No graph library. Lockfile committed. A CI workflow runs pip-audit, npm audit, bandit and gitleaks | `.github/workflows/security.yml` |
| T16 | Temp files or backups exposing secrets (I) | Uploads and backups live under `data/` with owner-only permissions. Project deletion removes them. No OS temp dir is used | `test_delete_project_removes_data` |
| T17 | Encoding attacks or invalid UTF-8 (D) | Decoded with `errors="replace"`. NUL bytes mark a file as binary and it is skipped | `test_invalid_encoding_does_not_crash` |

## 4. Residual risks

- Single-user local mode has no login. Anyone who can reach
  `127.0.0.1:8765` *as a same-origin browser page* or as a local process
  (without a token set) can use the API.
- Thread-based scans cannot be force-killed mid-parse. Size limits bound the
  worst case instead of timeouts.
- Secret detection is heuristic. Values are never stored, so a missed secret
  only matters on the file-view endpoint, which redacts every value in real
  `.env` files whatever it looks like.
