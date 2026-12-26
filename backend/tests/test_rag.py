"""
Offline unit tests for Phase 5 RAG Indexing & Cited Q&A.

Uses real FAISS (faiss-cpu IndexFlatIP) with a tiny deterministic embedding
function so tests verify actual chunking, vector persistence, similarity search,
history persistence, consent enforcement, and privacy-safe Langfuse tracing
WITHOUT downloading all-MiniLM-L6-v2 or calling external APIs.
"""

from contextlib import contextmanager
from datetime import datetime, timezone
from types import SimpleNamespace
from bson import ObjectId
from fastapi.testclient import TestClient
import faiss
import numpy as np
import pytest

from main import app
from app.routes import documents as docs_route
from app.services import document_service, rag_service
from tests.conftest import TEST_USER

client = TestClient(app)


def _fake_encode(texts: list[str]) -> np.ndarray:
    """Deterministic 4-D normalized keyword embeddings for offline FAISS testing."""
    vecs = []
    for text in texts:
        t = text.lower()
        v = np.array(
            [
                1.0 if "rent" in t else 0.05,
                1.0 if "deposit" in t else 0.05,
                1.0 if "notice" in t or "terminate" in t else 0.05,
                1.0 if "late" in t or "penalty" in t else 0.05,
            ],
            dtype=np.float32,
        )
        vecs.append(v)
    arr = np.asarray(vecs, dtype=np.float32)
    faiss.normalize_L2(arr)
    return arr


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
                for key, value in update.get("$push", {}).items():
                    row.setdefault(key, []).append(value)
                break

    def delete_one(self, query):
        oid = query.get("_id")
        self.rows = [row for row in self.rows if row["_id"] != oid]


class FakeClient:
    def __init__(self):
        self.closed = False

    def close(self):
        self.closed = True


@pytest.fixture
def rag_env(monkeypatch, tmp_path):
    oid = ObjectId()
    doc_text = (
        "Monthly Rent Clause: Tenant must pay Rs. 12,000 rent on the 5th of each month.\n\n"
        "Security Deposit Clause: Deposit is Rs. 24,000 refundable within 30 days after exit.\n\n"
        "Notice Clause: Either party must give 30 days written notice before terminating.\n\n"
        "Late Penalty Clause: A late fee of Rs. 500 applies after the 10th."
    )
    doc = {
        "_id": oid,
        "owner_id": TEST_USER["id"],
        "filename": "rental_terms.txt",
        "stored_filename": "fake.txt",
        "content_type": "text/plain",
        "size_bytes": len(doc_text),
        "characters": len(doc_text),
        "text": doc_text,
        "uploaded_at": datetime.now(timezone.utc),
    }
    collection = FakeCollection([doc])
    fake_client = FakeClient()

    index_dir = (tmp_path / "indexes").resolve()
    monkeypatch.setattr(document_service, "UPLOAD_DIR", tmp_path.resolve())
    monkeypatch.setattr(rag_service, "INDEX_DIR", index_dir)
    monkeypatch.setattr(rag_service, "encode_texts", _fake_encode)
    monkeypatch.setattr(
        docs_route,
        "get_documents_collection",
        lambda: (fake_client, collection),
    )
    return oid, collection, index_dir, tmp_path


def test_chunk_text_splits_with_overlap():
    sample = ("Paragraph sentence number one about legal obligations. " * 40).strip()
    chunks = rag_service.chunk_text(sample, chunk_size=300, overlap=60)
    assert len(chunks) >= 3
    assert chunks[0]["chunk_id"] == 1
    assert chunks[1]["start_char"] < chunks[0]["end_char"]


def test_index_ask_citations_history_and_cleanup(monkeypatch, rag_env):
    oid, collection, index_dir, _ = rag_env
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
            return "rag-trace-123"

        def flush(self):
            captured["flushed"] = True

    class FakeGroqCompletions:
        def create(self, **kwargs):
            captured["messages"] = kwargs["messages"]
            return SimpleNamespace(
                choices=[
                    SimpleNamespace(
                        message=SimpleNamespace(
                            content="The security deposit is Rs. 24,000 [Chunk 1]. Legal information, not legal advice."
                        )
                    )
                ],
                usage=SimpleNamespace(
                    prompt_tokens=60,
                    completion_tokens=20,
                    total_tokens=80,
                ),
            )

    class FakeGroq:
        def __init__(self, api_key):
            self.chat = SimpleNamespace(completions=FakeGroqCompletions())

    monkeypatch.setenv("GROQ_API_KEY", "fake-groq-key")
    monkeypatch.setattr(rag_service, "Groq", FakeGroq)
    monkeypatch.setattr(rag_service, "get_langfuse_client", lambda: FakeLangfuse())

    # Asking before indexing returns 400.
    pre_ask = client.post(
        f"/api/documents/{oid}/ask",
        json={"question": "What is the security deposit?", "consent": True},
    )
    assert pre_ask.status_code == 400
    assert "indexed" in pre_ask.json()["detail"].lower()

    # Build local FAISS index.
    idx_res = client.post(f"/api/documents/{oid}/index")
    assert idx_res.status_code == 200
    idx_data = idx_res.json()
    assert idx_data["embedding_model"] == "sentence-transformers/all-MiniLM-L6-v2"
    assert idx_data["embedding_dim"] == 4
    assert idx_data["chunk_count"] >= 1
    assert (index_dir / f"{oid}.faiss").is_file()
    assert (index_dir / f"{oid}.chunks.json").is_file()

    # Consent enforcement.
    no_consent = client.post(
        f"/api/documents/{oid}/ask",
        json={"question": "What is the security deposit?", "consent": False},
    )
    assert no_consent.status_code == 400

    # Ask with consent.
    secret_question = "What is the PRIVATE_DEPOSIT_QUERY?"
    ask_res = client.post(
        f"/api/documents/{oid}/ask",
        json={"question": secret_question, "consent": True},
    )
    assert ask_res.status_code == 200
    ask_data = ask_res.json()
    assert ask_data["traced"] is True
    assert ask_data["trace_id"] == "rag-trace-123"
    assert len(ask_data["citations"]) >= 1
    assert "[Chunk 1]" in ask_data["answer"]
    assert ask_data["disclaimer"] == "Legal information, not legal advice."

    # Privacy check: neither raw question nor document text is sent to Langfuse!
    assert secret_question not in str(captured["start"])
    assert "Rs. 24,000" not in str(captured["start"])
    assert "Rs. 24,000" not in str(captured["update"])
    assert captured["flushed"] is True

    # History is returned on GET detail.
    detail_res = client.get(f"/api/documents/{oid}")
    assert detail_res.status_code == 200
    detail = detail_res.json()
    assert detail["chunk_count"] == idx_data["chunk_count"]
    assert len(detail["qa_history"]) == 1
    assert detail["qa_history"][0]["question"] == secret_question

    # Deleting the document removes the local FAISS index files too!
    del_res = client.delete(f"/api/documents/{oid}")
    assert del_res.status_code == 200
    assert del_res.json()["index_removed"] is True
    assert not (index_dir / f"{oid}.faiss").exists()
    assert not (index_dir / f"{oid}.chunks.json").exists()
    assert len(collection.rows) == 0
