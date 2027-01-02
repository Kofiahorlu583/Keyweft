# Defect log

Found in the January 2027 test cycle by exploratory, API and accessibility testing of commit `9e7215b`.
All are fixed. Each has a regression test, and `qa/check_traceability.py` checks that the test exists.

| Severity | Count |
|---|---|
| Critical | 1 |
| High | 5 |
| Medium | 10 |
| Low | 9 |
| Total | 25 |

Severity is the harm to the user. Priority is how soon to fix it. Both are defined in [TEST_PLAN.md](TEST_PLAN.md#defects).

### DEF-001 Export fails for project names with accents or non-Latin letters

**Severity** High · **Priority** P1 · **Area** API · **Status** Fixed

- **Steps:** Create a project named `café` and export its findings.
- **Expected:** The file downloads.
- **Actual:** 500 Internal error. The name was put into an HTTP header that only takes ASCII.
- **Fix:** Send an ASCII fallback name plus the real name, percent-encoded.
- **Regression test:** `backend/tests/test_defects.py::test_def_001_export_works_for_any_project_name`

### DEF-002 `exclude_paths` written as text makes a failing pipeline pass

**Severity** Critical · **Priority** P1 · **Area** CLI · **Status** Fixed

- **Steps:** Put `exclude_paths: "examples/*"` and `fail_on: low` in `.keyweft.yml`, then scan a project with drift.
- **Expected:** An error about the setting, or the findings.
- **Actual:** Exit 0, health 100/100, no findings. The text was read letter by letter, and its `*` excluded every file.
- **Fix:** Check the type and stop with exit 2.
- **Regression test:** `backend/tests/test_defects.py::test_def_002_exclude_paths_of_the_wrong_type_never_passes_the_gate`

### DEF-003 A broken config file crashes the CLI

**Severity** High · **Priority** P1 · **Area** CLI · **Status** Fixed

- **Steps:** Use `ignore: 5`, a numeric rule, very deep nesting, or `--config <folder>`.
- **Expected:** Exit 2 and a short message.
- **Actual:** A Python traceback and exit 1, which a pipeline reads as "policy failed".
- **Fix:** Validate the values and report them as usage errors.
- **Regression test:** `backend/tests/test_defects.py::test_def_003_broken_config_is_a_usage_error_not_a_crash`, `backend/tests/test_defects.py::test_def_003_config_path_that_is_a_folder`

### DEF-004 `strict: "false"` turns strict mode on

**Severity** Medium · **Priority** P2 · **Area** CLI · **Status** Fixed

- **Steps:** Write the value in quotes and scan.
- **Expected:** Strict stays off, or an error.
- **Actual:** Any non-empty text counted as true.
- **Fix:** Accept only true or false.
- **Regression test:** `backend/tests/test_defects.py::test_def_004_flags_in_config_must_be_booleans`

### DEF-005 Conflicting paths in one upload cause a server error

**Severity** Medium · **Priority** P2 · **Area** API · **Status** Fixed

- **Steps:** Upload `Dockerfile` and `Dockerfile/compose.yml` together.
- **Expected:** The conflict is explained.
- **Actual:** 500, after the earlier upload had been deleted. Two files with the same path were both reported as accepted.
- **Fix:** Detect conflicts before touching the stored files.
- **Regression test:** `backend/tests/test_defects.py::test_def_005_conflicting_upload_paths_are_rejected_cleanly`

### DEF-006 An empty exclusion hides every finding

**Severity** High · **Priority** P1 · **Area** API, Settings · **Status** Fixed

- **Steps:** Settings > Exclusions > Add, without filling anything in.
- **Expected:** Refused.
- **Actual:** A `*`, `*`, `*` rule was saved, so the next scan reported nothing.
- **Fix:** Require at least one specific pattern.
- **Regression test:** `backend/tests/test_defects.py::test_def_006_an_exclusion_cannot_hide_everything`, `frontend/e2e/07-projects-settings.spec.ts::exclusions can be added and removed, but not one that hides everything`

### DEF-007 Project names can be blank

**Severity** Medium · **Priority** P2 · **Area** API · **Status** Fixed

- **Steps:** Create or rename a project using three spaces.
- **Expected:** Refused.
- **Actual:** Saved, leaving a project with no visible name.
- **Fix:** Trim names, then check the length.
- **Regression test:** `backend/tests/test_defects.py::test_def_007_blank_project_names_are_refused`, `backend/tests/test_defects.py::test_def_007_project_names_are_trimmed`

### DEF-008 The request size limit can be avoided

**Severity** Medium · **Priority** P2 · **Area** API · **Status** Fixed

- **Steps:** Send a 3 MB body in chunks, without a Content-Length.
- **Expected:** Refused.
- **Actual:** The whole body was read, because the limit only looked at that header.
- **Fix:** Refuse requests that do not state their length.
- **Regression test:** `backend/tests/test_defects.py::test_def_008_body_limit_applies_without_a_content_length`

### DEF-009 An unknown severity filter returns everything

**Severity** Low · **Priority** P3 · **Area** API · **Status** Fixed

- **Steps:** `GET /findings?severity=bogus`
- **Expected:** An error.
- **Actual:** 200 with every finding, as if the filter had worked.
- **Fix:** Return 422.
- **Regression test:** `backend/tests/test_defects.py::test_def_009_unknown_severity_filter_is_an_error`

### DEF-010 Relative project paths are accepted

**Severity** Low · **Priority** P3 · **Area** API · **Status** Fixed

- **Steps:** Add a local project with the path `.`
- **Expected:** Refused, because the form asks for an absolute path.
- **Actual:** Accepted, and resolved against the folder the server was started in.
- **Fix:** Require an absolute path.
- **Regression test:** `backend/tests/test_defects.py::test_def_010_relative_project_paths_are_refused`

### DEF-011 The message for a rejected upload gives the wrong reason

**Severity** Low · **Priority** P3 · **Area** API · **Status** Fixed

- **Steps:** Upload one supported file larger than 1 MiB.
- **Expected:** "Too large".
- **Actual:** "None of the 1 files are supported configuration files".
- **Fix:** List the real reasons.
- **Regression test:** `backend/tests/test_defects.py::test_def_011_rejected_upload_says_why`

### DEF-012 Strict mode fails without saying why

**Severity** Low · **Priority** P3 · **Area** CLI · **Status** Fixed

- **Steps:** Scan a broken Compose file with `strict: true` and `fail_on: none`.
- **Expected:** The output names the parse error as the reason.
- **Actual:** Exit 1, while the text said "policy: none configured".
- **Fix:** Show the failure and the number of files that could not be parsed.
- **Regression test:** `backend/tests/test_defects.py::test_def_012_strict_reports_parse_errors_as_the_reason`

### DEF-013 The CSV formula guard misses two characters

**Severity** Low · **Priority** P3 · **Area** Export · **Status** Fixed

- **Steps:** Export a value that starts with a tab or carriage return followed by `=`.
- **Expected:** The cell is made safe.
- **Actual:** It was left as it was. No path from a scanned file to such a value was found.
- **Fix:** Guard both characters.
- **Regression test:** `backend/tests/test_api_contract.py::test_csv_export_neutralises_spreadsheet_formulas`

### DEF-014 Search matches internal field names

**Severity** Medium · **Priority** P2 · **Area** Findings · **Status** Fixed

- **Steps:** Search for `confidence` or `null`.
- **Expected:** No results.
- **Actual:** Every finding. The search ran over the stored JSON, including its keys.
- **Fix:** Search the variable, title, rule, category and file names only.
- **Regression test:** `backend/tests/test_defects.py::test_def_014_search_ignores_internal_field_names`

### DEF-015 The confirmation box loses letters while you type

**Severity** High · **Priority** P1 · **Area** Projects, Settings · **Status** Fixed

- **Steps:** Open Erase all data and type DELETE on the keyboard.
- **Expected:** The box reads DELETE.
- **Actual:** The box held `D` or nothing. Focus left it after each letter, so confirming by typing was close to impossible.
- **Fix:** Set focus once, when the dialog opens.
- **Regression test:** `frontend/e2e/99-erase.spec.ts::erasing all data needs the exact word and then leaves nothing`, `frontend/e2e/07-projects-settings.spec.ts::a project can be renamed and then deleted by typing its name`

### DEF-016 Findings says "Configuration is consistent" while still loading

**Severity** High · **Priority** P1 · **Area** Findings · **Status** Fixed

- **Steps:** Open Findings with a slow API.
- **Expected:** A loading message.
- **Actual:** "No open findings. Configuration is consistent across every scanned file." until the data arrived.
- **Fix:** Show loading until there is an answer.
- **Regression test:** `frontend/e2e/08-scans-resilience.spec.ts::a slow API shows a loading state, not an empty list`

### DEF-017 A failed upload leaves an empty project behind

**Severity** Medium · **Priority** P2 · **Area** Projects · **Status** Fixed

- **Steps:** Make the upload fail while creating a project.
- **Expected:** An error, and no new project.
- **Actual:** An empty project stayed in the list, and each retry added another.
- **Fix:** Remove the project when its upload fails.
- **Regression test:** `frontend/e2e/07-projects-settings.spec.ts::a failed upload shows the reason and leaves no empty project`

### DEF-018 Small text has too little contrast

**Severity** Medium · **Priority** P2 · **Area** All screens · **Status** Fixed

- **Steps:** Run axe on each screen in both themes.
- **Expected:** At least 4.5:1 (WCAG 1.4.3).
- **Actual:** As low as 2.9:1 in the light theme and 3.3:1 in the dark one.
- **Fix:** Adjust the grey, accent and severity colours.
- **Regression test:** `frontend/e2e/09-accessibility.spec.ts::${name} has no WCAG A or AA violations (${theme})`

### DEF-019 Some rows and scrolling areas cannot be reached from the keyboard

**Severity** Medium · **Priority** P2 · **Area** Scan history, Map, Overview · **Status** Fixed

- **Steps:** Use only Tab and Enter.
- **Expected:** Everything a mouse can open can be opened.
- **Actual:** Scan history, matrix and scanned-file rows only took clicks, and code panels could not be scrolled.
- **Fix:** Add a button or link to each row, and make scrolling areas focusable.
- **Regression test:** `frontend/e2e/08-scans-resilience.spec.ts::a new scan joins the history and its details open from the keyboard`, `frontend/e2e/09-accessibility.spec.ts::${name} has no WCAG A or AA violations (${theme})`

### DEF-020 Focus escapes dialogs and is lost after closing menus

**Severity** Medium · **Priority** P2 · **Area** All screens · **Status** Fixed

- **Steps:** Tab through New project. Close the Export menu with Escape. Use the arrow keys on the status options.
- **Expected:** Focus stays in the dialog, returns to the button, and the arrows change the option.
- **Actual:** None of the three worked.
- **Fix:** Skip disabled controls in the focus loop, restore focus, and handle the arrow keys.
- **Regression test:** `frontend/e2e/09-accessibility.spec.ts::dialogs take focus, keep it inside, and give it back`, `frontend/e2e/09-accessibility.spec.ts::menus and option groups work from the keyboard`

### DEF-021 Every page has the same title

**Severity** Low · **Priority** P3 · **Area** All screens · **Status** Fixed

- **Steps:** Open several pages in tabs.
- **Expected:** Each tab is named.
- **Actual:** All nine titles were identical (WCAG 2.4.2).
- **Fix:** Set a title for each page.
- **Regression test:** `frontend/e2e/09-accessibility.spec.ts::each page has its own title`

### DEF-022 Unknown addresses show the landing page

**Severity** Low · **Priority** P3 · **Area** Navigation · **Status** Fixed

- **Steps:** Open `/app/nope`.
- **Expected:** A not-found message.
- **Actual:** The landing page, with no explanation.
- **Fix:** Add a not-found page.
- **Regression test:** `frontend/e2e/08-scans-resilience.spec.ts::unknown addresses get a not-found page`

### DEF-023 "1 findings"

**Severity** Low · **Priority** P4 · **Area** Findings, Overview, Map · **Status** Fixed

- **Steps:** Filter to one result.
- **Expected:** "1 finding"
- **Actual:** "1 findings"
- **Fix:** Use the singular for one.
- **Regression test:** `frontend/e2e/06-findings.spec.ts::a single result is counted in the singular`

### DEF-024 A bad filter value in the URL shows an error

**Severity** Low · **Priority** P3 · **Area** Findings · **Status** Fixed

- **Steps:** Open `/app/findings?status=bogus`.
- **Expected:** The default view.
- **Actual:** "Invalid request." with no option selected.
- **Fix:** Ignore values that do not exist.
- **Regression test:** `frontend/e2e/06-findings.spec.ts::unknown filter values in the URL fall back to the defaults`

### DEF-025 The project name covers the Scan button on very narrow screens

**Severity** Medium · **Priority** P2 · **Area** Header · **Status** Fixed

- **Steps:** Open the app at 320 px wide.
- **Expected:** Both can be read and pressed.
- **Actual:** The name ran over the button, hiding its label.
- **Fix:** Let the name shrink and shorten.
- **Regression test:** `frontend/e2e/09-accessibility.spec.ts::the project name does not cover the Scan button at 320 px`
