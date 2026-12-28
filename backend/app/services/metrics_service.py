"""
Privacy-safe Prometheus & Grafana Cloud monitoring service for LegalEase AI.

Exposes `legalease_`-prefixed application and AI activity metrics using the
already-installed `prometheus_client` library.

Privacy guarantee:
- NEVER attaches document contents, filenames, emails, user IDs, document IDs,
  passwords, JWT/session tokens, API keys, or prompts as metric labels.
- Matched FastAPI route templates (e.g. `/api/documents/{document_id}`) are used
  instead of raw URLs to prevent both ID leakage and high cardinality.
- Protects GET /metrics with a constant-time Bearer token check compatible with
  Grafana Cloud's Metrics Endpoint integration (`METRICS_AUTH_TOKEN`).
"""

import hmac
import os
from pathlib import Path
import time
from fastapi import HTTPException, Header, Request
from prometheus_client import Counter, Histogram

_HTTP_DURATION_BUCKETS = (0.05, 0.1, 0.25, 0.5, 1.0, 2.0, 5.0, 10.0, 30.0, 60.0, 120.0)
_AI_DURATION_BUCKETS = (0.25, 0.5, 1.0, 2.0, 5.0, 10.0, 20.0, 30.0, 60.0, 120.0)

HTTP_REQUESTS_TOTAL = Counter(
    "legalease_http_requests_total",
    "Total HTTP requests handled by LegalEase AI backend.",
    ("method", "path", "status_code", "status_class"),
)

HTTP_REQUESTS_SUCCESS_TOTAL = Counter(
    "legalease_http_requests_success_total",
    "Total successful HTTP requests (2xx and 3xx).",
    ("method", "path"),
)

HTTP_REQUESTS_FAILED_TOTAL = Counter(
    "legalease_http_requests_failed_total",
    "Total failed HTTP requests (4xx and 5xx).",
    ("method", "path", "status_class"),
)

HTTP_REQUEST_DURATION_SECONDS = Histogram(
    "legalease_http_request_duration_seconds",
    "HTTP request duration in seconds for LegalEase AI backend.",
    ("method", "path"),
    buckets=_HTTP_DURATION_BUCKETS,
)

DOCUMENT_UPLOADS_TOTAL = Counter(
    "legalease_document_uploads_total",
    "Total document upload attempts grouped by status and file format bucket.",
    ("status", "file_type"),
)

DOCUMENT_ANALYSES_TOTAL = Counter(
    "legalease_document_analyses_total",
    "Total document analysis operations grouped by analysis type and status.",
    ("analysis_type", "status"),
)

SUMMARIZATIONS_TOTAL = Counter(
    "legalease_summarizations_total",
    "Total AI document summarization requests grouped by status.",
    ("status",),
)

LOGINS_SUCCESS_TOTAL = Counter(
    "legalease_logins_success_total",
    "Total successful user logins via /api/auth/login (no user/PII labels).",
)

AI_PROCESSING_FAILURES_TOTAL = Counter(
    "legalease_ai_processing_failures_total",
    "Total AI processing failures grouped by operation and error category.",
    ("operation", "error_type"),
)

AI_PROCESSING_DURATION_SECONDS = Histogram(
    "legalease_ai_processing_duration_seconds",
    "Duration of AI/RAG processing operations in seconds.",
    ("operation", "status"),
    buckets=_AI_DURATION_BUCKETS,
)

_IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".tif", ".tiff"}


def _classify_file_type(filename: str | None) -> str:
    """Map an extension to a safe low-cardinality bucket without logging the filename."""
    suffix = Path(filename or "").suffix.lower()
    if suffix == ".pdf":
        return "pdf"
    if suffix == ".docx":
        return "docx"
    if suffix == ".txt":
        return "txt"
    if suffix in _IMAGE_EXTS:
        return "image"
    return "other"


def record_document_upload(status: str, filename: str | None = None) -> None:
    DOCUMENT_UPLOADS_TOTAL.labels(
        status=status,
        file_type=_classify_file_type(filename),
    ).inc()


