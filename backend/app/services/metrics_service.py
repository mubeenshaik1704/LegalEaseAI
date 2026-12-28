"""
Privacy-safe Prometheus & Grafana Cloud monitoring service for LegalEase AI.

Reuses the already-installed `prometheus_client` library and Python stdlib
(zero additional third-party exporters required). Works on both Windows and
Linux (Render).

Privacy guarantee:
- NEVER attaches document contents, filenames, emails, user IDs, document IDs,
  passwords, JWT/session tokens, API keys, or prompts as metric labels.
- Matched FastAPI route templates (e.g. `/api/documents/{document_id}`) are used
  instead of raw URLs to prevent both ID leakage and high cardinality.
- Protects GET /metrics with a constant-time Bearer token check compatible with
  Grafana Cloud's Metrics Endpoint integration (`METRICS_AUTH_TOKEN`).
"""

import ctypes
import hmac
import logging
import os
from pathlib import Path
import shutil
import sys
import time
from fastapi import HTTPException, Header, Request
from prometheus_client import Counter, Gauge, Histogram

from app.utils.logging_config import log_event

_HTTP_DURATION_BUCKETS = (0.05, 0.1, 0.25, 0.5, 1.0, 2.0, 5.0, 10.0, 30.0, 60.0, 120.0)
_AI_DURATION_BUCKETS = (0.25, 0.5, 1.0, 2.0, 5.0, 10.0, 20.0, 30.0, 60.0, 120.0)

# --- HTTP request metrics (existing names preserved) ---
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

HTTP_REQUESTS_IN_PROGRESS = Gauge(
    "legalease_http_requests_in_progress",
    "Number of HTTP requests currently being processed.",
)

# --- Application health & error metrics ---
APP_HEALTH_STATUS = Gauge(
    "legalease_app_health_status",
    "Application health status (1 = healthy, 0 = unhealthy).",
)
APP_HEALTH_STATUS.set(1)

APPLICATION_ERRORS_TOTAL = Counter(
    "legalease_application_errors_total",
    "Total application errors and unhandled exceptions (no PII).",
    ("status_class", "error_type"),
)

# --- Domain activity metrics (existing names preserved) ---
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

AUTH_REQUESTS_TOTAL = Counter(
    "legalease_auth_requests_total",
    "Total authentication and registration requests grouped by action and status.",
    ("action", "status"),
)

ASSISTANT_REQUESTS_TOTAL = Counter(
    "legalease_assistant_requests_total",
    "Total legal assistant and AI API requests grouped by operation and status.",
    ("operation", "status"),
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

# --- Cross-platform System & Process metrics (stdlib only) ---
SYSTEM_CPU_USAGE_PERCENT = Gauge(
    "legalease_system_cpu_usage_percent",
    "Estimated system CPU utilization percentage (0-100).",
)

SYSTEM_MEMORY_USAGE_PERCENT = Gauge(
    "legalease_system_memory_usage_percent",
    "System memory utilization percentage (0-100).",
)

SYSTEM_MEMORY_USED_BYTES = Gauge(
    "legalease_system_memory_used_bytes",
    "System memory currently in use (bytes).",
)

SYSTEM_MEMORY_TOTAL_BYTES = Gauge(
    "legalease_system_memory_total_bytes",
    "Total system physical memory (bytes).",
)

SYSTEM_DISK_USAGE_PERCENT = Gauge(
    "legalease_system_disk_usage_percent",
    "Disk usage percentage for the backend filesystem (0-100).",
)

SYSTEM_DISK_USED_BYTES = Gauge(
    "legalease_system_disk_used_bytes",
    "Disk space used on the backend filesystem (bytes).",
)

SYSTEM_DISK_TOTAL_BYTES = Gauge(
    "legalease_system_disk_total_bytes",
    "Total disk capacity on the backend filesystem (bytes).",
)

PROCESS_MEMORY_RSS_BYTES = Gauge(
    "legalease_process_memory_rss_bytes",
    "Resident set size (working set) memory used by the Python backend process (bytes).",
)

_IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".tif", ".tiff"}
_prev_cpu_sample: tuple[int, int] | None = None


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


def _read_cpu_times() -> tuple[int, int] | None:
    """Return (idle_time, total_time) using stdlib on Windows or /proc/stat on Linux."""
    if sys.platform == "win32":
        class _FILETIME(ctypes.Structure):
            _fields_ = [("dwLowDateTime", ctypes.c_uint32), ("dwHighDateTime", ctypes.c_uint32)]

        idle, kernel, user = _FILETIME(), _FILETIME(), _FILETIME()
        if ctypes.windll.kernel32.GetSystemTimes(
            ctypes.byref(idle), ctypes.byref(kernel), ctypes.byref(user)
        ):
            idle_val = (idle.dwHighDateTime << 32) | idle.dwLowDateTime
            kernel_val = (kernel.dwHighDateTime << 32) | kernel.dwLowDateTime
            user_val = (user.dwHighDateTime << 32) | user.dwLowDateTime
            return idle_val, kernel_val + user_val
        return None

    proc_stat = Path("/proc/stat")
    if proc_stat.is_file():
        first_line = proc_stat.read_text(encoding="utf-8").splitlines()[0]
        parts = first_line.split()
        if parts and parts[0] == "cpu" and len(parts) >= 5:
            values = [int(v) for v in parts[1:]]
            idle_val = values[3] + (values[4] if len(values) > 4 else 0)
            return idle_val, sum(values)
    return None


