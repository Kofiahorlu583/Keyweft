"""Scan pipeline: discover → read (bounded) → parse → index → detect → graph.

Pure static analysis. Nothing in this package spawns processes, opens
network connections or evaluates content.
"""
from __future__ import annotations

import os
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from .discovery import discover
from .limits import DEFAULT_LIMITS, ScanLimits
from .models import FileKind, Finding, ParseIssue, ParseResult, RefForm, Severity, SourceFile
from .parsers import parse
from .redaction import scrub_text
from .rules import Context, Exclusion, run_rules
from .safefs import FileRejected, is_within, read_text_capped, sha256_bytes

ProgressFn = Callable[[str, str, float], None]


class ScanCancelled(Exception):
    pass


@dataclass
class ScanOptions:
    include_source: bool = False
    exclude_globs: list[str] = field(default_factory=list)
    exclusions: list[Exclusion] = field(default_factory=list)
    limits: ScanLimits = DEFAULT_LIMITS


@dataclass
class ScanOutput:
    files: list[dict]
    results: list[ParseResult]
    findings: list[Finding]
    suppressed: list[Finding]
    issues: list[ParseIssue]
    skipped: list[dict]
    graph: dict
    variables: list[dict]
    summary: dict


SEVERITY_WEIGHTS = {Severity.CRITICAL: 15, Severity.HIGH: 6, Severity.MEDIUM: 2, Severity.LOW: 0.5, Severity.INFO: 0}


def health_score(findings: list[Finding]) -> int:
    """Health = 100 − min(100, 15·critical + 6·high + 2·medium + 0.5·low).

    Informational findings carry no weight. Documented in docs/ARCHITECTURE.md
    and shown in the UI tooltip.
    """
    penalty = sum(SEVERITY_WEIGHTS[f.severity] for f in findings)
    return int(round(100 - min(100.0, penalty)))


def run_scan(root: Path, options: ScanOptions | None = None, progress: ProgressFn | None = None,
             cancelled: Callable[[], bool] = lambda: False) -> ScanOutput:
    options = options or ScanOptions()
    limits = options.limits
    prog = progress or (lambda stage, msg, pct: None)

    def check() -> None:
        if cancelled():
            raise ScanCancelled()

    prog("discovery", "Discovering configuration files", 0.05)
    disc = discover(root, limits, include_source=options.include_source,
                    exclude_globs=options.exclude_globs, cancelled=cancelled)
    check()
    prog("discovery", f"Found {sum(1 for c in disc.files if c.kind != FileKind.SOURCE)} configuration files", 0.15)

    results: list[ParseResult] = []
    issues: list[ParseIssue] = []
    files_meta: list[dict] = []
    total_bytes = 0
    n = max(1, len(disc.files))
    for i, cand in enumerate(disc.files):
        check()
        if not is_within(root, cand.abspath):  # re-check: the tree may have changed since discovery
            disc.skipped.append({"path": cand.rel, "reason": "Path left the project boundary"})
            continue
        cap = limits.max_source_bytes if cand.kind == FileKind.SOURCE else limits.max_file_bytes
        try:
            text, raw = read_text_capped(cand.abspath, cap)
        except FileRejected as e:
            disc.skipped.append({"path": cand.rel, "reason": str(e)})
            continue
        total_bytes += len(raw)
        if total_bytes > limits.max_total_bytes:
            disc.skipped.append({"path": cand.rel, "reason": "Scan byte budget exhausted"})
            break
        if any(len(line) > limits.max_line_length for line in text.splitlines()):
            if cand.kind != FileKind.SOURCE:
                issues.append(ParseIssue(cand.rel, 0, "File contains extremely long lines; skipped.", fatal=True))
            continue
        sf = SourceFile(cand.rel, cand.kind, len(raw), sha256_bytes(raw), cand.role, cand.env_name)
        if cand.kind != FileKind.SOURCE:
            prog("parsing", f"Parsing {cand.rel}", 0.15 + 0.55 * (i / n))
        try:
            res = parse(sf, text, limits)
        except RecursionError:
            res = ParseResult(file=sf, issues=[ParseIssue(cand.rel, 0, "File is nested too deeply to parse.", True)])
        except Exception as e:  # parser bug or hostile input: never abort the whole scan
            res = ParseResult(file=sf, issues=[ParseIssue(cand.rel, 0, scrub_text(f"Parser error: {type(e).__name__}"), True)])
        for iss in res.issues:
            iss.message = scrub_text(iss.message)
        results.append(res)
        issues.extend(res.issues)
        if cand.kind != FileKind.SOURCE:
            files_meta.append(_file_meta(res))

    check()
    prog("analysis", "Building relationship graph", 0.75)
    ctx = Context(results, source_scanning=options.include_source)
    prog("analysis", "Running drift detection rules", 0.85)
    findings, suppressed = run_rules(ctx, options.exclusions)
    check()
    graph = build_graph(ctx, findings)
    variables = variable_matrix(ctx, findings)
    code_files = sum(1 for r in results if r.file.kind == FileKind.SOURCE)
    counts = {s.value: sum(1 for f in findings if f.severity == s) for s in Severity}
    summary = {
        "files": len(files_meta), "source_files": code_files,
        "variables": len(variables),
        "findings": len(findings), "suppressed": len(suppressed),
        "by_severity": counts,
        "by_category": _count(findings, lambda f: f.category),
        "health": health_score(findings),
        "consistency": _consistency(variables),
        "parse_errors": sum(1 for x in issues if x.fatal),
        "warnings": sum(1 for x in issues if not x.fatal),
        "skipped": len(disc.skipped), "truncated": disc.truncated,
        "baseline": ctx.baseline_paths(), "baseline_is_template": ctx.baseline_is_template,
    }
    prog("done", "Scan complete", 1.0)
    return ScanOutput(files_meta, results, findings, suppressed, issues, disc.skipped, graph, variables, summary)


