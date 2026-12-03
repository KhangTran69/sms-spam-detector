"""FastAPI application for SMS spam prediction and the bundled web UI.

Design notes
------------
* Model loading is lazy and locked: the artifact is loaded on the first request
  that needs it, reused afterwards, and a missing/corrupt artifact never stops
  the process from starting (the API returns 503 with an actionable message).
* Every error response uses one stable schema:
  ``{"error": {"code": str, "message": str, "details": list | None}}``.
  Validation details are sanitized so user message text is never echoed back.
* CORS is same-origin by default. Configure extra trusted browser origins with
  the ``SMSD_CORS_ORIGINS`` environment variable (comma-separated). Wildcards
  are rejected; ``allow_credentials`` stays disabled.
* Messages are analyzed in memory only: nothing is logged, stored, or returned
  beyond the response body.
* The model artifact path can be overridden with ``SMSD_MODEL_PATH`` (handled by
  ``src.predict.default_model_path``) for containers/deployments.
"""

from __future__ import annotations

import asyncio
import ipaddress
import json
import logging
import math
import os
import threading
import time
import uuid
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response
from starlette.exceptions import HTTPException as StarletteHTTPException

from api.blocking import run_blocking
from api.donations import DEFAULT_DONATION_DB
from api.ops_metrics import operations_monitor
from api.rate_limiter import (
    RateLimiter,
    RateLimiterUnavailable,
    RedisRateLimiter,
    create_rate_limiter,
)
from api.request_boundary import boundary_status, public_origins, trusted_authorities
from src.ensemble import TransformerModelError
from src.monitor import default_monitor, prepare_artifact_baseline
from src.predict import (
    ModelArtifactError,
    ModelBundle,
    load_model,
)

ROOT = Path(__file__).resolve().parents[1]
# Bundled with the package (see [tool.setuptools.package-data]) so `pip install .` serves the UI.
WEB_DIR = Path(__file__).resolve().parent / "web"
MAX_REQUEST_BYTES = 1_000_000  # 1 MB cap on the raw JSON body
REQUEST_BODY_TIMEOUT_SECONDS = float(os.environ.get("SMSD_BODY_TIMEOUT_SECONDS", "10"))
if not math.isfinite(REQUEST_BODY_TIMEOUT_SECONDS) or REQUEST_BODY_TIMEOUT_SECONDS <= 0:
    raise ValueError("SMSD_BODY_TIMEOUT_SECONDS must be a finite positive number")
MAX_IN_FLIGHT_WRITES = int(os.environ.get("SMSD_MAX_IN_FLIGHT_WRITES", "16"))
if MAX_IN_FLIGHT_WRITES <= 0:
    raise ValueError("SMSD_MAX_IN_FLIGHT_WRITES must be positive")
REQUEST_ADMISSION = threading.BoundedSemaphore(MAX_IN_FLIGHT_WRITES)
FEEDBACK_ENABLED = os.environ.get("SMSD_FEEDBACK_ENABLED", "").strip().lower() in {"1", "true", "yes"}
DONATIONS_ENABLED = os.environ.get("SMSD_DONATIONS_ENABLED", "").strip().lower() in {"1", "true", "yes"}
DONATION_NOTICE_VERSION = "2026-11-01-v4"
DONATIONS_OPERATOR_CONTACT = os.environ.get("SMSD_DONATIONS_OPERATOR_CONTACT", "").strip()
DONATION_DB_PATH = Path(os.environ.get("SMSD_DONATIONS_PATH", str(DEFAULT_DONATION_DB)))
DONATION_RATE_LIMIT_PER_MINUTE = max(1, int(os.environ.get("SMSD_DONATION_RATE_LIMIT_PER_MINUTE", "5")))
SMSD_ENV = os.environ.get("SMSD_ENV", "development").strip().lower()
if SMSD_ENV not in {"development", "production", "test"}:
    raise ValueError("SMSD_ENV must be development, production or test")
METRICS_TOKEN = os.environ.get("SMSD_METRICS_TOKEN", "")
TRUSTED_AUTHORITIES = trusted_authorities(os.environ.get("SMSD_TRUSTED_HOSTS", ""))


# CIDRs whose forwarded headers may be trusted. Empty means "trust no proxy".
def _trusted_proxies(raw: str) -> tuple[ipaddress.IPv4Network | ipaddress.IPv6Network, ...]:
    networks: list[ipaddress.IPv4Network | ipaddress.IPv6Network] = []
    for item in raw.split(","):
        item = item.strip()
        if not item:
            continue
        networks.append(ipaddress.ip_network(item, strict=False))
    return tuple(networks)


