# Test plan

What is tested in Keyweft, how, and when testing is finished.

## Scope

**In scope:** the web app, the API, the `keyweft` command line tool, the scan engine and its
parsers, and the protections described in the [threat model](../docs/THREAT_MODEL.md).

**Out of scope:** file types Keyweft does not read (Kubernetes, Helm, Terraform), running several
users at once (Keyweft is a single-user local tool), and penetration testing by a third party.

## Product risks

Testing effort follows risk. Likelihood and impact are scored 1 to 3.

| Risk | Likelihood | Impact | Score | How it is tested |
|---|---|---|---|---|
| A broken project passes the CI gate | 2 | 3 | 6 | Wrong config types, exit-code decision table, exclusions |
| A secret value is shown, logged or exported | 2 | 3 | 6 | Fake secrets followed through every screen and API response; generated input |
| Real drift is missed, or false alarms bury it | 3 | 2 | 6 | One test per rule; patterns from 12 public projects kept as regressions |
| A fix damages a user's file | 1 | 3 | 3 | Approval, hash check, backup and undo tests |
| Another website uses the local API | 1 | 3 | 3 | Host, Origin and client-header tests on every state change |
| A hostile repository runs code, escapes its folder or hangs a scan | 1 | 3 | 3 | Traversal, symlink, YAML bomb, slow-pattern and process tests |
| People using a keyboard or low vision cannot use the app | 2 | 2 | 4 | axe on 13 screens in both themes; keyboard tests |
| Large projects are too slow | 2 | 1 | 2 | Time budgets near the file limit |

## Test levels

| Level | Tool | What it covers |
|---|---|---|
| Unit and component | pytest | Parsers, rules, redaction, path safety |
| Property-based | Hypothesis | Generated files, secrets and paths |
| API | pytest with FastAPI's test client | Contract, limits, permissions, status changes |
| Command line | pytest | Exit codes, config file, output |
| End to end | Playwright | User journeys against the real API |
| Accessibility | axe-core and Playwright | WCAG 2.2 A and AA rules, keyboard use |
| Performance | pytest | Time budgets |
| Static and dependency checks | Bandit, pip-audit, npm audit, Gitleaks, oxlint | Known weaknesses and leaked secrets |
| Exploratory | Charters in [CHECKLISTS.md](CHECKLISTS.md) | What scripted tests do not think of |

Cases are designed with equivalence classes, boundary values, decision tables, state transitions
and error guessing. The technique is recorded for each case in [test-cases.csv](test-cases.csv).

## Environments

| | Local | GitHub Actions |
|---|---|---|
| System | Windows 11 | Ubuntu |
| Python | 3.14 | 3.12 |
| Browsers | Edge | Chromium, Firefox and WebKit |

Tests use their own ports and an empty temporary data folder. They never touch real Keyweft data.
Fake secrets are built when a test runs, so none are stored in the repository.

## Entry and exit criteria

Testing starts when the app builds and the smoke checklist passes.

A release is ready when:

- every automated test passes, and nothing is skipped on Linux;
- backend line and branch coverage together are at least 85%;
- every requirement has at least one test case, checked by `qa/check_traceability.py`;
- no Critical or High defect is open, and every fixed defect has a regression test;
- the manual cases are run, or listed as not run in the test report.

## Defects

Report defects with the bug form on GitHub. Security problems go through [SECURITY.md](../SECURITY.md) instead.

| Severity | Meaning |
|---|---|
| Critical | Wrong "all clear", leaked secret, damaged file or code execution |
| High | A main task fails or misleads, with no reasonable way round it |
| Medium | A task is harder, or fails in a less common case |
| Low | Wording, appearance or a rare case with little effect |

P1 is fixed before release, P2 in the same release if possible, and P3 and P4 when convenient.

Life of a defect: New, Confirmed, Fixed with a regression test, Verified, Closed.

## Deliverables

Test cases, requirements, traceability matrix, defect log, checklists and a test report, all in this folder.
