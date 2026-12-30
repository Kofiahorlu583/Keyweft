"""Controlled name-similarity for rename suspicion.

Deliberately conservative. Two names count as a possible rename only when:

1. they share at least one *distinctive* token (``DATABASE``, ``STRIPE``),
   not just a generic one (``URL``, ``KEY``, ``HOST``), **or** they are
   near-identical strings (likely a typo);
2. the combined score reaches the threshold; and
3. the names do not each carry a distinctive word the other lacks
   (``S3_ACCESS_KEY`` and ``LINEAR_ACCESS_KEY`` are different things), unless
   that word is a misspelling.

The score is: 0.55 × token Jaccard (after abbreviation normalisation)
+ 0.35 × character sequence ratio + 0.10 if they share a type suffix.
Evidence (such as a CI env value that reads ``secrets.<OLD_NAME>``) can add
a bonus. The rules record the bonus as visible evidence.
"""
from __future__ import annotations

import difflib
import re
from dataclasses import dataclass

ABBREVIATIONS = {
    "DB": "DATABASE", "DBASE": "DATABASE", "CONN": "CONNECTION", "CONNSTR": "CONNECTION",
    "PWD": "PASSWORD", "PASS": "PASSWORD", "PASSWD": "PASSWORD", "PW": "PASSWORD",
    "ENV": "ENVIRONMENT", "CFG": "CONFIG", "CONF": "CONFIG", "ADDR": "ADDRESS", "AUTH": "AUTHENTICATION",
    "MSG": "MESSAGE", "SVC": "SERVICE", "SRV": "SERVER", "APP": "APPLICATION", "USR": "USER", "USERNAME": "USER",
    "URI": "URL", "ENDPOINT": "URL", "DIR": "DIRECTORY", "TTL": "EXPIRY", "EXP": "EXPIRY",
    "PG": "POSTGRES", "POSTGRESQL": "POSTGRES", "MQ": "QUEUE", "AWS": "AWS", "ACCT": "ACCOUNT",
    "TOK": "TOKEN", "SEC": "SECRET", "PRIV": "PRIVATE", "PUB": "PUBLIC", "DEV": "DEVELOPMENT",
    "PROD": "PRODUCTION", "MAX": "MAXIMUM", "MIN": "MINIMUM", "NUM": "NUMBER",
}
GENERIC = {"URL", "KEY", "HOST", "PORT", "NAME", "ID", "SECRET", "TOKEN", "PATH", "USER", "PASSWORD",
           "CONNECTION", "ENABLED", "LEVEL", "MODE", "TIMEOUT", "VERSION", "ENVIRONMENT", "CONFIG",
           "API", "SERVICE", "SERVER", "APPLICATION", "ADDRESS", "DIRECTORY", "PUBLIC", "PRIVATE",
           "MAXIMUM", "MINIMUM", "NUMBER", "EXPIRY", "DEFAULT", "BASE", "FILE", "TYPE", "LOG"}
TYPE_SUFFIXES = {"URL", "KEY", "HOST", "PORT", "TOKEN", "SECRET", "PASSWORD", "USER", "NAME", "ID", "PATH"}

THRESHOLD = 0.60


def tokens(name: str) -> list[str]:
    raw = [t for t in re.split(r"[_\-.]+", name.upper()) if t]
    return [ABBREVIATIONS.get(t, t) for t in raw]


@dataclass
class Similarity:
    score: float
    jaccard: float
    sequence: float
    shared: list[str]
    distinctive: list[str]
    same_suffix: bool
    typo: bool = False      # one word differs, by a letter or two

    def explain(self) -> str:
        parts = [f"shared tokens: {', '.join(self.shared) or 'none'}",
                 f"token overlap {self.jaccard:.0%}", f"character similarity {self.sequence:.0%}"]
        if self.same_suffix:
            parts.append("same type suffix")
        return "; ".join(parts)


def similarity(a: str, b: str) -> Similarity | None:
    if a == b:
        return None
    ta, tb = tokens(a), tokens(b)
    sa, sb = set(ta), set(tb)
    if not sa or not sb:
        return None
    shared = sorted(sa & sb)
    distinctive = [t for t in shared if t not in GENERIC]
    jac = len(sa & sb) / len(sa | sb)
    seq = difflib.SequenceMatcher(None, "_".join(ta), "_".join(tb)).ratio()
    same_suffix = ta[-1] == tb[-1] and ta[-1] in TYPE_SUFFIXES
    changed = [(x, y) for x, y in zip(ta, tb) if x != y]
    typo = (len(ta) == len(tb) and len(changed) == 1 and abs(len(a) - len(b)) <= 2
            and min(len(changed[0][0]), len(changed[0][1])) >= 4
            and difflib.SequenceMatcher(None, *changed[0]).ratio() >= 0.8)
    if not distinctive and not typo:
        return None
    if not typo and (sa - sb - GENERIC) and (sb - sa - GENERIC):
        return None
    score = 0.55 * jac + 0.35 * seq + (0.10 if same_suffix else 0.0)
    if typo:
        score = max(score, 0.5 + 0.45 * seq)
    return Similarity(round(min(score, 0.95), 3), jac, seq, shared, distinctive, same_suffix, typo)