TRUSTED_PROXIES = _trusted_proxies(os.environ.get("SMSD_TRUSTED_PROXIES", ""))
BOUNDARY_ORIGINS = public_origins(os.environ.get("SMSD_CORS_ORIGINS", "")) if TRUSTED_AUTHORITIES else frozenset()
_monitor_baseline = os.environ.get("SMSD_MONITOR_BASELINE_PATH", "").strip()
MONITOR_BASELINE_PATH = Path(_monitor_baseline) if _monitor_baseline else None
ALLOW_LEGACY_MODEL = os.environ.get("SMSD_ALLOW_LEGACY_MODEL", "").strip().lower() in {"1", "true", "yes"}
# Optional operator token for POST /admin/reload-model; the route stays closed
# (404) when unset or when a wrong token is supplied.
ADMIN_TOKEN = os.environ.get("SMSD_ADMIN_TOKEN", "")
if SMSD_ENV != "production":
    ADMIN_TOKEN = ADMIN_TOKEN.strip()
if SMSD_ENV == "production":
    # Anonymous correction intake has no authentication or abuse controls.
    FEEDBACK_ENABLED = False
_feedback_path = os.environ.get("SMSD_FEEDBACK_PATH", "").strip()
FEEDBACK_PATH = Path(_feedback_path) if _feedback_path else ROOT / "data" / "feedback" / "reports.jsonl"
MAX_FEEDBACK_BYTES = 10 * 1024 * 1024
_feedback_lock = threading.Lock()
DEFAULT_CORS_ORIGINS = ("http://127.0.0.1:8000", "http://localhost:8000")
PREDICTION_RATE_LIMIT = max(1, int(os.environ.get("SMSD_RATE_LIMIT_PER_MINUTE", "60")))
_transformer_path = os.environ.get("SMSD_TRANSFORMER_MODEL_PATH", "").strip()
TRANSFORMER_MODEL_PATH = Path(_transformer_path) if _transformer_path else None
try:
    TRANSFORMER_CONFIDENCE_BAND = float(os.environ.get("SMSD_TRANSFORMER_CONFIDENCE_BAND", "0.10"))
except ValueError as exc:
    raise RuntimeError("SMSD_TRANSFORMER_CONFIDENCE_BAND must be a finite number in [0, 0.5].") from exc
if not math.isfinite(TRANSFORMER_CONFIDENCE_BAND) or not 0.0 <= TRANSFORMER_CONFIDENCE_BAND <= 0.5:
    raise RuntimeError("SMSD_TRANSFORMER_CONFIDENCE_BAND must be a finite number in [0, 0.5].")

SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Permissions-Policy": "geolocation=(), camera=(), microphone=()",
    "Content-Security-Policy": (
        "default-src 'self'; "
        "script-src 'self'; "
        "style-src 'self' 'unsafe-inline'; "
        "img-src 'self' data:; "
        "connect-src 'self'; "
        "object-src 'none'; "
        "base-uri 'self'"
    ),
}

_HTTP_ERROR_CODES = {
    400: "bad_request",
    409: "conflict",
    401: "unauthorized",
    403: "forbidden",
    404: "not_found",
    405: "method_not_allowed",
    408: "request_timeout",
    413: "payload_too_large",
    415: "unsupported_media_type",
    422: "validation_error",
    429: "rate_limited",
    500: "internal_error",
    503: "model_unavailable",
}

RATE_LIMIT_ENDPOINTS = {
    "/predict",
    "/analyze",
    "/analyze/batch",
    "/feedback",
    "/v1/predict",
    "/v1/analyze",
    "/v1/analyze/batch",
    "/v1/feedback",
}
RATE_LIMIT = int(os.environ.get("SMSD_RATE_LIMIT", "0"))
RATE_LIMIT_WINDOW = max(1, int(os.environ.get("SMSD_RATE_LIMIT_WINDOW", "60")))
MAX_FORWARDED_FOR_BYTES = 2048


