"""The analysis context: a normalised, queryable index over every ParseResult.

Rules read only from here. They never touch files or parsers directly.
"""
from __future__ import annotations

import posixpath
from collections import defaultdict
from dataclasses import dataclass, field

from ..models import Declaration, FileKind, ParseResult, Reference, RefForm
from ..parsers.ci import is_ci_builtin
from ..parsers.dockerfile import PREDEFINED_ARGS

HOST_FORMS = {RefForm.PLAIN, RefForm.REQUIRED, RefForm.PASSTHROUGH}


@dataclass
class Context:
    results: list[ParseResult]
    source_scanning: bool = False
    by_path: dict[str, ParseResult] = field(default_factory=dict)

    def __post_init__(self) -> None:
        self.by_path = {r.file.path: r for r in self.results}
        self.templates = [r for r in self.results if r.file.kind == FileKind.DOTENV and r.file.role == "template"]
        self.locals = [r for r in self.results if r.file.kind == FileKind.DOTENV and r.file.role == "local"]
        self.env_files = [r for r in self.results if r.file.kind == FileKind.DOTENV and r.file.role == "environment"]
        self.compose = [r for r in self.results if r.file.kind == FileKind.COMPOSE]
        self.dockerfiles = [r for r in self.results if r.file.kind == FileKind.DOCKERFILE]
        self.ci = [r for r in self.results if r.file.kind in (FileKind.GITHUB_ACTIONS, FileKind.GITLAB_CI)]
        self.code = [r for r in self.results if r.file.kind == FileKind.SOURCE]

        # The documented set: template declarations, or .env if no template exists.
        self.baseline = self.templates or self.locals
        self.baseline_is_template = bool(self.templates)
        self.documented: dict[str, list[Declaration]] = defaultdict(list)
        for r in self.baseline:
            for d in r.declarations:
                self.documented[d.name].append(d)
        self.dynamic_env_access = sum(r.facts.get("dynamic_env_access", 0) for r in self.code)

    # ------------------------------------------------------------------ queries
    def refs(self, files: list[ParseResult], forms: set[RefForm] | None = None) -> dict[str, list[Reference]]:
        out: dict[str, list[Reference]] = defaultdict(list)
        for r in files:
            for ref in r.references:
                if forms is None or ref.form in forms:
                    out[ref.name].append(ref)
        return out

    def decls(self, files: list[ParseResult], kinds: set[str] | None = None) -> dict[str, list[Declaration]]:
        out: dict[str, list[Declaration]] = defaultdict(list)
        for r in files:
            for d in r.declarations:
                if kinds is None or d.kind in kinds:
                    out[d.name].append(d)
        return out

    def code_refs(self) -> dict[str, list[Reference]]:
        return self.refs(self.code)

    def is_builtin(self, name: str) -> bool:
        return is_ci_builtin(name) or name in PREDEFINED_ARGS

    def all_dotenv_names(self) -> dict[str, list[Declaration]]:
        return self.decls([r for r in self.results if r.file.kind == FileKind.DOTENV])

    def env_file_coverage(self, name: str) -> list[tuple[str, str]]:
        """(service, env_file path) pairs whose env_file would deliver ``name``.

        An env_file present in the scan covers only the keys it declares. One
        that is absent (usually a git-ignored ``.env``) is assumed to mirror
        the template, the conventional setup.
        """
        out = []
        for c in self.compose:
            for use in c.env_files:
                target = self.by_path.get(use.path)
                if target is None:
                    base = posixpath.basename(use.path)
                    if base == ".env" or base.startswith(".env"):
                        out.append((use.service, use.path))
                elif any(d.name == name for d in target.declarations):
                    out.append((use.service, use.path))
        return out

    def baseline_paths(self) -> list[str]:
        return [r.file.path for r in self.baseline]

    def primary_baseline(self) -> ParseResult | None:
        if not self.baseline:
            return None
        return sorted(self.baseline, key=lambda r: (r.file.path.count("/"), r.file.path))[0]