def _read_memory_stats() -> tuple[int, int, float] | None:
    """Return (used_bytes, total_bytes, percent) using stdlib on Windows or /proc/meminfo."""
    if sys.platform == "win32":
        class _MEMORYSTATUSEX(ctypes.Structure):
            _fields_ = [
                ("dwLength", ctypes.c_uint32),
                ("dwMemoryLoad", ctypes.c_uint32),
                ("ullTotalPhys", ctypes.c_uint64),
                ("ullAvailPhys", ctypes.c_uint64),
                ("ullTotalPageFile", ctypes.c_uint64),
                ("ullAvailPageFile", ctypes.c_uint64),
                ("ullTotalVirtual", ctypes.c_uint64),
                ("ullAvailVirtual", ctypes.c_uint64),
                ("sullAvailExtendedVirtual", ctypes.c_uint64),
            ]

        mem = _MEMORYSTATUSEX()
        mem.dwLength = ctypes.sizeof(_MEMORYSTATUSEX)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(mem)) and mem.ullTotalPhys > 0:
            used = int(mem.ullTotalPhys - mem.ullAvailPhys)
            total = int(mem.ullTotalPhys)
            return used, total, round((used / total) * 100.0, 2)
        return None

    meminfo = Path("/proc/meminfo")
    if meminfo.is_file():
        info: dict[str, int] = {}
        for line in meminfo.read_text(encoding="utf-8").splitlines():
            if ":" in line:
                key, rest = line.split(":", 1)
                num_str = rest.strip().split()[0]
                if num_str.isdigit():
                    info[key.strip()] = int(num_str) * 1024
        total = info.get("MemTotal", 0)
        available = info.get("MemAvailable", info.get("MemFree", 0))
        if total > 0:
            used = max(0, total - available)
            return used, total, round((used / total) * 100.0, 2)
    return None


def _read_process_rss_bytes() -> int | None:
    """Return Python process resident/working-set memory in bytes."""
    if sys.platform == "win32":
        from ctypes import wintypes

        class _PROCESS_MEMORY_COUNTERS(ctypes.Structure):
            _fields_ = [
                ("cb", wintypes.DWORD),
                ("PageFaultCount", wintypes.DWORD),
                ("PeakWorkingSetSize", ctypes.c_size_t),
                ("WorkingSetSize", ctypes.c_size_t),
                ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
                ("QuotaPagedPoolUsage", ctypes.c_size_t),
                ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
                ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                ("PagefileUsage", ctypes.c_size_t),
                ("PeakPagefileUsage", ctypes.c_size_t),
            ]

        kernel32 = ctypes.windll.kernel32
        psapi = ctypes.windll.psapi
        kernel32.GetCurrentProcess.restype = wintypes.HANDLE
        psapi.GetProcessMemoryInfo.argtypes = [
            wintypes.HANDLE,
            ctypes.POINTER(_PROCESS_MEMORY_COUNTERS),
            wintypes.DWORD,
        ]
        psapi.GetProcessMemoryInfo.restype = wintypes.BOOL

        counters = _PROCESS_MEMORY_COUNTERS()
        counters.cb = ctypes.sizeof(_PROCESS_MEMORY_COUNTERS)
        handle = kernel32.GetCurrentProcess()
        if psapi.GetProcessMemoryInfo(handle, ctypes.byref(counters), counters.cb):
            return int(counters.WorkingSetSize)
        return None

    status_file = Path("/proc/self/status")
    if status_file.is_file():
        for line in status_file.read_text(encoding="utf-8").splitlines():
            if line.startswith("VmRSS:"):
                parts = line.split()
                if len(parts) >= 2 and parts[1].isdigit():
                    return int(parts[1]) * 1024
    return None