def _client_ip(scope: dict[str, Any]) -> str:
    """Resolve the rate-limit identity from the peer and configured proxy hops."""
    client = scope.get("client")
    peer = str(client[0]) if client and len(client) > 0 and client[0] else "unknown"
    if peer == "unknown" or not TRUSTED_PROXIES:
        return peer
    try:
        address = ipaddress.ip_address(peer)
    except ValueError:
        return peer
    if not any(address in network for network in TRUSTED_PROXIES):
        return peer
    forwarded = [value for key, value in scope.get("headers", []) if key.lower() == b"x-forwarded-for"]
    if len(forwarded) != 1 or len(forwarded[0]) > MAX_FORWARDED_FOR_BYTES:
        return peer
    try:
        # Each trusted proxy adds the address of its actual peer at the right.
        # Stop at the first hop outside the proxy list. Earlier hops may have
        # been supplied by that untrusted peer.
        for hop in reversed(forwarded[0].decode("ascii").split(",")):
            if "%" in hop:
                return peer
            candidate = ipaddress.ip_address(hop.strip())
            if not any(candidate in network for network in TRUSTED_PROXIES):
                return str(candidate)
    except ValueError:
        return peer
    return peer


def _request_id(scope: dict[str, Any]) -> str:
    if SMSD_ENV == "production":
        # Client-supplied IDs can contain sensitive text even if syntactically valid.
        if "smsd.request_id" not in scope:
            scope["smsd.request_id"] = uuid.uuid4().hex
        return str(scope["smsd.request_id"])
    for key, value in scope.get("headers", []):
        if key.lower() != b"x-request-id":
            continue
        candidate = value.decode("latin-1").strip()
        if (
            1 <= len(candidate) <= 128
            and candidate.isascii()
            and all(char.isalnum() or char in "-._:" for char in candidate)
        ):
            return candidate
        break
    return uuid.uuid4().hex


def _check_rate_limit(ip: str, now: float | None = None) -> tuple[bool, int]:
    """Compatibility wrapper for the optional legacy global endpoint limit."""
    return RATE_LIMITER.check("legacy", ip, RATE_LIMIT, RATE_LIMIT_WINDOW, now)


def _reset_rate_limits() -> None:
    RATE_LIMITER.reset()


async def _check_rate_limiter(
    endpoint: str,
    identity: str,
    limit: int,
    window_seconds: int,
) -> tuple[bool, int]:
    limiter = RATE_LIMITER
    if isinstance(limiter, RedisRateLimiter):
        return await run_blocking(limiter.check, endpoint, identity, limit, window_seconds)
    return limiter.check(endpoint, identity, limit, window_seconds)


def _is_donation_path(path: str) -> bool:
    canonical = path.removeprefix("/v1")
    return canonical == "/donate" or canonical.startswith("/donate/")


def _safe_log_path(path: str) -> str:
    """Never record arbitrary user-controlled path segments in operational logs."""
    if _is_donation_path(path):
        return "/donate"
    canonical = path.removeprefix("/v1") if path.startswith("/v1/") else path
    safe_routes = {
        "/",
        "/health",
        "/ready",
        "/model-info",
        "/predict",
        "/analyze",
        "/analyze/batch",
        "/feedback",
        "/metrics",
        "/metrics/distribution",
        "/metrics/operations",
        "/admin/reload-model",
        "/sw.js",
        "/manifest.webmanifest",
        "/privacy-notice",
    }
    if canonical in safe_routes:
        return path
    if path.startswith("/static/"):
        return "/static/*"
    return "/unmatched"


logger = logging.getLogger("api.main")
RATE_LIMITER: RateLimiter = create_rate_limiter()


def _log_request_completed(
    request_id: str,
    method: str,
    path: str,
    status: int,
    latency_ms: float,
    outcome: str = "",
) -> None:
    """Write message-free request metadata without persisting client IPs."""
    method = method if method in {"GET", "HEAD", "POST", "DELETE", "PUT", "PATCH", "OPTIONS"} else "OTHER"
    operations_monitor.record(method, path, status, latency_ms, outcome)
    logger.info(
        "%s",
        json.dumps(
            {
                "event": "request_completed",
                "request_id": request_id,
                "method": method,
                "path": path,
                "status": status,
                "latency_ms": latency_ms,
            },
            ensure_ascii=True,
        ),
    )