def record_document_analysis(analysis_type: str, status: str) -> None:
    DOCUMENT_ANALYSES_TOTAL.labels(
        analysis_type=analysis_type,
        status=status,
    ).inc()


def record_summarization(status: str) -> None:
    SUMMARIZATIONS_TOTAL.labels(status=status).inc()


def record_successful_login() -> None:
    """Increment cumulative successful-login counter (zero PII labels)."""
    LOGINS_SUCCESS_TOTAL.inc()


def record_ai_failure(operation: str, error_type: str) -> None:
    AI_PROCESSING_FAILURES_TOTAL.labels(
        operation=operation,
        error_type=error_type,
    ).inc()


def observe_ai_duration(operation: str, status: str, started_at: float) -> None:
    elapsed = max(0.0, time.perf_counter() - started_at)
    AI_PROCESSING_DURATION_SECONDS.labels(
        operation=operation,
        status=status,
    ).observe(elapsed)


def _get_route_template(request: Request) -> str:
    """Return matched FastAPI route template (no raw IDs/query params)."""
    route = request.scope.get("route")
    template = getattr(route, "path", None)
    if isinstance(template, str) and template:
        return template
    return "unmatched"


async def legalease_http_metrics_middleware(request: Request, call_next):
    """Record privacy-safe HTTP request counts, status classes, and durations."""
    if request.url.path == "/metrics":
        return await call_next(request)

    started_at = time.perf_counter()
    method = request.method.upper()
    status_code = 500
    try:
        response = await call_next(request)
        status_code = int(response.status_code)
        return response
    finally:
        elapsed = max(0.0, time.perf_counter() - started_at)
        path_template = _get_route_template(request)
        status_class = f"{status_code // 100}xx"

        HTTP_REQUESTS_TOTAL.labels(
            method=method,
            path=path_template,
            status_code=str(status_code),
            status_class=status_class,
        ).inc()
        HTTP_REQUEST_DURATION_SECONDS.labels(
            method=method,
            path=path_template,
        ).observe(elapsed)

        if 200 <= status_code < 400:
            HTTP_REQUESTS_SUCCESS_TOTAL.labels(
                method=method,
                path=path_template,
            ).inc()
        elif status_code >= 400:
            HTTP_REQUESTS_FAILED_TOTAL.labels(
                method=method,
                path=path_template,
                status_class=status_class,
            ).inc()


def verify_metrics_auth(authorization: str | None = Header(default=None)) -> None:
    """
    Protect GET /metrics with a constant-time Bearer token check compatible with
    Grafana Cloud Metrics Endpoint integration.

    - If METRICS_AUTH_TOKEN is configured: requires `Authorization: Bearer <token>`.
    - If METRICS_AUTH_TOKEN is missing:
      * Returns 503 fail-closed when running on Render (`RENDER=true`) or when
        `ENVIRONMENT=production` (or by default unless `METRICS_ALLOW_UNAUTHENTICATED=true`).
    """
    expected_token = os.getenv("METRICS_AUTH_TOKEN", "").strip()
    if not expected_token:
        allow_unauth = os.getenv("METRICS_ALLOW_UNAUTHENTICATED", "").strip().lower() == "true"
        is_prod = (
            os.getenv("RENDER", "").strip().lower() == "true"
            or os.getenv("ENVIRONMENT", "").strip().lower() == "production"
        )
        if allow_unauth and not is_prod:
            return
        raise HTTPException(
            status_code=503,
            detail="Metrics endpoint is disabled until METRICS_AUTH_TOKEN is configured.",
        )

    if not authorization:
        raise HTTPException(
            status_code=401,
            detail="Metrics authentication required.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    parts = authorization.strip().split(" ", 1)
    if len(parts) != 2 or parts[0].lower() != "bearer":
        raise HTTPException(
            status_code=401,
            detail="Invalid metrics authorization scheme. Use Bearer token.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    provided_token = parts[1].strip()
    if not provided_token or not hmac.compare_digest(provided_token, expected_token):
        raise HTTPException(
            status_code=401,
            detail="Invalid metrics token.",
            headers={"WWW-Authenticate": "Bearer"},
        )