def collect_system_metrics() -> None:
    """Refresh CPU, memory, disk, and process RSS gauges safely (never raises)."""
    global _prev_cpu_sample
    try:
        sample = _read_cpu_times()
        if sample is not None:
            idle_now, total_now = sample
            if _prev_cpu_sample is not None:
                idle_prev, total_prev = _prev_cpu_sample
                delta_total = total_now - total_prev
                delta_idle = idle_now - idle_prev
                if delta_total > 0:
                    cpu_pct = max(0.0, min(100.0, (1.0 - (delta_idle / delta_total)) * 100.0))
                    SYSTEM_CPU_USAGE_PERCENT.set(round(cpu_pct, 2))
            _prev_cpu_sample = sample
    except Exception:
        pass

    try:
        mem_stats = _read_memory_stats()
        if mem_stats is not None:
            used, total, pct = mem_stats
            SYSTEM_MEMORY_USED_BYTES.set(used)
            SYSTEM_MEMORY_TOTAL_BYTES.set(total)
            SYSTEM_MEMORY_USAGE_PERCENT.set(pct)
    except Exception:
        pass

    try:
        disk = shutil.disk_usage(Path(__file__).resolve().parents[2])
        if disk.total > 0:
            SYSTEM_DISK_TOTAL_BYTES.set(int(disk.total))
            SYSTEM_DISK_USED_BYTES.set(int(disk.used))
            SYSTEM_DISK_USAGE_PERCENT.set(round((disk.used / disk.total) * 100.0, 2))
    except Exception:
        pass

    try:
        rss = _read_process_rss_bytes()
        if rss is not None:
            PROCESS_MEMORY_RSS_BYTES.set(rss)
    except Exception:
        pass


def set_health_status(is_healthy: bool) -> None:
    try:
        APP_HEALTH_STATUS.set(1 if is_healthy else 0)
    except Exception:
        return None


def record_document_upload(status: str, filename: str | None = None) -> None:
    try:
        DOCUMENT_UPLOADS_TOTAL.labels(
            status=status,
            file_type=_classify_file_type(filename),
        ).inc()
    except Exception:
        return None


def record_document_analysis(analysis_type: str, status: str) -> None:
    try:
        DOCUMENT_ANALYSES_TOTAL.labels(
            analysis_type=analysis_type,
            status=status,
        ).inc()
    except Exception:
        return None


def record_summarization(status: str) -> None:
    try:
        SUMMARIZATIONS_TOTAL.labels(status=status).inc()
    except Exception:
        return None


def record_successful_login() -> None:
    """Increment cumulative successful-login counter (zero PII labels)."""
    try:
        LOGINS_SUCCESS_TOTAL.inc()
    except Exception:
        return None


def record_auth_request(action: str, status: str) -> None:
    try:
        AUTH_REQUESTS_TOTAL.labels(action=action, status=status).inc()
    except Exception:
        return None


def record_assistant_request(operation: str, status: str) -> None:
    try:
        ASSISTANT_REQUESTS_TOTAL.labels(operation=operation, status=status).inc()
    except Exception:
        return None


def record_ai_failure(operation: str, error_type: str) -> None:
    try:
        AI_PROCESSING_FAILURES_TOTAL.labels(
            operation=operation,
            error_type=error_type,
        ).inc()
        ASSISTANT_REQUESTS_TOTAL.labels(operation=operation, status="error").inc()
    except Exception:
        return None


def observe_ai_duration(operation: str, status: str, started_at: float) -> None:
    try:
        elapsed = max(0.0, time.perf_counter() - started_at)
        AI_PROCESSING_DURATION_SECONDS.labels(
            operation=operation,
            status=status,
        ).observe(elapsed)
        if status == "success":
            ASSISTANT_REQUESTS_TOTAL.labels(operation=operation, status="success").inc()
    except Exception:
        return None


def _get_route_template(request: Request) -> str:
    """Return matched FastAPI route template (no raw IDs/query params)."""
    route = request.scope.get("route")
    template = getattr(route, "path", None)
    if isinstance(template, str) and template:
        return template
    return "unmatched"


async def legalease_http_metrics_middleware(request: Request, call_next):
    """Record privacy-safe HTTP request counts, in-progress gauge, durations, and logs."""
    if request.url.path == "/metrics":
        return await call_next(request)

    started_at = time.perf_counter()
    method = request.method.upper()
    status_code = 500
    exc_name: str | None = None

    try:
        HTTP_REQUESTS_IN_PROGRESS.inc()
    except Exception:
        pass

    try:
        response = await call_next(request)
        status_code = int(response.status_code)
        return response
    except Exception as exc:
        exc_name = type(exc).__name__
        raise
    finally:
        elapsed = max(0.0, time.perf_counter() - started_at)
        path_template = _get_route_template(request)
        status_class = f"{status_code // 100}xx"

        try:
            HTTP_REQUESTS_IN_PROGRESS.dec()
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
                APPLICATION_ERRORS_TOTAL.labels(
                    status_class=status_class,
                    error_type=exc_name or f"http_{status_code}",
                ).inc()
        except Exception:
            pass

        if status_code >= 500 or exc_name is not None:
            log_event(
                logging.ERROR,
                "http_request_error",
                method=method,
                path=path_template,
                status_code=status_code,
                duration_ms=round(elapsed * 1000, 2),
                error_type=exc_name or f"http_{status_code}",
            )
        elif status_code >= 400:
            log_event(
                logging.WARNING,
                "http_request_client_error",
                method=method,
                path=path_template,
                status_code=status_code,
                duration_ms=round(elapsed * 1000, 2),
            )
        else:
            log_event(
                logging.INFO,
                "http_request_completed",
                method=method,
                path=path_template,
                status_code=status_code,
                duration_ms=round(elapsed * 1000, 2),
            )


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