class RequestBodyLimitMiddleware:
    """Bound body consumption, enforce rate limits, security headers, request ID, and structured logging."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        start_time = time.perf_counter()
        raw_headers = scope.get("headers", [])
        request_id = _request_id(scope)
        status_code = 500
        response_started = False

        async def secure_send(message):
            nonlocal status_code, response_started
            if message["type"] == "http.response.start":
                response_started = True
                status_code = message.get("status", 200)
                headers = list(message.get("headers", []))
                present = {key.lower() for key, _ in headers}
                for name, value in SECURITY_HEADERS.items():
                    key = name.lower().encode("latin-1")
                    if key not in present:
                        headers.append((key, value.encode("latin-1")))
                if b"x-request-id" not in present:
                    headers.append((b"x-request-id", request_id.encode("latin-1")))
                if b"cache-control" not in present and method not in {"GET", "HEAD", "OPTIONS"}:
                    headers.append((b"cache-control", b"no-store"))
                message = {**message, "headers": headers}
            await send(message)

        client_ip = _client_ip(scope)
        path = scope.get("path", "")
        method = scope.get("method", "")
        log_path = _safe_log_path(path)

        # 1. Rate limiting check
        if path in RATE_LIMIT_ENDPOINTS:
            try:
                allowed, retry_after = await _check_rate_limiter("legacy", client_ip, RATE_LIMIT, RATE_LIMIT_WINDOW)
            except RateLimiterUnavailable:
                elapsed_ms = round((time.perf_counter() - start_time) * 1000, 2)
                _log_request_completed(request_id, method, log_path, 503, elapsed_ms, "rate_limiter_unavailable")
                await _error_response(
                    503,
                    "rate_limiter_unavailable",
                    "Request protection is temporarily unavailable. Retry later.",
                    headers={"X-Request-ID": request_id, "Retry-After": "30"},
                )(scope, receive, secure_send)
                return
            if not allowed:
                elapsed_ms = round((time.perf_counter() - start_time) * 1000, 2)
                _log_request_completed(
                    request_id,
                    method,
                    log_path,
                    429,
                    elapsed_ms,
                    "rate_limited",
                )
                await _error_response(
                    429,
                    "rate_limited",
                    "Rate limit exceeded. Please try again later.",
                    headers={"Retry-After": str(retry_after), "X-Request-ID": request_id},
                )(scope, receive, secure_send)
                return

        async def reject_body(status: int, code: str, message: str) -> None:
            elapsed_ms = round((time.perf_counter() - start_time) * 1000, 2)
            _log_request_completed(request_id, method, log_path, status, elapsed_ms, code)
            await _error_response(status, code, message, headers={"X-Request-ID": request_id})(
                scope, receive, secure_send
            )

        # Reject ambiguous framing even when the ASGI server has not done so.
        lengths = [value for key, value in raw_headers if key.lower() == b"content-length"]
        has_transfer_encoding = any(key.lower() == b"transfer-encoding" for key, _ in raw_headers)
        declared_length = None
        if lengths:
            if has_transfer_encoding:
                await reject_body(400, "bad_request", "Ambiguous request body framing.")
                return
            if len(lengths) != 1 or not lengths[0].isdigit():
                await reject_body(400, "bad_request", "Invalid Content-Length header.")
                return
            digits = lengths[0].lstrip(b"0") or b"0"
            if len(digits) > len(str(MAX_REQUEST_BYTES)) or int(digits) > MAX_REQUEST_BYTES:
                await reject_body(413, "payload_too_large", f"Request body is limited to {MAX_REQUEST_BYTES} bytes.")
                return
            declared_length = int(digits)

        # Read-only routes do not accept request bodies. Avoid unbounded
        # concurrent buffering by callers that bypass write admission.
        if method in {"GET", "HEAD", "OPTIONS"}:
            if declared_length not in (None, 0) or has_transfer_encoding:
                await reject_body(400, "bad_request", "This method does not accept a request body.")
                return
            body = b""
        else:
            body = None

        # A total deadline covers slow and fragmented uploads. A bytearray
        # avoids retaining one Python object per fragment (including empty ones).
        if body is None:
            buffer = bytearray()
            try:
                async with asyncio.timeout(REQUEST_BODY_TIMEOUT_SECONDS):
                    while True:
                        message = await receive()
                        if message["type"] == "http.disconnect":
                            return
                        if message["type"] != "http.request":
                            continue
                        chunk = message.get("body", b"")
                        if len(buffer) + len(chunk) > MAX_REQUEST_BYTES:
                            await reject_body(
                                413, "payload_too_large", f"Request body is limited to {MAX_REQUEST_BYTES} bytes."
                            )
                            return
                        buffer.extend(chunk)
                        if not message.get("more_body", False):
                            break
            except TimeoutError:
                await reject_body(408, "request_timeout", "Request body upload timed out. Try again.")
                return

            body = bytes(buffer)
            del buffer
            if declared_length is not None and len(body) != declared_length:
                await reject_body(400, "bad_request", "Request body length does not match its header.")
                return
        delivered = False

        async def replay_body():
            nonlocal delivered
            if not delivered:
                delivered = True
                return {"type": "http.request", "body": body, "more_body": False}
            return await receive()

        try:
            await self.app(scope, replay_body, secure_send)
        except Exception as exc:
            if SMSD_ENV != "production" or response_started:
                raise
            # Returning a handled response here prevents the ASGI server from
            # emitting an exception traceback that could contain user content.
            response = await unhandled_exception_handler(Request(scope), exc)
            await response(scope, replay_body, secure_send)
        finally:
            elapsed_ms = round((time.perf_counter() - start_time) * 1000, 2)
            _log_request_completed(
                request_id,
                method,
                log_path,
                status_code,
                elapsed_ms,
                scope.get("smsd.outcome", ""),
            )


class RequestBoundaryMiddleware:
    """Reject untrusted authorities and browser writes before rate admission."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http":
            method = scope.get("method", "")
            status = boundary_status(scope.get("headers", []), method, TRUSTED_AUTHORITIES, BOUNDARY_ORIGINS)
            if status is not None:
                request_id = _request_id(scope)
                code = "bad_request" if status == 400 else "forbidden"
                _log_request_completed(request_id, method, _safe_log_path(scope.get("path", "")), status, 0.0, code)
                await _error_response(
                    status, code, "Request authority or origin is not allowed.", headers={"X-Request-ID": request_id}
                )(scope, receive, send)
                return
        await self.app(scope, receive, send)


