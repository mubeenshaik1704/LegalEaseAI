"""
Offline unit tests for Phase 4 AI Summarization (Groq + Langfuse metadata tracing).

Mocks MongoDB, Groq Cloud API, and Langfuse so tests run quickly without real
API keys, network access, or transmitting any document text externally.
"""

from contextlib import contextmanager
from datetime import datetime, timezone
from types import SimpleNamespace
from bson import ObjectId
from fastapi.testclient import TestClient
import pytest

from main import app
from app.routes import documents as docs_route
from app.services import summarization_service
from tests.conftest import TEST_USER

client = TestClient(app)


class FakeCollection:
    def __init__(self, initial_docs=None):
        self.rows = list(initial_docs or [])

    def find_one(self, query, projection=None):
        oid = query.get("_id")
        for row in self.rows:
            if row["_id"] == oid:
                copy = dict(row)
                if projection:
                    for field, include in projection.items():
                        if not include:
                            copy.pop(field, None)
                return copy
        return None

    def update_one(self, query, update):
        oid = query.get("_id")
        for row in self.rows:
            if row["_id"] == oid:
                for key, value in update.get("$set", {}).items():
                    row[key] = value
                break


class FakeClient:
    def __init__(self):
        self.closed = False

    def close(self):
        self.closed = True


@pytest.fixture
def sample_doc_env(monkeypatch):
    oid = ObjectId()
    doc = {
        "_id": oid,
        "owner_id": TEST_USER["id"],
        "filename": "sample_lease.txt",
        "content_type": "text/plain",
        "size_bytes": 120,
        "characters": 120,
        "text": "This agreement requires Tenant to pay monthly rent by the 5th of every month. Late fee is 2%.",
        "uploaded_at": datetime.now(timezone.utc),
    }
    collection = FakeCollection([doc])
    fake_client = FakeClient()
    monkeypatch.setattr(
        docs_route,
        "get_documents_collection",
        lambda: (fake_client, collection),
    )
    return oid, doc, collection, fake_client


def test_summarize_requires_explicit_consent(sample_doc_env):
    oid, _, _, _ = sample_doc_env
    res = client.post(f"/api/documents/{oid}/summarize", json={"consent": False})
    assert res.status_code == 400
    assert "consent" in res.json()["detail"].lower()


def test_summarize_saves_result_and_updates_detail(monkeypatch, sample_doc_env):
    oid, _, collection, fake_client = sample_doc_env

    def fake_summarize_legal_text(*, document_id, filename, text):
        assert document_id == str(oid)
        assert filename == "sample_lease.txt"
        assert "monthly rent" in text
        return {
            "summary": "### 1. Plain-English Overview\nMonthly rent is due on the 5th.",
            "model": "openai/gpt-oss-20b",
            "truncated": False,
            "analyzed_characters": len(text),
            "traced": True,
            "trace_id": "trace-abc-123",
        }

    monkeypatch.setattr(docs_route, "summarize_legal_text", fake_summarize_legal_text)

    res = client.post(f"/api/documents/{oid}/summarize", json={"consent": True})
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "ok"
    assert data["model"] == "openai/gpt-oss-20b"
    assert data["traced"] is True
    assert data["trace_id"] == "trace-abc-123"
    assert data["disclaimer"] == "Legal information, not legal advice."
    assert fake_client.closed is True

    # Confirm saved summary is persisted in MongoDB record and returned by GET detail.
    assert collection.rows[0]["summary"].startswith("### 1. Plain-English Overview")
    detail_res = client.get(f"/api/documents/{oid}")
    assert detail_res.status_code == 200
    detail = detail_res.json()
    assert detail["summary"] == data["summary"]
    assert detail["summary_model"] == "openai/gpt-oss-20b"
    assert detail["summary_traced"] is True


def test_summarize_missing_groq_key_returns_503(monkeypatch, sample_doc_env):
    oid, _, _, _ = sample_doc_env
    monkeypatch.delenv("GROQ_API_KEY", raising=False)

    res = client.post(f"/api/documents/{oid}/summarize", json={"consent": True})
    assert res.status_code == 503
    assert "GROQ_API_KEY" in res.json()["detail"]


def test_langfuse_receives_metadata_only_not_raw_text(monkeypatch):
    secret_body = "CONFIDENTIAL_TENANT_SSN_CLAUSE_XYZ_999"
    captured = {}

    class FakeGeneration:
        def update(self, **kwargs):
            captured["update"] = kwargs

    class FakeLangfuse:
        @contextmanager
        def start_as_current_observation(self, **kwargs):
            captured["start"] = kwargs
            yield FakeGeneration()

        def get_current_trace_id(self):
            return "trace-meta-only"

        def flush(self):
            captured["flushed"] = True

    class FakeGroqCompletions:
        def create(self, **kwargs):
            return SimpleNamespace(
                choices=[
                    SimpleNamespace(
                        message=SimpleNamespace(content="Plain-English summary text.")
                    )
                ],
                usage=SimpleNamespace(
                    prompt_tokens=40,
                    completion_tokens=15,
                    total_tokens=55,
                ),
            )

    class FakeGroq:
        def __init__(self, api_key):
            self.chat = SimpleNamespace(completions=FakeGroqCompletions())

    monkeypatch.setenv("GROQ_API_KEY", "fake-key-for-unit-test")
    monkeypatch.setenv("GROQ_MODEL", "openai/gpt-oss-20b")
    monkeypatch.setattr(summarization_service, "Groq", FakeGroq)
    monkeypatch.setattr(summarization_service, "get_langfuse_client", lambda: FakeLangfuse())

    result = summarization_service.summarize_legal_text(
        document_id="doc-1",
        filename="private.txt",
        text=secret_body,
    )

    assert result["traced"] is True
    assert result["trace_id"] == "trace-meta-only"
    assert captured["flushed"] is True
    # Confirm raw document body was NEVER logged to Langfuse input or update!
    assert secret_body not in str(captured["start"])
    assert secret_body not in str(captured["update"])
    assert captured["update"]["usage_details"] == {
        "input": 40,
        "output": 15,
        "total": 55,
    }


def test_long_document_sets_truncated_flag(monkeypatch):
    long_text = "Clause text. " * 2000  # > 16,000 characters

    class FakeGroqCompletions:
        def create(self, **kwargs):
            return SimpleNamespace(
                choices=[
                    SimpleNamespace(
                        message=SimpleNamespace(content="Truncated summary.")
                    )
                ],
                usage=None,
            )

    class FakeGroq:
        def __init__(self, api_key):
            self.chat = SimpleNamespace(completions=FakeGroqCompletions())

    monkeypatch.setenv("GROQ_API_KEY", "fake-key-for-unit-test")
    monkeypatch.setattr(summarization_service, "Groq", FakeGroq)
    monkeypatch.setattr(summarization_service, "get_langfuse_client", lambda: None)

    result = summarization_service.summarize_legal_text(
        document_id="doc-long",
        filename="long.txt",
        text=long_text,
    )
    assert result["truncated"] is True
    assert result["analyzed_characters"] == summarization_service.MAX_SUMMARY_INPUT_CHARS
