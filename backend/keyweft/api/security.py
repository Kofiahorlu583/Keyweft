"""HTTP-layer protections for the local API.

The threats here are *other websites* in the user's browser (CSRF, DNS
rebinding) and, optionally, other local processes.

* Host allow-list: rejects DNS-rebinding requests whose Host is an attacker
  domain that resolves to 127.0.0.1.
* State-changing requests must carry ``X-Keyweft-Client``. A custom header
  forces a CORS preflight, and CORS is not enabled for foreign origins, so a
  browser on another site cannot send them. If an ``Origin`` header is
  present it must be a local origin.
* Optional bearer token (``KEYWEFT_API_TOKEN``) for local-process isolation.
* Body-size ceiling, security headers, no-store caching for API responses.
"""
from __future__ import annotations

import hmac
import os
import re
from urllib.parse import urlparse

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse

LOCAL_HOSTS = {"127.0.0.1", "localhost", "::1", "[::1]"}
EXTRA_HOSTS = {h.strip() for h in os.environ.get("KEYWEFT_ALLOWED_HOSTS", "").split(",") if h.strip()}
UNSAFE = {"POST", "PUT", "PATCH", "DELETE"}
MAX_BODY = 1 * 1024 * 1024
MAX_UPLOAD_BODY = 24 * 1024 * 1024

CSP = ("default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
       "font-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'; "
       "object-src 'none'")


def _hostname(host_header: str) -> str:
    if host_header.startswith("["):
        return host_header.split("]")[0] + "]"
    return host_header.rsplit(":", 1)[0] if re.search(r":\d+$", host_header) else host_header


def _deny(status: int, code: str, msg: str) -> JSONResponse:
    return JSONResponse({"error": msg, "code": code}, status_code=status)


class LocalAPIGuard(BaseHTTPMiddleware):
    def __init__(self, app, testing: bool = False):
        super().__init__(app)
        self.testing = testing

    async def dispatch(self, request: Request, call_next):
        host = _hostname(request.headers.get("host", ""))
        allowed_hosts = LOCAL_HOSTS | EXTRA_HOSTS | ({"testserver"} if self.testing else set())
        if host not in allowed_hosts:
            return _deny(421, "bad_host", "Requests must target a local host.")

        path = request.url.path
        if path.startswith("/api/"):
            token = os.environ.get("KEYWEFT_API_TOKEN")
            if token:
                auth = request.headers.get("authorization", "")
                if not hmac.compare_digest(auth, f"Bearer {token}"):
                    return _deny(401, "unauthorized", "Missing or invalid API token.")
            if request.method in UNSAFE:
                origin = request.headers.get("origin")
                if origin:
                    oh = urlparse(origin).hostname or ""
                    oh = f"[{oh}]" if ":" in oh else oh
                    if oh not in allowed_hosts:
                        return _deny(403, "bad_origin", "Cross-origin requests are not allowed.")
                if request.headers.get("x-keyweft-client") not in ("web", "cli", "test"):
                    return _deny(403, "missing_client_header", "Missing X-Keyweft-Client header.")
            cl = request.headers.get("content-length")
            if cl is None and "transfer-encoding" in request.headers:
                # Without a length the size ceiling below could not be enforced. Browsers always send one.
                return _deny(411, "length_required", "Content-Length is required.")
            limit = MAX_UPLOAD_BODY if path.endswith("/upload") else MAX_BODY
            if cl and cl.isdigit() and int(cl) > limit:
                return _deny(413, "too_large", "Request body too large.")

        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Cross-Origin-Opener-Policy"] = "same-origin"
        response.headers["Content-Security-Policy"] = CSP
        if path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        return response
