"""Build the QA workbook (Excel) from the files in this folder and real test results.

    pip install openpyxl
    python qa/build_workbook.py results/*.xml

The arguments are JUnit files from `pytest --junitxml=FILE` and Playwright's junit
reporter. An automated case is Pass only if every test it names passed in them.
Cases with no result stay "Not run".
"""
from __future__ import annotations

import csv
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

from openpyxl import Workbook
from openpyxl.formatting.rule import CellIsRule
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.worksheet.datavalidation import DataValidation

QA = Path(__file__).resolve().parent
HEAD, FILL = Font(name="Arial", size=10, bold=True, color="FFFFFF"), PatternFill("solid", fgColor="1F3B35")
BODY, BOLD = Font(name="Arial", size=10), Font(name="Arial", size=10, bold=True)
INPUT = PatternFill("solid", fgColor="FFFBE6")


def load(name: str) -> list[dict]:
    with open(QA / name, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def read_results(files: list[str]) -> list[tuple[str, str, str]]:
    """(file stem, test name, outcome) for every test in the JUnit files."""
    out = []
    for path in files:
        for case in ET.parse(path).getroot().iter("testcase"):  # noqa: S314  (our own reports)
            kinds = {c.tag for c in case}
            outcome = "Fail" if kinds & {"failure", "error"} else "Skipped" if "skipped" in kinds else "Pass"
            where = case.get("classname", "").replace("\\", "/")
            stem = where.rsplit("/", 1)[-1].removesuffix(".spec.ts") if where.endswith(".ts") else where.split(".")[-1]
            out.append((stem, case.get("name", ""), outcome))
    return out


def outcome_of(refs: list[str], results: list[tuple[str, str, str]]) -> str:
    seen = set()
    for ref in refs:
        path, name = ref.split("::", 1)
        stem = Path(path).name.removesuffix(".spec.ts").removesuffix(".py")
        # Playwright titles may hold ${placeholders}.
        # A describe() block puts its own title first, and pytest adds [parameters].
        prefix = "" if path.endswith(".py") else "(.* › )?"
        pattern = prefix + re.sub(r"\\\$\\\{\w+\\\}", ".+", re.escape(name)) + (r"(\[.*\])?" if path.endswith(".py") else "")
        mine = {o for s, n, o in results if s == stem and re.fullmatch(pattern, n, re.S)}
        seen |= mine or {"Not run"}
    for state in ("Fail", "Not run", "Skipped"):
        if state in seen:
            return state
    return "Pass"


def sheet(wb: Workbook, title: str, head: list[str], rows: list[list], widths: list[int]):
    ws = wb.create_sheet(title)
    ws.append(head)
    for r in rows:
        ws.append(r)
    for row in ws.iter_rows():
        for c in row:
            c.font, c.alignment = BODY, Alignment(vertical="top", wrap_text=True)
    for c, w in zip(ws[1], widths):
        c.font, c.fill = HEAD, FILL
        ws.column_dimensions[c.column_letter].width = w
    ws.freeze_panes, ws.auto_filter.ref = "C2", ws.dimensions
    ws.page_setup.orientation, ws.page_setup.fitToHeight = "landscape", 0
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.print_title_rows = "1:1"
    return ws


def defects() -> list[list[str]]:
    rows = []
    for part in (QA / "DEFECTS.md").read_text(encoding="utf-8").split("\n### ")[1:]:
        title = part.splitlines()[0]
        meta = dict(re.findall(r"\*\*(Severity|Priority|Area|Status)\*\* ([^·\n]+)", part))
        text = dict(re.findall(r"- \*\*([^*]+):\*\* (.+)", part))
        clean = {k: v.replace("`", "") for k, v in text.items()}
        rows.append([title[:7], title[8:].replace("`", ""), *(meta[k].strip() for k in ("Severity", "Priority", "Area", "Status")),
                     clean["Steps"], clean["Expected"], clean["Actual"], clean["Fix"], clean["Regression test"].replace(", ", "\n")])
    return rows


def main() -> None:
    results = read_results(sys.argv[1:])
    cases, reqs, bugs = load("test-cases.csv"), load("requirements.csv"), defects()
    wb = Workbook()
    top = wb.active
    top.title = "Summary"

    head = ["ID", "Title", "Requirement", "Type", "Technique", "Priority", "Preconditions", "Steps", "Expected result", "Execution"]
    rows = [[c[h] for h in head] + [outcome_of([r for r in c["Automated by"].splitlines() if r], results) if c["Automated by"] else "Not run", "", c["Automated by"]]
            for c in cases]
    ws = sheet(wb, "Test cases", head + ["Result", "Notes", "Automated by"], rows, [11, 34, 13, 15, 20, 9, 26, 44, 40, 12, 11, 26, 60])
    last = len(cases) + 1
    pick = DataValidation(type="list", formula1='"Pass,Fail,Blocked,Skipped,Not run"', allow_blank=True)
    ws.add_data_validation(pick)
    pick.add(f"K2:K{last}")
    for r in range(2, last + 1):
        ws[f"K{r}"].fill = ws[f"L{r}"].fill = INPUT
    for word, colour in (("Pass", "1B7A4B"), ("Fail", "B82F33"), ("Skipped", "7A5E08"), ("Not run", "5C5F66")):
        ws.conditional_formatting.add(f"K2:K{last}", CellIsRule(operator="equal", formula=[f'"{word}"'], font=Font(color=colour, bold=True)))

    d = sheet(wb, "Defects", ["ID", "Title", "Severity", "Priority", "Area", "Status", "Steps", "Expected", "Actual", "Fix", "Regression test"],
              bugs, [10, 36, 10, 9, 18, 9, 40, 34, 44, 40, 60])
    r = sheet(wb, "Requirements", ["ID", "Name", "Statement", "Risk", "Test cases", "Passed", "Failed", "Not passed yet"],
              [[q["ID"], q["Name"], q["Statement"], q["Risk"]] for q in reqs], [10, 26, 70, 10, 11, 9, 9, 15])
    for i in range(2, len(reqs) + 2):
        rng = f"'Test cases'!$C$2:$C${last},A{i}"
        r[f"E{i}"] = f"=COUNTIF({rng})"
        r[f"F{i}"] = f"=COUNTIFS({rng},'Test cases'!$K$2:$K${last},\"Pass\")"
        r[f"G{i}"] = f"=COUNTIFS({rng},'Test cases'!$K$2:$K${last},\"Fail\")"
        r[f"H{i}"] = f"=E{i}-F{i}"
        for col in "EFGH":
            r[f"{col}{i}"].font = BODY
            r[f"{col}{i}"].alignment = Alignment(vertical="top")

    def put(cell: str, value, font=BODY, fmt: str | None = None) -> None:
        top[cell] = value
        top[cell].font = font
        top[cell].alignment = Alignment(vertical="top", wrap_text=cell[0] == "A" and font is BODY and int(cell[1:]) in (2, 3))
        if fmt:
            top[cell].number_format = fmt

    def table(row: int, title: str, labels: list[str], formula) -> None:
        put(f"A{row}", title, HEAD)
        put(f"B{row}", "Count", HEAD)
        top[f"A{row}"].fill = top[f"B{row}"].fill = FILL
        for i, label in enumerate(labels, row + 1):
            put(f"A{i}", label)
            put(f"B{i}", formula(f"A{i}"))
        put(f"A{i + 1}", "Total", BOLD)
        put(f"B{i + 1}", f"=SUM(B{row + 1}:B{i})", BOLD)

    put("A1", "Keyweft test workbook", Font(name="Arial", size=14, bold=True))
    put("A2", "Built by qa/build_workbook.py from test-cases.csv, requirements.csv, DEFECTS.md and the test results given to it.")
    put("A3", "To record a manual run, edit the yellow Result and Notes columns on the Test cases sheet. These totals update themselves.")
    for n in (2, 3):
        top.merge_cells(f"A{n}:D{n}")
        top.row_dimensions[n].height = 30
    table(5, "Test cases by result", ["Pass", "Fail", "Blocked", "Skipped", "Not run"], lambda a: f"=COUNTIF('Test cases'!$K$2:$K${last},{a})")
    put("A12", "Pass rate of cases run", BOLD)
    put("B12", "=IF(B6+B7=0,0,B6/(B6+B7))", BOLD, "0.0%")
    table(14, "Test cases by execution", ["Automated", "Manual"], lambda a: f"=COUNTIF('Test cases'!$J$2:$J${last},{a})")
    table(19, "Defects by severity", ["Critical", "High", "Medium", "Low"], lambda a: f"=COUNTIF(Defects!$C$2:$C${len(bugs) + 1},{a})")
    put("A25", "Defects not fixed", BOLD)
    put("B25", f"=B24-COUNTIF(Defects!$F$2:$F${len(bugs) + 1},\"Fixed\")", BOLD)
    top.page_setup.fitToHeight, top.sheet_properties.pageSetUpPr.fitToPage = 0, True
    top.column_dimensions["A"].width, top.column_dimensions["B"].width = 30, 12
    top.column_dimensions["C"].width = top.column_dimensions["D"].width = 24
    wb.save(QA / "Keyweft-QA-workbook.xlsx")
    count = {s: sum(row[10] == s for row in rows) for s in ("Pass", "Fail", "Skipped", "Not run")}
    print(f"{len(cases)} cases, {len(results)} test results: {count}")
    for row in rows:
        if row[10] != "Pass":
            print(" ", row[0], row[10], row[1])


if __name__ == "__main__":
    main()