def _count(items, key) -> dict:
    out: dict = defaultdict(int)
    for x in items:
        out[key(x)] += 1
    return dict(out)


def _consistency(variables: list[dict]) -> int:
    if not variables:
        return 100
    ok = sum(1 for v in variables if v["findings"] == 0)
    return int(round(100 * ok / len(variables)))


def _file_meta(res: ParseResult) -> dict:
    sf = res.file
    names = {d.name for d in res.declarations} | {r.name for r in res.references}
    return {
        "path": sf.path, "kind": sf.kind.value, "role": sf.role, "env_name": sf.env_name,
        "size": sf.size, "sha256": sf.sha256,
        "declarations": len(res.declarations), "references": len(res.references),
        "variables": len(names),
        "issues": [{"line": i.line, "message": i.message, "fatal": i.fatal} for i in res.issues],
        "services": [s["name"] for s in res.facts.get("services", [])],
        "jobs": [j["id"] for j in res.facts.get("jobs", [])],
    }


def _mentions(res: ParseResult, ctx: Context) -> dict[str, set[str]]:
    """name -> {'declares','references'} for one file (builtins and shell noise removed)."""
    out: dict[str, set[str]] = defaultdict(set)
    for d in res.declarations:
        if not ctx.is_builtin(d.name):
            out[d.name].add("declares")
    for r in res.references:
        if ctx.is_builtin(r.name):
            continue
        if r.form == RefForm.SHELL and r.name not in ctx.documented:
            continue
        out[r.name].add("references")
    return out


LAYER = {FileKind.DOTENV: "env", FileKind.COMPOSE: "runtime", FileKind.DOCKERFILE: "build",
         FileKind.GITHUB_ACTIONS: "ci", FileKind.GITLAB_CI: "ci", FileKind.SOURCE: "code"}


def build_graph(ctx: Context, findings: list[Finding]) -> dict:
    nodes = []
    mentions: dict[str, dict[str, set[str]]] = {}
    code_names: set[str] = set()
    for r in ctx.results:
        if r.file.kind == FileKind.SOURCE:
            code_names |= {x.name for x in r.references}
            continue
        m = _mentions(r, ctx)
        mentions[r.file.path] = m
        fs = [f for f in findings if r.file.path in f.affected_files]
        nodes.append({
            "id": r.file.path, "kind": r.file.kind.value, "layer": LAYER[r.file.kind], "role": r.file.role,
            "label": r.file.path.rsplit("/", 1)[-1], "path": r.file.path,
            "variables": len(m), "findings": len(fs),
            "max_severity": min((f.severity for f in fs), key=lambda s: s.rank).value if fs else None,
            "services": [s["name"] for s in r.facts.get("services", [])],
            "jobs": [j["id"] for j in r.facts.get("jobs", [])],
        })
    if ctx.code:
        mentions["(application code)"] = {n: {"references"} for n in code_names}
        nodes.append({"id": "(application code)", "kind": "source", "layer": "code", "role": "",
                      "label": f"Application code ({len(ctx.code)} file{'' if len(ctx.code) == 1 else 's'})", "path": "", "variables": len(code_names),
                      "findings": 0, "max_severity": None, "services": [], "jobs": []})
    edges = []
    ids = [n["id"] for n in nodes]
    for i, a in enumerate(ids):
        for b in ids[i + 1:]:
            shared = sorted(set(mentions[a]) & set(mentions[b]))
            drift = []
            for f in findings:
                if a in f.affected_files and b in f.affected_files and f.category in (
                        "missing", "orphaned", "renamed", "ci", "cross_file"):
                    drift.append({"variable": f.variable, "finding": f.fingerprint, "severity": f.severity.value,
                                  "title": f.title})
            if shared or drift:
                edges.append({"id": f"{a}→{b}", "source": a, "target": b, "shared": shared, "drift": drift})
    return {"nodes": nodes, "edges": edges}


def variable_matrix(ctx: Context, findings: list[Finding]) -> list[dict]:
    rows: dict[str, dict] = {}
    for r in ctx.results:
        key = "(application code)" if r.file.kind == FileKind.SOURCE else r.file.path
        for name, roles in _mentions(r, ctx).items():
            if r.file.kind == FileKind.SOURCE and name not in ctx.documented:
                continue
            row = rows.setdefault(name, {"name": name, "files": {}, "secret_like": False, "documented": name in ctx.documented})
            row["files"].setdefault(key, set()).update(roles)
        for d in r.declarations:
            if d.name in rows and d.is_secret_like:
                rows[d.name]["secret_like"] = True
    fby: dict[str, list[Finding]] = defaultdict(list)
    for f in findings:
        fby[f.variable].append(f)
    out = []
    for name, row in sorted(rows.items()):
        fs = fby.get(name, [])
        row["files"] = {k: sorted(v) for k, v in row["files"].items()}
        row["findings"] = len(fs)
        row["max_severity"] = min((f.severity for f in fs), key=lambda s: s.rank).value if fs else None
        out.append(row)
    return out


__all__ = ["run_scan", "ScanOptions", "ScanOutput", "ScanCancelled", "health_score", "os"]
