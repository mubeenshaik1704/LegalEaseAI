"""
Offline unit tests for Verified Legal Knowledge Base (Phases 2–8):
- 7 verified official Government of India portals
- Legal Act Explorer search & category filters
- Side-by-side AI section explanation (public + consent gate)
- Chunked FAISS index build (portals + Act sections)
- Public RAG Q&A with follow-up history and strict grounding
"""

from bson import ObjectId
from fastapi.testclient import TestClient
import faiss
import numpy as np
import pytest

from main import app
from app.routes import knowledge_base as kb_route
from app.services import knowledge_base_service as kb_service

client = TestClient(app)


class FakeKBCollection:
    def __init__(self):
        self.rows = []

    def find_one(self, query):
        for r in self.rows:
            if all(r.get(k) == v for k, v in query.items()):
                return dict(r)
        return None

    def find(self, query=None):
        return [dict(r) for r in self.rows]

    def insert_one(self, doc):
        oid = ObjectId()
        stored = dict(doc)
        stored["_id"] = oid
        self.rows.append(stored)
        return type("Res", (), {"inserted_id": oid})()


class FakeClient:
    def close(self):
        pass


def _fake_encode(texts):
    vecs = []
    for t in texts:
        low = t.lower()
        vecs.append(
            [
                1.0 if "consumer" in low or "1915" in low else 0.05,
                1.0 if "legal aid" in low or "nalsa" in low or "section 12" in low else 0.05,
                1.0 if "contract" in low or "section 10" in low else 0.05,
                1.0 if "article 21" in low or "liberty" in low else 0.05,
            ]
        )
    arr = np.asarray(vecs, dtype=np.float32)
    faiss.normalize_L2(arr)
    return arr


@pytest.fixture
def kb_env(monkeypatch, tmp_path):
    col = FakeKBCollection()
    monkeypatch.setattr(kb_route, "_get_kb_collection", lambda: (FakeClient(), col))
    monkeypatch.setattr(kb_service, "KB_INDEX_DIR", tmp_path.resolve())
    monkeypatch.setattr(kb_service, "KB_INDEX_PATH", (tmp_path / "kb.faiss").resolve())
    monkeypatch.setattr(kb_service, "KB_META_PATH", (tmp_path / "kb.meta.json").resolve())
    monkeypatch.setattr(kb_service, "encode_texts", _fake_encode)
    return col, tmp_path


@pytest.mark.real_auth
def test_seeds_all_7_verified_official_resources_publicly(kb_env):
    res = client.get("/api/kb/resources")
    assert res.status_code == 200
    data = res.json()
    assert data["count"] == 7
    assert all(r["verified"] is True for r in data["resources"])
    titles = {r["title"] for r in data["resources"]}
    assert "India Code" in titles
    assert "e-Gazette of India" in titles
    assert "Legislative Department" in titles
    assert "Supreme Court of India" in titles
    assert "eCourts Services" in titles
    assert "National Legal Services Authority (NALSA)" in titles

    filtered = client.get("/api/kb/resources?topic=Consumer%20Protection")
    assert filtered.status_code == 200
    assert filtered.json()["count"] == 1
    assert "consumerhelpline.gov.in" in filtered.json()["resources"][0]["official_url"]


@pytest.mark.real_auth
def test_legal_act_explorer_search_and_explain_section_public(monkeypatch, kb_env):
    all_acts = client.get("/api/kb/acts")
    assert all_acts.status_code == 200
    assert all_acts.json()["count"] == 4

    contract_acts = client.get("/api/kb/acts?category=Contract%20Law")
    assert contract_acts.status_code == 200
    assert contract_acts.json()["count"] == 1
    assert contract_acts.json()["acts"][0]["act_name"] == "Indian Contract Act, 1872"

    search_sec = client.get("/api/kb/acts?q=Article%2021")
    assert search_sec.status_code == 200
    assert search_sec.json()["acts"][0]["act_name"] == "Constitution of India"

    # Consent required
    assert (
        client.post(
            "/api/kb/explain-section",
            json={"section_id": "ica-sec-10", "consent": False},
        ).status_code
        == 400
    )

    monkeypatch.setattr(
        kb_service,
        "_run_groq_with_trace",
        lambda **kwargs: {
            "content": "1. Meaning of the Section\nAn agreement becomes a contract when made with free consent. Legal information, not legal advice.",
            "model": "openai/gpt-oss-20b",
            "traced": True,
            "trace_id": "sec-trace-1",
        },
    )

    ok = client.post(
        "/api/kb/explain-section",
        json={"section_id": "ica-sec-10", "consent": True},
    )
    assert ok.status_code == 200
    assert ok.json()["section_number"] == "Section 10"
    assert "free consent" in ok.json()["explanation"]


def test_custom_resource_defaults_unverified(kb_env):
    res = client.post(
        "/api/kb/resources",
        json={
            "title": "Sample Study Note",
            "topic": "Student Notes",
            "authority": "Self",
            "official_url": "https://example.com/note",
            "summary": "Personal reference note.",
        },
    )
    assert res.status_code == 201
    assert res.json()["verified"] is False


def test_kb_reindex_chunks_portals_and_acts(kb_env):
    _, tmp_path = kb_env
    reidx = client.post("/api/kb/reindex")
    assert reidx.status_code == 200
    data = reidx.json()
    assert data["resources_count"] == 7
    assert data["sections_count"] >= 4
    assert data["indexed_count"] >= 11
    assert (tmp_path / "kb.faiss").is_file()


@pytest.mark.real_auth
def test_kb_ask_public_with_consent_and_history(monkeypatch, kb_env):
    # Consent required
    assert (
        client.post(
            "/api/kb/ask",
            json={"question": "What is Section 10?", "consent": False},
        ).status_code
        == 400
    )

    monkeypatch.setattr(
        kb_service,
        "_run_groq_with_trace",
        lambda **kwargs: {
            "content": "Section 10 of the Indian Contract Act, 1872 sets essentials of a contract. Legal information, not legal advice.",
            "model": "openai/gpt-oss-20b",
            "traced": True,
            "trace_id": "kb-pub-1",
        },
    )

    ask_res = client.post(
        "/api/kb/ask",
        json={
            "question": "Explain it briefly",
            "history": [
                {"question": "What is Section 10?", "answer": "Essentials of a valid contract."}
            ],
            "consent": True,
        },
    )
    assert ask_res.status_code == 200
    data = ask_res.json()
    assert "Indian Contract Act" in data["answer"]
    assert len(data["sources"]) >= 1
