# Test report, January 2027

**Version:** Keyweft 0.1.0, tested from commit `9e7215b`. Results below are for the code after the fixes.
**Date:** 2 January 2027

## Result

All automated tests pass, and no known defect is open. The release criteria that tests can check are met.
Two manual cases have not been run, so screen reader and real phone behaviour are unknown.

| | Result |
|---|---|
| Test cases | 101: 98 passed, 0 failed, 1 skipped on Windows, 2 not run |
| Backend tests | 257 passed, 3 skipped on Windows (symlinks) |
| Browser tests | 71 passed in Edge |
| Backend coverage (lines and branches) | 90%, up from 87% |
| Defects | 25 found, 25 fixed |
| Bandit, npm audit | Nothing at medium severity or above; no known vulnerable packages |
| GitHub Actions (Linux) | All four jobs passed. No backend test was skipped, and Firefox and WebKit passed the read-only screens |

Before this cycle there were 109 passing backend tests and 19 browser tests.

## Most important defects

| Defect | Why it mattered |
|---|---|
| DEF-002 | One wrongly written setting made the CI gate pass a broken project with a score of 100 |
| DEF-016 | Findings said "Configuration is consistent" while the results were still loading |
| DEF-006 | One click on Add could save an exclusion that hid every finding |
| DEF-015 | The box for confirming a deletion lost letters while typing |
| DEF-003 | A broken config file looked like a failed policy, not a mistake in the file |
| DEF-001 | Export failed for any project name with an accent or non-Latin letter |

The full list is in [DEFECTS.md](DEFECTS.md). The regression tests for these defects were first run
against the old code, where they failed, and then against the fixed code.

## Performance

A project of 280 configuration files and 2,800 variables, close to the 300-file limit, scanned in
4.6 seconds on the test laptop. The budget is 20 seconds, set loosely so that a slow build machine
does not cause false failures.

## Not tested

- Screen readers (TC-A11Y-05) and real phones (TC-CMP-03).
- Safari itself. WebKit, the engine it uses, runs the read-only screens on GitHub.
- macOS.
- Firefox and WebKit for journeys that change data.
- Undoing a fix with read-only files or unusual line endings (exploratory charter 6).
- Penetration testing by an independent person.

## What to do next

1. Run the two manual cases and record the results in the workbook.
2. Run exploratory charter 6, because it concerns changes to users' files.
3. Ask someone who has not used Keyweft to add their own project, and watch where they get stuck.
