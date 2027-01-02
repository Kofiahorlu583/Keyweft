"""Keyweft CLI.

    python -m keyweft scan PATH [--format text|json] [--fail-on SEVERITY] [--strict]
                                [--config FILE] [--include-source] [--no-color]
    python -m keyweft serve [--port 8765]

Exit codes
    0  scan completed and the configured policy passed (or no policy was set)
    1  policy failed: findings at or above --fail-on, or parse errors in --strict mode
    2  usage or configuration error (bad path, invalid .keyweft.yml)

With no ``--fail-on``, no ``--strict`` and no ``fail_on`` in the config, the
CLI never fails a build. Failing CI is an explicit policy decision.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

import yaml

from . import __version__
from .engine import ScanOptions, run_scan
from .models import SEVERITY_ORDER, Severity
from .redaction import install_log_redaction, scrub_obj, scrub_text
from .rules import Exclusion
from .safefs import BoundaryError, validate_project_root

SEV_COLORS = {"critical": "\033[31;1m", "high": "\033[31m", "medium": "\033[33m", "low": "\033[34m", "info": "\033[90m"}
RESET = "\033[0m"


def _check_types(data: dict) -> None:
    """Reject wrong types. Guessing here could switch checks off without anyone noticing."""
    for key in ("strict", "include_source"):
        if not isinstance(data.get(key, False), bool):
            raise ValueError(f"{key} must be true or false, without quotes.")
    paths = data.get("exclude_paths")
    if paths is not None and not (isinstance(paths, list) and all(isinstance(p, str) for p in paths)):
        raise ValueError("exclude_paths must be a list of glob patterns.")
    ignore = data.get("ignore")
    if ignore is not None and not isinstance(ignore, list):
        raise ValueError("ignore must be a list.")
    for item in ignore or []:
        if not isinstance(item, dict) or not set(item) <= {"rule", "variable", "file", "reason"}:
            raise ValueError("Each ignore entry may contain rule, variable, file and reason.")
        if not all(isinstance(v, str) for v in item.values()):
            raise ValueError("Values in an ignore entry must be text.")


def load_config(root: Path, explicit: str | None) -> dict:
    path = Path(explicit) if explicit else root / ".keyweft.yml"
    if not path.exists():
        if explicit:
            raise ValueError(f"Config file not found: {explicit}")
        return {}
    if not path.is_file():
        raise ValueError("Config path is not a file.")
    if path.stat().st_size > 64 * 1024:
        raise ValueError("Config file too large.")
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except RecursionError:
        raise ValueError("Config is nested too deeply.") from None
    if not isinstance(data, dict):
        raise ValueError("Config must be a mapping.")
    allowed = {"fail_on", "strict", "include_source", "exclude_paths", "ignore"}
    unknown = set(data) - allowed
    if unknown:
        raise ValueError(f"Unknown config keys: {', '.join(sorted(unknown))}")
    if "fail_on" in data and data["fail_on"] not in [s.value for s in Severity] + ["none"]:
        raise ValueError("fail_on must be one of critical, high, medium, low, info, none.")
    _check_types(data)
    return data


def main(argv: list[str] | None = None) -> int:
    install_log_redaction()
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]
        except (AttributeError, ValueError):
            pass
    ap = argparse.ArgumentParser(prog="keyweft", description="Configuration drift detection.")
    ap.add_argument("--version", action="version", version=f"keyweft {__version__}")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sc = sub.add_parser("scan", help="Scan a project directory")
    sc.add_argument("path")
    sc.add_argument("--format", choices=["text", "json"], default="text")
    sc.add_argument("--fail-on", choices=[s.value for s in Severity] + ["none"])
    sc.add_argument("--strict", action="store_true", help="Fail on any finding (>= low) and on parse errors")
    sc.add_argument("--config")
    sc.add_argument("--include-source", action="store_true", help="Also scan application source for env reads")
    sc.add_argument("--no-color", action="store_true")
    sv = sub.add_parser("serve", help="Run the local web app")
    sv.add_argument("--port", type=int, default=8765)
    args = ap.parse_args(argv)

    if args.cmd == "serve":
        import uvicorn
        from .api.app import create_app
        uvicorn.run(create_app(), host="127.0.0.1", port=args.port, log_level="info")
        return 0

    try:
        root = validate_project_root(args.path)
        cfg = load_config(root, args.config)
    except (BoundaryError, ValueError, OSError, yaml.YAMLError) as e:
        print(f"keyweft: {scrub_text(str(e))}", file=sys.stderr)
        return 2

    strict = args.strict or bool(cfg.get("strict"))
    fail_on = args.fail_on or cfg.get("fail_on") or ("low" if strict else "none")
    opts = ScanOptions(include_source=args.include_source or bool(cfg.get("include_source")),
                       exclude_globs=list(cfg.get("exclude_paths") or []),
                       exclusions=[Exclusion(i.get("rule", "*"), i.get("variable", "*"), i.get("file", "*"),
                                             i.get("reason", "")) for i in cfg.get("ignore") or []])
    out = run_scan(root, opts)
    threshold = None if fail_on == "none" else Severity(fail_on)
    failing = [f for f in out.findings if threshold and f.severity.rank <= threshold.rank]
    parse_errors = [i for i in out.issues if i.fatal]
    failed = bool(failing) or (strict and bool(parse_errors))

    if args.format == "json":
        doc = {
            "version": __version__, "root": root.name, "summary": out.summary,
            "policy": {"fail_on": fail_on, "strict": strict, "passed": not failed, "failing": len(failing)},
            "files": [{k: f[k] for k in ("path", "kind", "role", "variables", "issues")} for f in out.files],
            "findings": [f.to_dict() for f in out.findings],
            "suppressed": [f.fingerprint for f in out.suppressed],
            "skipped": out.skipped,
        }
        print(json.dumps(scrub_obj(doc), indent=2, ensure_ascii=False))
    else:
        color = sys.stdout.isatty() and not args.no_color and os.environ.get("NO_COLOR") is None
        _print_text(out, root, color, fail_on, strict, failed, failing, parse_errors)
    return 1 if failed else 0


def _print_text(out, root, color, fail_on, strict, failed, failing, parse_errors) -> None:
    c = (lambda code, s: f"{code}{s}{RESET}") if color else (lambda code, s: s)
    s = out.summary
    print(f"keyweft {__version__} · {root.name} · {s['files']} files · {s['variables']} variables")
    print(f"health {s['health']}/100 · consistency {s['consistency']}% · {s['findings']} findings"
          + (f" ({s['suppressed']} suppressed)" if s["suppressed"] else ""))
    print()
    for f in out.findings:
        sev = f.severity.value
        print(f"  {c(SEV_COLORS[sev], sev.upper().ljust(8))} {f.title}")
        loc = f.locations[0] if f.locations else None
        if loc and loc.line:
            print(f"           {loc.file}:{loc.line}  [{f.rule}]")
        else:
            print(f"           {', '.join(f.affected_files)}  [{f.rule}]")
    for i in parse_errors:
        print(f"  {c(SEV_COLORS['high'], 'PARSE   ')} {i.file}:{i.line} {i.message}")
    print()
    if fail_on == "none" and not strict:
        print("policy: none configured (use --fail-on or --strict to gate CI)")
    else:
        verdict = c(SEV_COLORS["high"], "FAILED") if failed else c("\033[32m", "passed")
        print(f"policy: fail on >= {fail_on}: {verdict} ({len(failing)} findings at or above threshold"
              + (f", {len(parse_errors)} files could not be parsed" if strict and parse_errors else "") + ")")


if __name__ == "__main__":
    sys.exit(main())


__all__ = ["main", "SEVERITY_ORDER"]