class WriteAdmissionMiddleware:
    """Reject excess write requests before Redis, body buffering or inference."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        method = scope.get("method", "")
        if scope["type"] != "http" or method in {"GET", "HEAD", "OPTIONS"}:
            await self.app(scope, receive, send)
            return
        if not REQUEST_ADMISSION.acquire(blocking=False):
            request_id = _request_id(scope)
            _log_request_completed(request_id, method, _safe_log_path(scope.get("path", "")), 503, 0.0, "service_busy")
            response = _error_response(
                503,
                "service_busy",
                "The detector is busy. Try again shortly.",
                headers={"Retry-After": "5", "X-Request-ID": request_id},
            )
            await response(scope, receive, send)
            return
        operations_monitor.write_started()
        try:
            await self.app(scope, receive, send)
        finally:
            operations_monitor.write_finished()
            REQUEST_ADMISSION.release()


class PredictionRateLimitMiddleware:
    """Bound anonymous prediction and optional donation traffic per IP."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        path = scope.get("path", "")
        method = scope.get("method")
        is_donation = scope["type"] == "http" and _is_donation_path(path)
        is_prediction = path in {
            "/predict",
            "/analyze",
            "/analyze/batch",
            "/v1/predict",
            "/v1/analyze",
            "/v1/analyze/batch",
        }
        if scope["type"] == "http" and (
            (method == "POST" and is_prediction) or (method in {"POST", "DELETE"} and is_donation)
        ):
            limit_check_started = time.perf_counter()
            identity = _client_ip(scope)
            endpoint = "donation" if is_donation else "prediction"
            limit = DONATION_RATE_LIMIT_PER_MINUTE if is_donation else PREDICTION_RATE_LIMIT
            try:
                allowed, retry_after = await _check_rate_limiter(endpoint, identity, limit, 60)
            except RateLimiterUnavailable:
                request_id = _request_id(scope)
                latency_ms = round((time.perf_counter() - limit_check_started) * 1000, 2)
                _log_request_completed(
                    request_id, method, _safe_log_path(path), 503, latency_ms, "rate_limiter_unavailable"
                )
                response = _error_response(
                    503,
                    "rate_limiter_unavailable",
                    "Request protection is temporarily unavailable. Retry later.",
                    headers={"Retry-After": "30", "X-Request-ID": request_id},
                )
                await response(scope, receive, send)
                return
            if not allowed:
                request_id = _request_id(scope)
                latency_ms = round((time.perf_counter() - limit_check_started) * 1000, 2)
                _log_request_completed(request_id, method, _safe_log_path(path), 429, latency_ms, "rate_limited")
                response = _error_response(
                    429,
                    "rate_limited",
                    "Too many prediction requests; retry later.",
                    headers={"Retry-After": str(retry_after), "X-Request-ID": request_id},
                )
                await response(scope, receive, send)
                return
        await self.app(scope, receive, send)


