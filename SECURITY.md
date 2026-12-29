# Security

Keyweft reads the files in a repository that are most likely to contain secrets. This
document summarises how it is built to do that safely, what it deliberately does not do,
and where its protection ends. The full analysis is in
[docs/THREAT_MODEL.md](docs/THREAT_MODEL.md).

Keyweft has **not** had an independent security audit or penetration test and holds no
certifications (SOC 2, ISO 27001 or similar). Nothing in this repository should be read as
claiming otherwise.

## Reporting a vulnerability

Please report suspected vulnerabilities privately to the repository maintainers (for example
through GitHub's private vulnerability reporting) rather than in a public issue. Include the
version (`keyweft --version`), steps to reproduce and the impact you expect. Do not include
real secrets in a report; a synthetic reproduction is enough.

## Security model

### Local-first

- The API binds to `127.0.0.1` only.
- Requests must carry a local `Host` header (`localhost`, `127.0.0.1`, `::1`, plus any names in
  `KEYWEFT_ALLOWED_HOSTS`). This blocks DNS-rebinding attacks.
- State-changing requests need the `X-Keyweft-Client` header and, when the browser sends an
  `Origin`, a local origin. A web page on another site cannot forge them without a CORS
  preflight, and the API grants none.
- Optionally, `KEYWEFT_API_TOKEN` requires a bearer token for every API call (scripted use only for now).
- The app makes no outbound network requests: no telemetry, no update checks, no AI
  services. The fonts are bundled.
- Responses carry a strict Content-Security-Policy, `X-Content-Type-Options`,
  `Referrer-Policy: no-referrer`, frame denial, and `Cache-Control: no-store` on the API.

### Static analysis only

Keyweft never executes anything from a scanned repository: no scripts, no Docker, no CI
pipelines, no package installs, no Git hooks. Scanning means reading text and parsing it.

### Safe file access

- Project roots are validated. Filesystem roots, the home directory itself and system
  directories are refused, and `KEYWEFT_ALLOWED_ROOTS` can restrict roots further.
- Every path is resolved with `realpath` and must stay inside the project. Symlinks that
  point outside the project are skipped and reported.
- Discovery skips dependency and VCS folders, and refuses key and certificate files by suffix.
- Limits apply to every scan: 1 MiB per file, 8 MiB in total, 300 configuration files, 2,000
  source files, directory depth 12, 20,000 entries, and a maximum line length. Files with
  NUL bytes are treated as binary and skipped.
- Uploads accept only supported configuration file names, sanitise every path component and
  are stored in a private folder (`0700`) under the data directory.

### Safe parsing

- YAML is composed into a node graph and never constructed into Python objects, so tags
  cannot create objects. Alias count, nesting depth and node count are capped, which stops
  "billion laughs" expansion.
- The dotenv and Dockerfile parsers are hand-written, line-based and bounded.
- A parser failure is isolated to that file and reported as a parse issue.

### Secrets and redaction

- Variable values are never stored. Each value is classified as empty, placeholder, set,
  secret-like or interpolated, and only that state is kept. Duplicate checks use an HMAC
  fingerprint keyed per process, so fingerprints cannot be reversed or compared across runs.
- One redaction service handles all output: finding text, evidence, file views, logs, API
  errors and exports (JSON, CSV, Markdown). Secret-looking names (TOKEN, SECRET, PASSWORD,
  API_KEY and more, plus tokens you add in Settings) and known credential formats (AWS,
  GitHub, GitLab, Slack, Stripe, Google, JWTs, private keys, URLs with credentials,
  high-entropy strings) are masked.
- File views of real `.env` files mask every value, whatever it looks like.
- CSV exports neutralise spreadsheet formula injection.

### File changes

- Fixes are limited to inserting one line: a Compose `environment` entry that interpolates
  the variable, or an empty template entry. Keyweft never writes a real secret value.
- Every fix is shown as a redacted diff first and needs explicit approval (`approve: true`).
- The file's SHA-256 at preview time must still match at apply time; otherwise the change is refused.
- A backup (`0600`) is written outside the project before an atomic replace, and the change
  can be undone as long as the file has not changed since.
- Only files named in the finding, inside the project, can be changed. Every change is
  recorded in an audit log without values.

### Storage

- SQLite with parameterised queries only; sort and filter fields come from allow-lists.
- The data directory is created with owner-only permissions where the OS supports it.
- Settings can delete all local data (`DELETE /api/data?confirm=DELETE`), and deleting a
  project removes its managed copies and backups.

## Known limits

- **Same-user processes.** Another program running as you can read Keyweft's data directory
  and call the local API. Set `KEYWEFT_API_TOKEN` for scripted use if that matters to you.
- **Redaction is pattern-based.** An unusual secret format with a harmless-looking name may
  not be recognised. Add your own sensitive name tokens in Settings.
- **Real `.env` files are read.** That is required to know which variables are set. Values
  stay in memory only while a file is parsed.
- **Symlink tests** are skipped on systems where symlinks cannot be created, such as Windows
  without Developer Mode, so that path is less well tested there.
- **Dependencies.** The backend depends on FastAPI, Pydantic, Uvicorn, PyYAML and
  python-multipart; the frontend on React, React Router and lucide-react. The
  `security.yml` workflow runs pip-audit, npm audit, Bandit and Gitleaks, but nothing here
  has been independently reviewed.
