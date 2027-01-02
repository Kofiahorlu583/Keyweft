# Checklists and exploratory charters

## Smoke (about 5 minutes)

Run after every build. Stop testing if any item fails.

- [ ] The app starts and `/api/health` answers
- [ ] The demo workspace opens and scans
- [ ] Overview shows a health score
- [ ] A finding opens and shows its files and lines
- [ ] A fix can be previewed, applied and undone
- [ ] `keyweft scan` on the demo project returns 1 with `--fail-on high` and 0 with `--fail-on critical`

## Regression

- [ ] `python -m pytest` in `backend`
- [ ] `npm run build` and `npm run test:e2e` in `frontend`
- [ ] `python qa/check_traceability.py --check`
- [ ] The GitHub "Checks" run is green, including Firefox and WebKit

## Release

- [ ] The exit criteria in [TEST_PLAN.md](TEST_PLAN.md#entry-and-exit-criteria) are met
- [ ] The manual cases in [test-cases.csv](test-cases.csv) are run, or reported as not run
- [ ] Known limitations in the README are still true
- [ ] No personal paths, names or secrets in screenshots or test data

## Manual accessibility

Automated rules find only part of the possible problems.

- [ ] Complete onboarding and one fix using the keyboard only
- [ ] The same with a screen reader: names, roles and status messages are announced
- [ ] 200% zoom and 320 px width: nothing is cut off
- [ ] Severity is never shown by colour alone
- [ ] With reduced motion on, nothing keeps moving

## Exploratory charters

Each session lasts 45 to 60 minutes. Write down what was tried, what was found and what is left.

| # | Explore | With | To discover |
|---|---|---|---|
| 1 | The `.keyweft.yml` file | Wrong types, odd YAML, conflicting options | Ways the CI gate can pass or fail by mistake |
| 2 | Folder upload | Strange names, repeated paths, files at the size limit | Lost files and unclear errors |
| 3 | Every dialog and menu | The keyboard only | Places where focus is lost |
| 4 | The app | A slow, failing or stopped API | Misleading states and dead ends |
| 5 | Your own repositories | A copy of each, never the original | False alarms and missed drift |
| 6 | Apply and undo | Edits made between the steps, read-only files, unusual line endings | Ways a fix could damage a file |

Charters 1 to 4 were explored with short scripts in the January 2027 cycle, not in timed sessions, and led to most of the entries in
[DEFECTS.md](DEFECTS.md). Charter 5 was run earlier on 12 public projects. Charter 6 has not been run.