def cors_origins(raw: str | None = None) -> list[str]:
    """Return the allowed browser origins for CORS.

    Defaults to local same-origin development URLs. Set ``SMSD_CORS_ORIGINS``
    to a comma-separated list to add trusted origins. ``*`` is deliberately
    ignored so the API can never be opened to every origin by accident.
    """
    if raw is None:
        raw = os.environ.get("SMSD_CORS_ORIGINS", "")
    origins: list[str] = []
    for item in raw.split(","):
        origin = item.strip().rstrip("/")
        if not origin or origin == "*":
            continue
        if origin not in origins:
            origins.append(origin)
    return origins or list(DEFAULT_CORS_ORIGINS)


CORS_ORIGINS = sorted(BOUNDARY_ORIGINS) if TRUSTED_AUTHORITIES else cors_origins()

app = FastAPI(
    title="Philippine SMS Scam Detector",
    version="2.0.0",
    description=(
        "Classify Philippine SMS messages as spam/scam or ham. "
        "Messages are processed in memory and never stored or logged. "
        "Scores come from a model trained on a public English corpus plus synthetic "
        "Philippine templates and are not proof of real-world accuracy. Optional anonymous "
        "feedback stores selected labels and model metadata only, never SMS text."
    ),
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=False,
    allow_methods=["GET", "POST", "DELETE"],
    allow_headers=["Content-Type"],
)

# ---------------------------------------------------------------------------
# Model lifecycle
# ---------------------------------------------------------------------------
_model = None
_model_lock = threading.Lock()
_model_monitor_lock = threading.Lock()


def _require_serving_model(bundle: ModelBundle) -> None:
    if SMSD_ENV == "production" and getattr(bundle, "legacy", False) and not ALLOW_LEGACY_MODEL:
        raise ModelArtifactError(
            "Production requires a versioned model bundle with recorded training metadata. "
            "Train and evaluate a candidate bundle before deployment."
        )


def _activate_model(bundle: ModelBundle) -> None:
    global _model
    _require_serving_model(bundle)
    baseline = prepare_artifact_baseline(
        MONITOR_BASELINE_PATH,
        model_version=bundle.version,
        artifact_sha256=bundle.artifact_sha256,
        calibrated=bundle.metadata.get("probability_calibrated") is True and not bundle.legacy,
        ensemble_configured=TRANSFORMER_MODEL_PATH is not None,
    )
    with _model_monitor_lock:
        default_monitor.activate_artifact_baseline(baseline)
        _model = bundle


def get_model() -> ModelBundle:
    """Load the model artifact once (lazy, thread-safe) and reuse it.

    Raises ``FileNotFoundError`` / ``ModelArtifactError``; the exception handlers
    below translate those into a 503. Tests may monkeypatch this function or
    ``_model`` to inject an in-memory bundle.
    """
    bundle = _model
    if bundle is None:
        with _model_lock:
            bundle = _model
            if bundle is None:
                bundle = load_model()
                _activate_model(bundle)
                return bundle
    _require_serving_model(bundle)
    return bundle


def reload_model() -> str:
    """Atomically reload the model artifact and reconfigure the drift baseline.

    The candidate is fully loaded and validated before the swap, so a corrupt
    or incompatible bundle never replaces the running model.
    """
    with _model_lock:
        candidate = load_model()
        _activate_model(candidate)
        return candidate.version


def _model_version(model: Any) -> str | None:
    """Best-effort version string for a loaded bundle/pipeline (None if unknown)."""
    if model is None:
        return None
    version = getattr(model, "version", None)
    if isinstance(version, str) and version:
        return version
    metadata = getattr(model, "metadata", None)
    if isinstance(metadata, dict):
        value = metadata.get("model_version")
        if isinstance(value, str) and value:
            return value
    return None


