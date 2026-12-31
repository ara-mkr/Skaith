"""API firewall, rate limiting, security headers, body size cap, and optional session auth."""

from __future__ import annotations

import contextlib
import ipaddress
import os
import threading
import time
from collections import deque
from urllib.parse import urlsplit

from fastapi import Request
from fastapi.responses import JSONResponse, Response
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.types import ASGIApp

from helix.api.auth import verify_session_token
from helix.audit import AuditLog
from helix.config import Settings

_IPNetwork = ipaddress.IPv4Network | ipaddress.IPv6Network
# The broker sends the browser back without a session. That page only accepts a one-time state.
_PUBLIC_PATHS = frozenset(
    {"/", "/health", "/api/v1/auth/login", "/api/v1/broker/callback", "/docs", "/openapi.json"}
)


def _parse_allowed_networks(raw: str) -> list[_IPNetwork]:
    nets: list[_IPNetwork] = []
    for token in raw.split(","):
        cleaned = token.strip()
        if not cleaned:
            continue
        try:
            nets.append(ipaddress.ip_network(cleaned, strict=False))
        except ValueError:
            continue
    return nets


def _in_networks(ip: str, nets: list[_IPNetwork]) -> bool:
    try:
        addr = ipaddress.ip_address(ip)
    except ValueError:
        return False
    return any(addr in net for net in nets)


def _client_ip(request: Request, trusted_proxies: list[_IPNetwork]) -> str:
    """Client address. Trusts `X-Forwarded-For` only from a known proxy."""
    peer = request.client.host if request.client else "unknown"
    if not _in_networks(peer, trusted_proxies):
        return peer
    hops = [h.strip() for h in request.headers.get("x-forwarded-for", "").split(",") if h.strip()]
    for hop in reversed(hops):
        if not _in_networks(hop, trusted_proxies):
            return hop
    return peer


def _split(raw: str) -> frozenset[str]:
    return frozenset(item.strip().lower() for item in raw.split(",") if item.strip())


