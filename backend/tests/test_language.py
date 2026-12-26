"""
Offline unit tests for Phase 6 Regional Language Explanations (including Telugu).

Mocks MongoDB, Groq Cloud API, and Langfuse so tests run fast without real
API keys, network access, or transmitting document text externally.
"""

from contextlib import contextmanager
from datetime import datetime, timezone
from types import SimpleNamespace
from bson import ObjectId
from fastapi.testclient import TestClient
import pytest

from main import app
from app.routes import documents as docs_route
from app.services import language_service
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
def lang_doc_env(monkeypatch):
    oid = ObjectId()
    doc = {
        "_id": oid,
        "owner_id": TEST_USER["id"],
        "filename": "rental_notice.txt",
        "content_type": "text/plain",
        "size_bytes": 110,
        "characters": 110,
        "text": "Tenant must pay Rs. 12,000 monthly rent by the 5th day of each month.",
        "summary": "Monthly rent of Rs. 12,000 is due by the 5th.",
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


def test_explain_requires_explicit_consent(lang_doc_env):
    oid, _, _, _ = lang_doc_env
    res = client.post(
        f"/api/documents/{oid}/explain",
        json={"language": "Telugu", "consent": False},
    )
    assert res.status_code == 400
    assert "consent" in res.json()["detail"].lower()


def test_explain_rejects_unsupported_language(lang_doc_env):
    oid, _, _, _ = lang_doc_env
    res = client.post(
        f"/api/documents/{oid}/explain",
        json={"language": "Klingon", "consent": True},
    )
    assert res.status_code == 400
    assert "Telugu" in res.json()["detail"]


def test_explain_rejects_invalid_source(lang_doc_env):
    oid, _, _, _ = lang_doc_env
    res = client.post(
        f"/api/documents/{oid}/explain",
        json={"language": "Telugu", "source": "invalid", "consent": True},
    )
    assert res.status_code == 400


def test_explain_telugu_saves_replaces_and_returns_in_detail(monkeypatch, lang_doc_env):
    oid, _, collection, fake_client = lang_doc_env

    calls = []

    def fake_explain(*, document_id, filename, text, language, source_used):
        calls.append((document_id, filename, language, source_used))
        return {
            "language": "Telugu",
            "native_name": "తెలుగు",
            "explanation": "ఈ ఒప్పందం ప్రకారం ప్రతి నెలా 5వ తేదీలోపు రూ. 12,000 అద్దె చెల్లించాలి.",
            "source_used": source_used,
            "model": "openai/gpt-oss-20b",
            "truncated": False,
            "analyzed_characters": len(text),
            "traced": True,
            "trace_id": "lang-trace-1",
        }

    monkeypatch.setattr(docs_route, "explain_text_in_language", fake_explain)

    # First call with source=auto prefers the saved summary.
    res1 = client.post(
        f"/api/documents/{oid}/explain",
        json={"language": "telugu", "source": "auto", "consent": True},
    )
    assert res1.status_code == 200
    data1 = res1.json()
    assert data1["language"] == "Telugu"
    assert data1["native_name"] == "తెలుగు"
    assert data1["source_used"] == "summary"
    assert data1["traced"] is True
    assert data1["disclaimer"] == "Legal information, not legal advice."
    assert fake_client.closed is True

    # Calling Telugu again with source=document replaces the previous Telugu entry (no duplicates).
    res2 = client.post(
        f"/api/documents/{oid}/explain",
        json={"language": "Telugu", "source": "document", "consent": True},
    )
    assert res2.status_code == 200
    assert res2.json()["source_used"] == "document"
    assert len(collection.rows[0]["language_explanations"]) == 1

    # Detail endpoint exposes saved regional language explanation.
    detail_res = client.get(f"/api/documents/{oid}")
    assert detail_res.status_code == 200
    explanations = detail_res.json()["language_explanations"]
    assert len(explanations) == 1
    assert explanations[0]["language"] == "Telugu"
    assert explanations[0]["source_used"] == "document"


def test_explain_summary_source_requires_existing_summary(monkeypatch):
    oid = ObjectId()
    doc = {
        "_id": oid,
        "owner_id": TEST_USER["id"],
        "filename": "unsummarized.txt",
        "text": "Sample text without summary.",
    }
    collection = FakeCollection([doc])
    monkeypatch.setattr(
        docs_route,
        "get_documents_collection",
        lambda: (FakeClient(), collection),
    )

    res = client.post(
        f"/api/documents/{oid}/explain",
        json={"language": "Telugu", "source": "summary", "consent": True},
    )
    assert res.status_code == 400
    assert "summary" in res.json()["detail"].lower()


def test_langfuse_metadata_only_for_regional_explanation(monkeypatch):
    secret_text = "CONFIDENTIAL_REGIONAL_CLAUSE_777"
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
            return "lang-meta-trace"

        def flush(self):
            captured["flushed"] = True

    class FakeGroqCompletions:
        def create(self, **kwargs):
            return SimpleNamespace(
                choices=[
                    SimpleNamespace(
                        message=SimpleNamespace(content="సరళమైన తెలుగు వివరణ.")
                    )
                ],
                usage=SimpleNamespace(
                    prompt_tokens=30,
                    completion_tokens=20,
                    total_tokens=50,
                ),
            )

    class FakeGroq:
        def __init__(self, api_key):
            self.chat = SimpleNamespace(completions=FakeGroqCompletions())

    monkeypatch.setenv("GROQ_API_KEY", "fake-key")
    monkeypatch.setattr(language_service, "Groq", FakeGroq)
    monkeypatch.setattr(language_service, "get_langfuse_client", lambda: FakeLangfuse())

    result = language_service.explain_text_in_language(
        document_id="doc-lang-1",
        filename="secret.txt",
        text=secret_text,
        language="Telugu",
        source_used="document",
    )

    assert result["traced"] is True
    assert result["language"] == "Telugu"
    assert captured["flushed"] is True
    assert secret_text not in str(captured["start"])
    assert secret_text not in str(captured["update"])
