"""Centralised secret detection and redaction.

All outward-facing text (API responses, file views, logs, error messages,
exports) is produced from data that either never contained values or has
passed through :func:`scrub_text` / :func:`redact_line`. Components do not
implement their own redaction.

Detection combines two independent signals:

* **Name heuristics** — ``JWT_SECRET``, ``STRIPE_API_KEY``, ``DB_PASSWORD``.
  A sensitive *name* marks a variable as secret-like, which is a hint, not a
  verdict.
* **Value patterns** — known token formats, private-key headers, credentials
  embedded in URLs, and high-entropy strings.
"""
from __future__ import annotations

import hashlib
import hmac
import logging
import math
import os
import re
from dataclasses import dataclass, field

from .models import ValueState

# --------------------------------------------------------------------------- rules

SENSITIVE_NAME_TOKENS = {
    "SECRET", "TOKEN", "PASSWORD", "PASSWD", "PWD", "PASS", "PASSPHRASE", "CREDENTIAL",
    "CREDENTIALS", "PRIVATE", "APIKEY", "AUTH", "SIGNING", "SALT", "DSN", "COOKIE",
    "SESSION", "WEBHOOK", "CERT", "ENCRYPTION",
}
# "KEY" is sensitive only in compound forms such as API_KEY, ACCESS_KEY or SECRET_KEY.
SENSITIVE_KEY_PREFIXES = {"API", "ACCESS", "SECRET", "PRIVATE", "SIGNING", "ENCRYPTION",
                          "MASTER", "LICENSE", "CLIENT", "APP", "SERVICE", "STRIPE", "SENDGRID"}
# Names that *look* sensitive but are configuration, not credentials.
NON_SECRET_NAMES = re.compile(
    r"(_|^)(PUBLIC_KEY|PUBLISHABLE_KEY|KEY_ID|TOKEN_TTL|TOKEN_EXPIRY|SESSION_TTL|PASSWORD_MIN_LENGTH|"
    r"AUTH_URL|AUTH_DOMAIN|SECRET_NAME|TOKEN_URL|KEY_PREFIX)(_|$)")

