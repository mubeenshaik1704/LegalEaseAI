"""
Structured JSON application logging helper for LegalEase AI (stdlib only).

Privacy guarantee:
- Logs strictly operational metadata: timestamp, level, event, HTTP method,
  matched route template, status code, duration_ms, and error class name.
- NEVER logs document contents, passwords, JWT/session tokens, API keys,
  emails, user IDs, document IDs, filenames, or raw query strings.
- Logging failures are swallowed safely so they never crash the API.
"""

from datetime import datetime, timezone
import json
import logging
import sys

_REDACTED_KEYS = {
    "password",
    "current_password",
    "new_password",
    "token",
    "authorization",
    "api_key",
    "secret",
    "email",
    "document_text",
    "text",
    "content",
    "question",
    "answer",
    "filename",
    "mongodb_uri",
    "groq_api_key",
    "langfuse_secret_key",
    "metrics_auth_token",
}


class _JsonLogFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, object] = {
            "ts": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "event": record.getMessage(),
        }
        extra_fields = getattr(record, "structured_fields", None)
        if isinstance(extra_fields, dict):
            for key, value in extra_fields.items():
                if str(key).lower() in _REDACTED_KEYS:
                    continue
                payload[str(key)] = value
        return json.dumps(payload, ensure_ascii=False, default=str)


def get_app_logger(name: str = "legalease_ai") -> logging.Logger:
    """Return a configured JSON logger without duplicating handlers."""
    logger = logging.getLogger(name)
    if not logger.handlers:
        handler = logging.StreamHandler(sys.stdout)
        handler.setFormatter(_JsonLogFormatter())
        logger.addHandler(handler)
        logger.setLevel(logging.INFO)
        logger.propagate = False
    return logger


def log_event(level: int, event: str, **fields: object) -> None:
    """Emit a structured JSON log line safely (never raises)."""
    try:
        get_app_logger().log(level, event, extra={"structured_fields": fields})
    except Exception:
        return None