def _json_safe(value: Any) -> Any:
    """Recursively convert metadata to plain JSON types (numpy/paths/objects)."""
    if isinstance(value, dict):
        return {str(key): _json_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [_json_safe(item) for item in value]
    if isinstance(value, bool) or value is None:
        return value
    if isinstance(value, (str, int, float)):
        return value
    item = getattr(value, "item", None)
    if callable(item):
        try:
            return _json_safe(item())
        except Exception:  # pragma: no cover - defensive only
            pass
    return str(value)


# ---------------------------------------------------------------------------
# Stable error schema
# ---------------------------------------------------------------------------
def _error_payload(code: str, message: str, details: list[Any] | None = None) -> dict[str, Any]:
    return {"error": {"code": code, "message": message, "details": details}}


def _error_response(
    status_code: int,
    code: str,
    message: str,
    details: list[Any] | None = None,
    headers: dict[str, str] | None = None,
) -> JSONResponse:
    merged_headers = {**SECURITY_HEADERS, "Cache-Control": "no-store"}
    if headers:
        merged_headers.update(headers)
    return JSONResponse(
        status_code=status_code,
        content=_error_payload(code, message, details),
        headers=merged_headers,
    )


def _with_train_hint(message: str) -> str:
    if "src.train" in message:
        return message
    return f"{message} Train the model with: python -m src.train"


def sanitize_validation_errors(exc: RequestValidationError) -> list[dict[str, Any]]:
    """Keep only location/type/message; never the submitted input or context.

    Pydantic includes the raw ``input`` value in its errors, which would echo
    SMS contents back to the client. This strips it.
    """
    details: list[dict[str, Any]] = []
    for error in exc.errors():
        details.append(
            {
                "loc": (
                    ["body", "<unknown-field>"]
                    if error.get("type") == "extra_forbidden"
                    else [str(part) for part in error.get("loc", ())]
                ),
                "msg": str(error.get("msg", "Invalid value")),
                "type": str(error.get("type", "value_error")),
            }
        )
    return details


from api.schemas import (  # noqa: E402,F401  (re-exported for compatibility)
    _ERROR_RESPONSES,
    MAX_BATCH,
    MAX_BATCH_CHARACTERS,
    AnalyzeResponse,
    BatchRequest,
    BatchResponse,
    ErrorBody,
    ErrorResponse,
    FeedbackRequest,
    FeedbackResponse,
    HealthResponse,
    Match,
    MessageText,
    PredictRequest,
    PredictResponse,
    ReadinessResponse,
    _reject_blank,
)

# ---------------------------------------------------------------------------
# Middleware: bounded streaming request bodies + security headers
# ---------------------------------------------------------------------------
app.add_middleware(RequestBodyLimitMiddleware)
app.add_middleware(PredictionRateLimitMiddleware)
app.add_middleware(WriteAdmissionMiddleware)
app.add_middleware(RequestBoundaryMiddleware)


# ---------------------------------------------------------------------------
# Exception handlers (stable error schema)
# ---------------------------------------------------------------------------
@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
    return _error_response(
        422,
        "validation_error",
        "Request validation failed. Check the request fields and try again.",
        sanitize_validation_errors(exc),
    )


@app.exception_handler(StarletteHTTPException)
async def http_exception_handler(request: Request, exc: StarletteHTTPException) -> JSONResponse:
    message = exc.detail if isinstance(exc.detail, str) and exc.detail else "Request failed."
    code = _HTTP_ERROR_CODES.get(exc.status_code, "http_error")
    return _error_response(exc.status_code, code, message, headers=exc.headers)


@app.exception_handler(ModelArtifactError)
@app.exception_handler(FileNotFoundError)
@app.exception_handler(TransformerModelError)
async def model_unavailable_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    request.scope["smsd.outcome"] = "model_unavailable"
    if SMSD_ENV == "production":
        logger.warning("Model unavailable (%s)", type(exc).__name__)
        message = "The model is temporarily unavailable. Contact the service operator or try again later."
    elif isinstance(exc, TransformerModelError):
        message = (
            "The optional transformer model is unavailable or could not process this request. "
            "Check the server's local model configuration."
        )
    else:
        message = _with_train_hint(str(exc).strip() or "The model artifact is unavailable.")
    return _error_response(503, "model_unavailable", message)


@app.exception_handler(RateLimiterUnavailable)
async def rate_limiter_unavailable_handler(request: Request, exc: RateLimiterUnavailable) -> JSONResponse:
    request.scope["smsd.outcome"] = "rate_limiter_unavailable"
    return _error_response(
        503,
        "rate_limiter_unavailable",
        "Request protection is temporarily unavailable. Retry later.",
        headers={"Retry-After": "30"},
    )


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    request.scope["smsd.outcome"] = "internal_error"
    # No traceback or message content in the response; log only the type/path.
    logger.error(
        "Unhandled API error on %s %s (%s)",
        request.method if request.method in {"GET", "HEAD", "POST", "DELETE", "PUT", "PATCH", "OPTIONS"} else "OTHER",
        _safe_log_path(request.url.path),
        type(exc).__name__,
    )
    return _error_response(
        500,
        "internal_error",
        "Internal server error. The request could not be completed.",
    )


# ---------------------------------------------------------------------------
# Routes (handlers live in api.routes; state above stays patchable here)
# ---------------------------------------------------------------------------
from api import routes as _routes  # noqa: E402

app.include_router(_routes.router)
app.include_router(_routes.router, prefix="/v1")
health = _routes.health
ready = _routes.ready
get_model_info = _routes.get_model_info
predict = _routes.predict
analyze = _routes.analyze
analyze_batch_endpoint = _routes.analyze_batch_endpoint
submit_feedback = _routes.submit_feedback
_append_feedback_report = _routes._append_feedback_report
get_distribution_metrics = _routes.get_distribution_metrics
get_operations_metrics = _routes.get_operations_metrics


_STATIC_ASSETS = {
    "app.js",
    "theme-init.js",
    "api-client.js",
    "i18n.js",
    "privacy-preview.js",
    "history-store.js",
    "connection-status.js",
    "result-format.js",
    "demo-examples.js",
    "shell-updates.js",
    "fonts/BricolageGrotesque-var-latin.woff2",
    "fonts/SourceSerif4-var-latin.woff2",
    "fonts/SourceSerif4-Italic-var-latin.woff2",
    "donate.js",
    "donate.css",
    "styles.css",
    "tokens.css",
    "icon.svg",
}


@app.api_route("/static/{asset_name:path}", methods=["GET", "HEAD"], include_in_schema=False)
def static_asset(asset_name: str, request: Request):
    """Serve the small, known UI bundle with consistent safe failure behavior."""
    if asset_name not in _STATIC_ASSETS:
        return _error_response(404, "not_found", "The requested resource was not found.")
    try:
        body = (WEB_DIR / asset_name).read_bytes()
    except OSError:
        logger.error("Bundled UI asset unavailable (%s)", asset_name)
        return _error_response(
            503,
            "ui_unavailable",
            "The bundled web interface is unavailable. Reinstall the project or run it from a complete checkout.",
        )
    media_type = {
        "app.js": "text/javascript",
        "theme-init.js": "text/javascript",
        "api-client.js": "text/javascript",
        "i18n.js": "text/javascript",
        "privacy-preview.js": "text/javascript",
        "history-store.js": "text/javascript",
        "connection-status.js": "text/javascript",
        "result-format.js": "text/javascript",
        "demo-examples.js": "text/javascript",
        "shell-updates.js": "text/javascript",
        "donate.js": "text/javascript",
        "donate.css": "text/css",
        "styles.css": "text/css",
        "tokens.css": "text/css",
        "fonts/BricolageGrotesque-var-latin.woff2": "font/woff2",
        "fonts/SourceSerif4-var-latin.woff2": "font/woff2",
        "fonts/SourceSerif4-Italic-var-latin.woff2": "font/woff2",
        "icon.svg": "image/svg+xml",
    }[asset_name]
    headers = {"Cache-Control": "no-cache", "Content-Length": str(len(body))}
    return Response(b"" if request.method == "HEAD" else body, media_type=media_type, headers=headers)


def _ui_asset_response(
    filename: str,
    *,
    media_type: str,
    headers: dict[str, str] | None = None,
) -> Response:
    """Read a small bundled UI entry asset and fail with a safe setup hint.

    Reading before constructing the response catches missing/unreadable package
    assets synchronously, instead of letting a streaming ``FileResponse`` fail
    after headers have started and become an opaque internal server error.
    """
    path = WEB_DIR / filename
    try:
        body = path.read_bytes()
    except OSError:
        logger.error("Bundled UI asset unavailable (%s)", filename)
        return _error_response(
            503,
            "ui_unavailable",
            "The bundled web interface is unavailable. Reinstall the project or run it from a complete checkout.",
        )
    response_headers = {"Cache-Control": "no-cache"}
    if headers:
        response_headers.update(headers)
    return Response(content=body, media_type=media_type, headers=response_headers)


@app.get("/", include_in_schema=False)
def index():
    """Serve the bundled single-page UI."""
    return _ui_asset_response("index.html", media_type="text/html")


@app.get("/manifest.webmanifest", include_in_schema=False)
def webmanifest():
    """PWA manifest (installable app shell)."""
    return _ui_asset_response("manifest.webmanifest", media_type="application/manifest+json")


@app.get("/sw.js", include_in_schema=False)
def service_worker():
    """Service worker for the offline static shell (never caches message data)."""
    return _ui_asset_response(
        "sw.js",
        media_type="text/javascript",
        headers={"Service-Worker-Allowed": "/"},
    )