class SlidingWindowLimiter:
    """Thread-safe per-key sliding-window rate limiter."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._buckets: dict[str, deque[float]] = {}

    def allow(self, key: str, limit: int, window_seconds: float) -> tuple[bool, int]:
        now = time.monotonic()
        cutoff = now - window_seconds
        with self._lock:
            dq = self._buckets.setdefault(key, deque())
            while dq and dq[0] <= cutoff:
                dq.popleft()
            if len(dq) >= limit:
                retry_after = max(1, int(window_seconds - (now - dq[0])))
                return False, retry_after
            dq.append(now)
            return True, 0


class SecurityFirewallMiddleware(BaseHTTPMiddleware):
    """Enforces IP allowlist, body cap, rate limiting, security headers, and optional auth."""

    def __init__(
        self,
        app: ASGIApp,
        settings: Settings,
        *,
        allowed_ips_raw: str | None = None,
        require_auth: bool | None = None,
        rate_limit_per_min: int = 240,
        auth_rate_limit_per_min: int = 10,
        max_body_bytes: int = 2 * 1024 * 1024,
        trusted_proxies_raw: str | None = None,
    ) -> None:
        super().__init__(app)
        self._settings = settings
        raw_ips = (
            allowed_ips_raw
            if allowed_ips_raw is not None
            else os.environ.get("HELIX_ALLOWED_IPS", "")
        )
        self._allowed_nets = _parse_allowed_networks(raw_ips)
        self._trusted_proxies = _parse_allowed_networks(
            trusted_proxies_raw
            if trusted_proxies_raw is not None
            else os.environ.get("HELIX_TRUSTED_PROXIES", "")
        )
        self._allowed_hosts = _split(os.environ.get("HELIX_ALLOWED_HOSTS", ""))
        self._allowed_origins = frozenset(o.lower() for o in settings.cors_origins)
        env_req = os.environ.get("HELIX_REQUIRE_AUTH", "").strip().lower()
        self._require_auth = (
            require_auth if require_auth is not None else env_req in {"1", "true", "yes"}
        )
        self._rate_limit = rate_limit_per_min
        self._auth_rate_limit = auth_rate_limit_per_min
        self._max_body_bytes = max_body_bytes
        self._limiter = SlidingWindowLimiter()

    def _audit_block(self, action: str, ip: str, path: str, detail: str) -> None:
        with contextlib.suppress(OSError):
            AuditLog(self._settings.helix_data_dir).append(
                category="risk",
                action=action,
                payload={"ip": ip, "path": path, "detail": detail},
            )

    def _apply_headers(self, request: Request, response: Response) -> Response:
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        response.headers.setdefault(
            "Permissions-Policy",
            # The microphone is for this app's own page only, and the browser still asks first.
            "camera=(), microphone=(self), geolocation=(), payment=()",
        )
        response.headers.setdefault("Cross-Origin-Opener-Policy", "same-origin")
        response.headers.setdefault("X-Permitted-Cross-Domain-Policies", "none")
        if response.headers.get("content-type", "").startswith("text/html"):
            # The page may only talk to this server. Inline scripts are Next.js boot code.
            response.headers.setdefault(
                "Content-Security-Policy",
                "default-src 'self'; script-src 'self' 'unsafe-inline'; "
                "style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; "
                "connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'",
            )
        if request.headers.get("x-forwarded-proto") == "https":
            response.headers.setdefault(
                "Strict-Transport-Security",
                "max-age=31536000; includeSubDomains",
            )
        return response

    async def dispatch(
        self,
        request: Request,
        call_next: RequestResponseEndpoint,
    ) -> Response:
        ip = _client_ip(request, self._trusted_proxies)
        path = request.url.path

        # Pinned hosts stop DNS rebinding; the Origin check stops cross-site writes, which any
        # web page could otherwise send to an API listening on localhost.
        if self._allowed_hosts and (request.url.hostname or "").lower() not in self._allowed_hosts:
            return self._apply_headers(
                request, JSONResponse(status_code=400, content={"detail": "Unknown host"})
            )
        origin = request.headers.get("origin", "").lower()
        if request.method not in {"GET", "HEAD", "OPTIONS"} and origin:
            # Hosts only: behind a TLS proxy the scheme seen here is http while Origin is https.
            same_origin = urlsplit(origin).netloc == request.headers.get("host", "").lower()
            if not same_origin and origin not in self._allowed_origins:
                self._audit_block("firewall_cross_site", ip, path, origin[:200])
                return self._apply_headers(
                    request,
                    JSONResponse(status_code=403, content={"detail": "Cross-site write blocked"}),
                )

        # Allow CORS preflight requests to reach CORSMiddleware cleanly.
        if request.method == "OPTIONS":
            return self._apply_headers(request, await call_next(request))

        # Optional IP / CIDR firewall allowlist
        if self._allowed_nets and path != "/health" and not _in_networks(ip, self._allowed_nets):
            self._audit_block("firewall_ip_blocked", ip, path, "ip_not_in_allowlist")
            return self._apply_headers(
                request,
                JSONResponse(status_code=403, content={"detail": "IP blocked by firewall"}),
            )

        # Request body size limit
        content_length = request.headers.get("content-length")
        if (
            content_length
            and content_length.isdigit()
            and int(content_length) > self._max_body_bytes
        ):
            self._audit_block("firewall_body_too_large", ip, path, content_length)
            return self._apply_headers(
                request,
                JSONResponse(status_code=413, content={"detail": "Request payload too large"}),
            )

        # Per-IP sliding-window rate limit on the API (stricter on login). Page assets are free.
        if not path.startswith("/api/"):
            return self._apply_headers(request, await call_next(request))
        is_auth = path == "/api/v1/auth/login"
        limit = self._auth_rate_limit if is_auth else self._rate_limit
        bucket = f"{ip}:{'auth' if is_auth else 'api'}"
        ok, retry_after = self._limiter.allow(bucket, limit=limit, window_seconds=60.0)
        if not ok:
            self._audit_block("firewall_rate_limited", ip, path, f"retry_after={retry_after}s")
            return self._apply_headers(
                request,
                JSONResponse(
                    status_code=429,
                    content={"detail": "Rate limit exceeded"},
                    headers={"Retry-After": str(retry_after)},
                ),
            )

        # Optional strict session auth enforcement on /api/v1/*
        if self._require_auth and path.startswith("/api/v1/") and path not in _PUBLIC_PATHS:
            auth_hdr = request.headers.get("authorization", "")
            token = (
                auth_hdr[7:].strip()
                if auth_hdr.lower().startswith("bearer ")
                else request.headers.get("x-helix-token", "").strip()
            )
            secret = self._settings.helix_secret_key.get_secret_value()
            if not token or verify_session_token(token, secret) is None:
                self._audit_block("firewall_auth_denied", ip, path, "missing_or_invalid_token")
                return self._apply_headers(
                    request,
                    JSONResponse(status_code=401, content={"detail": "Authentication required"}),
                )

        response = await call_next(request)
        return self._apply_headers(request, response)
