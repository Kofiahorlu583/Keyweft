import json
import logging

from keyweft.models import ValueState
from keyweft.redaction import (REDACTED, RedactingFilter, classify_value, is_sensitive_name, looks_like_secret_value,
                               redact_line, safe_preview, scrub_obj, scrub_text)

FAKE_GH = "ghp_" + "a1B2c3D4e5F6g7H8i9J0k1L2m3N4o5P6q7R8"
FAKE_AWS = "AKIA" + "ABCDEFGHIJKLMNOP"
FAKE_STRIPE = "sk_live_" + "51HxxxxxxxxxxxxxxxxxxXYZ"


def test_sensitive_names():
    for n in ("JWT_SECRET", "DB_PASSWORD", "STRIPE_API_KEY", "GITHUB_TOKEN", "AWS_SECRET_ACCESS_KEY", "DATABASE_URL",
              "SENTRY_DSN", "DB_CONNECTION_URL"):
        assert is_sensitive_name(n), n
    for n in ("PORT", "LOG_LEVEL", "PUBLIC_KEY", "STRIPE_PUBLISHABLE_KEY", "KEY_PREFIX", "TOKEN_TTL", "CACHE_KEY"):
        assert not is_sensitive_name(n), n


def test_value_patterns():
    for v in (FAKE_GH, FAKE_AWS, FAKE_STRIPE, "-----BEGIN RSA PRIVATE KEY-----", "postgres://user:pw@host/db",
              "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0NSJ9.c2lnbmF0dXJlc2lnbmF0dXJl"):
        assert looks_like_secret_value(v), v
    for v in ("info", "8080", "http://localhost:3000", "true", "production"):
        assert not looks_like_secret_value(v), v


def test_classify_value_states():
    assert classify_value("A", "") == ValueState.EMPTY
    assert classify_value("A", "${OTHER}") == ValueState.INTERPOLATED
    assert classify_value("A", "<your-key>") == ValueState.PLACEHOLDER
    assert classify_value("A", "changeme") == ValueState.PLACEHOLDER
    assert classify_value("JWT_SECRET", "abc") == ValueState.SECRET
    assert classify_value("PORT", "8080") == ValueState.SET


def test_preview_only_for_non_sensitive_template_values():
    assert safe_preview("PORT", "8080", allow_values=True) == "8080"
    assert safe_preview("JWT_SECRET", "abc", allow_values=True) is None
    assert safe_preview("PORT", "8080", allow_values=False) is None
    assert safe_preview("API_BASE", "https://internal.example.com/v1", allow_values=True) == "https://…"


def test_scrub_text_removes_tokens_and_credentials():
    s = scrub_text(f"token={FAKE_GH} url=postgres://admin:hunter2@db:5432/x JWT_SECRET=abcdef1234 PORT=8080")
    assert FAKE_GH not in s and "hunter2" not in s and "abcdef1234" not in s
    assert "PORT=8080" in s and "admin" in s


def test_scrub_text_keeps_interpolations():
    s = "Add `- JWT_SECRET=${JWT_SECRET}` to the service"
    assert scrub_text(s) == s


def test_scrub_obj_preserves_json_structure():
    doc = {"a": f"key {FAKE_AWS}", "entry": "DB_CONNECTION_URL=", "list": ["SECRET_TOKEN=abcd1234"]}
    out = scrub_obj(doc)
    json.dumps(out)
    assert FAKE_AWS not in out["a"] and out["entry"] == "DB_CONNECTION_URL="
    assert "abcd1234" not in out["list"][0]


def test_redact_line_masks_every_value_in_real_env_files():
    assert redact_line("PORT=8080", "dotenv", redact_all_values=True) == f"PORT={REDACTED}"
    assert redact_line("PORT=8080", "dotenv", redact_all_values=False) == "PORT=8080"
    assert redact_line("JWT_SECRET=abc", "dotenv", redact_all_values=False) == f"JWT_SECRET={REDACTED}"
    assert redact_line("# comment", "dotenv", True) == "# comment"
    assert redact_line("EMPTY=", "dotenv", True) == "EMPTY="


def test_redact_line_yaml():
    line = "      DATABASE_URL: postgres://postgres:postgres@localhost:5432/orders_test"
    out = redact_line(line, "compose", False)
    assert "postgres:postgres@" not in out


def test_logging_filter_redacts(caplog):
    logger = logging.getLogger("keyweft.test")
    logger.addFilter(RedactingFilter())
    with caplog.at_level(logging.INFO, logger="keyweft.test"):
        logger.info("loaded %s", f"API_KEY={FAKE_STRIPE}")
    assert FAKE_STRIPE not in caplog.text


def test_log_filter_keeps_args_shape_for_access_logs():
    """uvicorn's access formatter unpacks record.args; the filter must keep the tuple."""
    import logging
    from keyweft.redaction import RedactingFilter

    rec = logging.LogRecord("uvicorn.access", logging.INFO, __file__, 1,
                            '%s - "%s %s HTTP/%s" %d',
                            ("127.0.0.1:1", "GET", "/api/x?token=ghp_" + "a" * 36, "1.1", 200), None)
    assert RedactingFilter().filter(rec)
    assert isinstance(rec.args, tuple) and len(rec.args) == 5
    assert "ghp_" + "a" * 36 not in rec.getMessage()


def test_template_url_without_credentials_is_shown_but_creds_are_not():
    from keyweft.redaction import redact_line
    assert redact_line("REDIS_URL=redis://localhost:6379", "dotenv", False) == "REDIS_URL=redis://localhost:6379"
    out = redact_line("DATABASE_URL=postgres://app:hunter2secret@db:5432/app", "dotenv", False)
    assert "hunter2secret" not in out
    assert "localhost" not in redact_line("REDIS_URL=redis://localhost:6379", "dotenv", True)


def test_scrub_text_leaves_comment_rulers_and_prose_alone():
    from keyweft.redaction import scrub_text
    assert scrub_text("# --- Auth ---------------------") == "# --- Auth ---------------------"
    assert scrub_text("password expired yesterday") == "password expired yesterday"
    assert "hunter2secret" not in scrub_text("password: hunter2secret")
    assert "ghp_" + "b" * 36 not in scrub_text("token ghp_" + "b" * 36)
