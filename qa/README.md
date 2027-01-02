# Quality assurance

| File | What it is |
|---|---|
| [TEST_PLAN.md](TEST_PLAN.md) | Scope, risks, test levels, environments, entry and exit criteria |
| [test-cases.csv](test-cases.csv) | 101 test cases with steps, expected results and the tests that automate them |
| [requirements.csv](requirements.csv) | The 20 requirements the cases are written against |
| [TRACEABILITY.md](TRACEABILITY.md) | Which cases cover which requirement |
| [DEFECTS.md](DEFECTS.md) | Defects found, with steps, severity and regression tests |
| [CHECKLISTS.md](CHECKLISTS.md) | Smoke, regression, release and accessibility checklists, and exploratory charters |
| [TEST_REPORT.md](TEST_REPORT.md) | Results of the latest test cycle |
| [Keyweft-QA-workbook.xlsx](Keyweft-QA-workbook.xlsx) | The cases, results, defects and requirements in one Excel file |

## Keeping it current

1. Edit `test-cases.csv` or `DEFECTS.md`. Name the automating test as `path::test name`.
2. Run `python qa/check_traceability.py`. It rebuilds the matrix and reports cases that name a
   missing test, requirements without a case, and defects without a regression test. GitHub runs
   the same check on every push to `main`.
3. To rebuild the workbook with new results, run `python qa/build_workbook.py` on JUnit files
   from pytest (`--junitxml`) and Playwright (`--reporter=junit`). It needs `openpyxl`.
