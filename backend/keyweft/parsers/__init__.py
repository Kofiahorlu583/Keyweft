"""Parser registry. Add a format by writing a parser and registering it here,
plus a matcher in ``discovery.classify``. Rules work on the normalised
``ParseResult`` and need no changes."""
from __future__ import annotations

from typing import Callable

from ..limits import ScanLimits
from ..models import FileKind, ParseResult, SourceFile
from .ci import parse_github_actions, parse_gitlab_ci
from .compose import parse_compose
from .dockerfile import parse_dockerfile
from .dotenv import parse_dotenv
from .source import parse_source

ParserFn = Callable[[SourceFile, str, ScanLimits], ParseResult]

REGISTRY: dict[FileKind, ParserFn] = {
    FileKind.DOTENV: lambda sf, t, l: parse_dotenv(sf, t),
    FileKind.COMPOSE: parse_compose,
    FileKind.DOCKERFILE: lambda sf, t, l: parse_dockerfile(sf, t),
    FileKind.GITHUB_ACTIONS: parse_github_actions,
    FileKind.GITLAB_CI: parse_gitlab_ci,
    FileKind.SOURCE: lambda sf, t, l: parse_source(sf, t),
}


def parse(sf: SourceFile, text: str, limits: ScanLimits) -> ParseResult:
    return REGISTRY[sf.kind](sf, text, limits)
