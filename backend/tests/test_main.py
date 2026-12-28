"""
Basic Phase 1 tests for LegalEase AI FastAPI backend.

These tests use FastAPI's TestClient and do NOT require real API keys
or network access to Groq, Langfuse, or MongoDB Atlas.
"""

from fastapi.testclient import TestClient
from main import app

client = TestClient(app)


def test_root_endpoint():
    """Verify GET / returns HTTP 200 with welcome message and disclaimer."""
    response = client.get("/")
    assert response.status_code == 200

    data = response.json()
    assert "LegalEase AI" in data["message"]
    assert data["disclaimer"] == "Legal information, not legal advice."


def test_health_endpoint_returns_boolean_config_only(monkeypatch):
    """
    Verify GET /health returns backend status and strictly boolean flags
    when environment variables are empty (no real keys needed).
    """
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.delenv("LANGFUSE_PUBLIC_KEY", raising=False)
    monkeypatch.delenv("LANGFUSE_SECRET_KEY", raising=False)
    monkeypatch.delenv("MONGODB_URI", raising=False)

    response = client.get("/health")
    assert response.status_code == 200

    data = response.json()
    assert data["status"] == "ok"

    config = data["configuration"]
    assert config["groq_configured"] is False
    assert config["langfuse_configured"] is False
    assert config["mongodb_uri_configured"] is False


def test_health_endpoint_masks_secrets(monkeypatch):
    """Verify GET /health never exposes secret values when env vars are set."""
    fake_groq = "test_fake_groq_secret_value"
    fake_lf_pub = "test_fake_lf_pub"
    fake_lf_sec = "test_fake_lf_sec"
    fake_mongo = "mongodb+srv://fake_user:fake_pass@example.invalid/db"

    monkeypatch.setenv("GROQ_API_KEY", fake_groq)
    monkeypatch.setenv("LANGFUSE_PUBLIC_KEY", fake_lf_pub)
    monkeypatch.setenv("LANGFUSE_SECRET_KEY", fake_lf_sec)
    monkeypatch.setenv("MONGODB_URI", fake_mongo)

    response = client.get("/health")
    assert response.status_code == 200

    body_text = response.text
    for secret in (fake_groq, fake_lf_pub, fake_lf_sec, fake_mongo):
        assert secret not in body_text

    config = response.json()["configuration"]
    assert config["groq_configured"] is True
    assert config["langfuse_configured"] is True
    assert config["mongodb_uri_configured"] is True


def test_metrics_endpoint_requires_bearer_token_and_exposes_legalease_metrics(monkeypatch):
    """Verify /metrics is fail-closed when unset, rejects bad tokens, and exposes legalease_* metrics."""
    # 1. Fail-closed (503) when METRICS_AUTH_TOKEN is missing
    monkeypatch.delenv("METRICS_AUTH_TOKEN", raising=False)
    monkeypatch.delenv("METRICS_ALLOW_UNAUTHENTICATED", raising=False)
    unconfigured = client.get("/metrics")
    assert unconfigured.status_code == 503

    # 2. Configure secret token -> missing or invalid Bearer token rejected (401)
    token = "test_metrics_scrape_token_12345"
    monkeypatch.setenv("METRICS_AUTH_TOKEN", token)
    assert client.get("/metrics").status_code == 401
    assert client.get("/metrics", headers={"Authorization": "Bearer wrong-token"}).status_code == 401
    assert client.get("/metrics", headers={"Authorization": f"Basic {token}"}).status_code == 401

    # Generate one normal request so HTTP counters populate
    assert client.get("/health").status_code == 200

    # 3. Valid Bearer token succeeds and exposes legalease_* metrics without leaking the token
    ok = client.get("/metrics", headers={"Authorization": f"Bearer {token}"})
    assert ok.status_code == 200
    assert token not in ok.text
    for metric_name in (
        "legalease_http_requests_total",
        "legalease_http_request_duration_seconds",
        "legalease_http_requests_success_total",
        "legalease_http_requests_failed_total",
        "legalease_document_uploads_total",
        "legalease_document_analyses_total",
        "legalease_summarizations_total",
        "legalease_ai_processing_failures_total",
        "legalease_logins_success_total",
        "legalease_http_requests_in_progress",
        "legalease_app_health_status",
        "legalease_application_errors_total",
        "legalease_assistant_requests_total",
        "legalease_auth_requests_total",
        "legalease_system_memory_usage_percent",
        "legalease_system_disk_usage_percent",
        "legalease_process_memory_rss_bytes",
    ):
        assert metric_name in ok.text


def test_structured_logging_redacts_sensitive_fields():
    """Ensure structured JSON logging strips passwords, tokens, emails, and doc text."""
    import logging
    from app.utils.logging_config import _JsonLogFormatter

    formatter = _JsonLogFormatter()
    record = logging.LogRecord(
        name="legalease_ai",
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg="security_check_event",
        args=(),
        exc_info=None,
    )
    record.structured_fields = {
        "method": "POST",
        "path": "/api/auth/login",
        "status_code": 200,
        "password": "SuperSecretPassword!",
        "email": "private@example.com",
        "token": "raw-session-token",
        "document_text": "Confidential NDA contents",
    }
    out = formatter.format(record)
    assert "security_check_event" in out
    assert "/api/auth/login" in out
    for secret in ("SuperSecretPassword!", "private@example.com", "raw-session-token", "Confidential NDA contents"):
        assert secret not in out


def test_metrics_endpoint_local_unauth_opt_in_blocked_on_render(monkeypatch):
    """Allow local opt-in only when NOT running on Render/production."""
    monkeypatch.delenv("METRICS_AUTH_TOKEN", raising=False)
    monkeypatch.setenv("METRICS_ALLOW_UNAUTHENTICATED", "true")
    monkeypatch.delenv("RENDER", raising=False)
    monkeypatch.setenv("ENVIRONMENT", "development")
    assert client.get("/metrics").status_code == 200

    monkeypatch.setenv("RENDER", "true")
    assert client.get("/metrics").status_code == 503


def test_env_alias_compatibility(monkeypatch):
    """Verify both primary and existing alias env var names are supported."""
    from main import get_langfuse_host, get_mongodb_database

    monkeypatch.delenv("LANGFUSE_HOST", raising=False)
    monkeypatch.delenv("MONGODB_DATABASE", raising=False)
    monkeypatch.setenv("LANGFUSE_BASE_URL", "https://example-langfuse.invalid")
    monkeypatch.setenv("MONGODB_DB", "legalease_alias_db")

    assert get_langfuse_host() == "https://example-langfuse.invalid"
    assert get_mongodb_database() == "legalease_alias_db"

    response = client.get("/health")
    assert response.status_code == 200
    config = response.json()["configuration"]
    assert config["langfuse_url_configured"] is True
    assert config["mongodb_database_configured"] is True

    monkeypatch.setenv("LANGFUSE_HOST", "https://primary-langfuse.invalid")
    monkeypatch.setenv("MONGODB_DATABASE", "legalease_primary_db")
    assert get_langfuse_host() == "https://primary-langfuse.invalid"
    assert get_mongodb_database() == "legalease_primary_db"
