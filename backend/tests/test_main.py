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


def test_metrics_endpoint():
    """Verify Prometheus metrics endpoint /metrics is exposed."""
    response = client.get("/metrics")
    assert response.status_code == 200
    assert "http_request" in response.text or "process_" in response.text or "python_" in response.text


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