VALUE_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("aws_access_key", re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b")),
    ("github_token", re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{30,}\b")),
    ("github_pat", re.compile(r"\bgithub_pat_[A-Za-z0-9_]{40,}\b")),
    ("gitlab_token", re.compile(r"\bglpat-[A-Za-z0-9_\-]{20,}\b")),
    ("slack_token", re.compile(r"\bxox[abprs]-[A-Za-z0-9-]{10,}\b")),
    ("stripe_key", re.compile(r"\b(?:sk|rk)_(?:live|test)_[A-Za-z0-9]{16,}\b")),
    ("openai_like_key", re.compile(r"\bsk-[A-Za-z0-9_\-]{20,}\b")),
    ("google_api_key", re.compile(r"\bAIza[0-9A-Za-z_\-]{35}\b")),
    ("jwt", re.compile(r"\beyJ[A-Za-z0-9_\-]{8,}\.[A-Za-z0-9_\-]{8,}\.[A-Za-z0-9_\-]{8,}\b")),
    ("private_key", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    ("url_credentials", re.compile(r"\b[a-zA-Z][a-zA-Z0-9+.\-]*://[^\s:/@]+:[^\s@/]+@")),
]

PLACEHOLDER_RE = re.compile(
    r"^(?:<[^>]*>|\[[^\]]*\]|\{\{[^}]*\}\}|changeme|change[-_]?me|your[-_].*|xxx+|todo|tbd|"
    r"placeholder|example|dummy|secret|password|replace[-_]?me|\*+|\.\.\.)$", re.IGNORECASE)
INTERPOLATION_RE = re.compile(r"\$\{[^}]+\}|\$[A-Za-z_][A-Za-z0-9_]*|\$\{\{[^}]+\}\}")

REDACTED = "••••••"


# --------------------------------------------------------------------------- detection

def _tokens(name: str) -> list[str]:
    return [t for t in re.split(r"[_\-.]+", name.upper()) if t]


# User-configurable extra name tokens (Settings → Secret detection).
EXTRA_SENSITIVE_TOKENS: set[str] = set()


def configure_sensitive_tokens(tokens: list[str]) -> None:
    EXTRA_SENSITIVE_TOKENS.clear()
    EXTRA_SENSITIVE_TOKENS.update(t.strip().upper() for t in tokens if t.strip() and re.fullmatch(r"[A-Za-z0-9]{2,40}", t.strip()))


def is_sensitive_name(name: str) -> bool:
    upper = name.upper()
    if NON_SECRET_NAMES.search(upper):
        return False
    toks = _tokens(upper)
    if any(t in SENSITIVE_NAME_TOKENS or t in EXTRA_SENSITIVE_TOKENS for t in toks):
        return True
    for i, t in enumerate(toks):
        if t in ("KEY", "KEYS") and i > 0 and toks[i - 1] in SENSITIVE_KEY_PREFIXES:
            return True
        if t.endswith("APIKEY") or t.endswith("SECRETKEY"):
            return True
    # Connection strings usually carry credentials.
    if toks and toks[-1] in ("URL", "URI", "DSN") and any(
            t in ("DB", "DATABASE", "POSTGRES", "PG", "MYSQL", "MONGO", "MONGODB", "REDIS", "AMQP", "RABBITMQ")
            for t in toks):
        return True
    if upper.endswith("DATABASE_URL") or upper.endswith("_DSN") or upper in ("REDIS_URL", "MONGO_URL", "MONGODB_URI", "AMQP_URL"):
        return True
    return False


def shannon_entropy(s: str) -> float:
    if not s:
        return 0.0
    counts: dict[str, int] = {}
    for c in s:
        counts[c] = counts.get(c, 0) + 1
    n = len(s)
    return -sum((c / n) * math.log2(c / n) for c in counts.values())


def value_pattern_hits(value: str) -> list[str]:
    return [name for name, rx in VALUE_PATTERNS if rx.search(value)]


def looks_like_secret_value(value: str) -> bool:
    v = value.strip()
    if not v:
        return False
    if value_pattern_hits(v):
        return True
    # URLs without embedded credentials and filesystem paths are configuration, not secrets.
    if re.match(r"^[a-zA-Z][\w+.\-]*://[^@\s]*$", v) and "?" not in v:
        return False
    if re.match(r"^[./~][\w./\-]*$", v):
        return False
    # High-entropy, token-shaped strings (no spaces, long, mixed classes)
    if len(v) >= 20 and " " not in v and shannon_entropy(v) >= 3.8:
        classes = sum(bool(re.search(p, v)) for p in (r"[a-z]", r"[A-Z]", r"[0-9]", r"[^A-Za-z0-9]"))
        if classes >= 3:
            return True
    return False


def classify_value(name: str, value: str | None) -> ValueState:
    if value is None or value.strip() == "":
        return ValueState.EMPTY
    v = value.strip()
    if INTERPOLATION_RE.fullmatch(v) or v.startswith("${") or v.startswith("${{"):
        return ValueState.INTERPOLATED
    if PLACEHOLDER_RE.match(v):
        return ValueState.PLACEHOLDER
    if looks_like_secret_value(v) or is_sensitive_name(name):
        return ValueState.SECRET
    return ValueState.SET


_FP_KEY = hashlib.sha256(os.urandom(32)).digest()


def value_fingerprint(value: str | None) -> str | None:
    """Per-process keyed hash. Supports "do these two declarations hold the same
    value?" within a scan. It cannot be compared across runs or reversed
    offline, because the key never leaves memory."""
    if value is None:
        return None
    return hmac.new(_FP_KEY, value.encode("utf-8", "replace"), hashlib.sha256).hexdigest()[:16]


def safe_preview(name: str, value: str | None, allow_values: bool) -> str | None:
    """A short preview for *non-sensitive* values in template files only."""
    if not allow_values or value is None:
        return None
    v = value.strip()
    state = classify_value(name, v)
    if state in (ValueState.EMPTY,):
        return ""
    if state in (ValueState.SECRET,):
        return None
    if len(v) > 40 or looks_like_secret_value(v):
        return None
    if state == ValueState.SET and re.search(r"://", v):
        # URLs reveal infrastructure; show only the scheme.
        return v.split("://", 1)[0] + "://…"
    return v


# --------------------------------------------------------------------------- scrubbing

_KV_SECRET_RE = re.compile(
    r"(?P<key>[A-Za-z_][A-Za-z0-9_.\-]*)(?P<sep>\s*[:=]\s*|\s+)(?P<q>['\"]?)(?P<val>[^\s'\"#,;]{4,})")


def scrub_text(text: str) -> str:
    """Remove secret-looking substrings from free text (logs, error messages)."""
    if not text:
        return text
    out = text
    for _name, rx in VALUE_PATTERNS:
        if _name == "url_credentials":
            out = rx.sub(lambda m: re.sub(r"://([^:/@]+):[^@]+@", r"://\1:" + REDACTED + "@", m.group(0)), out)
        else:
            out = rx.sub(REDACTED, out)

    def kv(m: re.Match[str]) -> str:
        val = m.group("val")
        if val.startswith("$") or PLACEHOLDER_RE.match(val.strip("`'\".,")):
            return m.group(0)
        if not re.search(r"[A-Za-z0-9]", val):
            return m.group(0)  # rulers and punctuation, e.g. "# --- Auth -----"
        if not m.group("sep").strip() and not looks_like_secret_value(val):
            return m.group(0)  # prose such as "token expired" needs a real-looking value
        if is_sensitive_name(m.group("key")) and not INTERPOLATION_RE.fullmatch(val):
            return f"{m.group('key')}{m.group('sep')}{m.group('q')}{REDACTED}"
        return m.group(0)

    out = _KV_SECRET_RE.sub(kv, out)
    return out


def scrub_obj(obj):
    """Scrub every string inside a JSON-like structure (keys untouched)."""
    if isinstance(obj, str):
        return scrub_text(obj)
    if isinstance(obj, list):
        return [scrub_obj(x) for x in obj]
    if isinstance(obj, dict):
        return {k: scrub_obj(v) for k, v in obj.items()}
    return obj


_DOTENV_LINE = re.compile(r"^(?P<pre>\s*(?:export\s+)?[A-Za-z_][A-Za-z0-9_.\-]*\s*=\s*)(?P<val>.*)$")


_PLAIN_URL = re.compile(r"^[a-zA-Z][\w+.\-]*://[^@\s?#]*$")


def redact_line(line: str, file_kind: str, redact_all_values: bool) -> str:
    """Redact one line of a file for display.

    ``redact_all_values`` is True for real dotenv files (``.env``, ``.env.production``):
    every value is masked whatever it looks like.
    """
    if file_kind == "dotenv":
        m = _DOTENV_LINE.match(line)
        if m:
            val = m.group("val")
            raw = val.strip()
            if raw == "" or raw.startswith("#"):
                return line
            if redact_all_values:
                return m.group("pre") + REDACTED
            key = m.group("pre").split("=")[0].replace("export", "").strip()
            stripped = raw.strip("'\"")
            # A credential-free URL in a template (redis://localhost:6379) is
            # documentation, not a secret, even under a sensitive-looking name.
            if _PLAIN_URL.match(stripped) and not value_pattern_hits(stripped):
                return line
            if classify_value(key, stripped) == ValueState.SECRET:
                return m.group("pre") + REDACTED
            return line
        return scrub_text(line)
    return scrub_text(line)


# --------------------------------------------------------------------------- logging

class RedactingFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:  # noqa: A003
        # Scrub the template and each string argument separately so formatters
        # that unpack record.args (uvicorn's access log does) keep working.
        if isinstance(record.msg, str):
            record.msg = scrub_text(record.msg)
        args = record.args
        if isinstance(args, tuple):
            record.args = tuple(scrub_text(a) if isinstance(a, str) else a for a in args)
        elif isinstance(args, dict):
            record.args = {k: scrub_text(v) if isinstance(v, str) else v for k, v in args.items()}
        return True


def install_log_redaction() -> None:
    f = RedactingFilter()
    for name in ("", "keyweft", "uvicorn", "uvicorn.error", "uvicorn.access", "fastapi"):
        lg = logging.getLogger(name)
        if not any(isinstance(x, RedactingFilter) for x in lg.filters):
            lg.addFilter(f)
        for h in lg.handlers:
            if not any(isinstance(x, RedactingFilter) for x in h.filters):
                h.addFilter(f)


@dataclass
class RedactionReport:
    """Counts only, never values, for the transparency panel."""
    secret_like_names: int = 0
    secret_values_seen: int = 0
    files_fully_masked: list[str] = field(default_factory=list)
