"""Resource limits applied to every scan. Defaults are deliberately conservative."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ScanLimits:
    max_file_bytes: int = 1 * 1024 * 1024        # per config file
    max_total_bytes: int = 8 * 1024 * 1024       # all parsed content in one scan
    max_entries_visited: int = 20_000            # directory entries walked
    max_config_files: int = 300                  # files actually parsed
    max_depth: int = 12                          # directory depth below the root
    max_source_files: int = 2_000                # only when source scanning is enabled
    max_source_bytes: int = 256 * 1024           # per source file
    yaml_max_aliases: int = 64
    yaml_max_depth: int = 64
    yaml_max_nodes: int = 200_000
    max_line_length: int = 16_384


DEFAULT_LIMITS = ScanLimits()

# Directories never descended into: vendored code, VCS internals, build output.
SKIP_DIRS = frozenset({
    ".git", ".hg", ".svn", "node_modules", "vendor", ".venv", "venv", "env",
    "__pycache__", ".mypy_cache", ".pytest_cache", ".tox", "dist", "build",
    ".next", ".nuxt", "target", ".terraform", ".idea", ".vscode", "coverage",
    ".keyweft",
})

# Files never read even if they match a pattern (private keys, keystores).
DENY_FILE_SUFFIXES = (".pem", ".key", ".p12", ".pfx", ".jks", ".keystore", ".crt", ".der")
