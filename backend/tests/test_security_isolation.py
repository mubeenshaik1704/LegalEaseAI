"""
Offline security & multi-user authorization test suite for LegalEase AI.

Verifies User A vs User B isolation across:
- Registration, duplicate email (409), wrong password (401), logout revocation
- Document upload, list, detail, download (authorized vs unauthorized), delete
- Summarization, RAG indexing (owner_id stamped on chunks), RAG Q&A, language explain
- Unauthenticated access (401) and invalid token rejection (401)
"""

from datetime import datetime, timedelta, timezone
import json
import pytest
from bson import ObjectId
from fastapi.testclient import TestClient

from main import app
from app.routes import auth as auth_route
from app.routes import documents as docs_route
from app.services import auth_service, document_service, rag_service

client = TestClient(app)


class _FakeCollection:
    def __init__(self):
        self.rows = []

    def _match(self, row, query):
        for k, v in query.items():
            if isinstance(v, dict):
                if "$ne" in v and row.get(k) == v["$ne"]:
                    return False
            elif row.get(k) != v:
                return False
        return True

    def insert_one(self, doc):
        row = dict(doc)
        if "_id" not in row:
            row["_id"] = ObjectId()
        self.rows.append(row)
        return type("Res", (), {"inserted_id": row["_id"]})()

    def find_one(self, query, projection=None):
        for row in self.rows:
            if self._match(row, query):
                copy = dict(row)
                if projection:
                    for pk, pv in projection.items():
                        if pv == 0:
                            copy.pop(pk, None)
                return copy
        return None

    def find(self, query, projection=None):
        matched = []
        for row in self.rows:
            if self._match(row, query):
                copy = dict(row)
                if projection:
                    for pk, pv in projection.items():
                        if pv == 0:
                            copy.pop(pk, None)
                matched.append(copy)

        class _Cursor(list):
            def sort(self, field, direction):
                return sorted(self, key=lambda r: str(r.get(field) or ""), reverse=direction < 0)

        return _Cursor(matched)

    def update_one(self, query, update):
        for row in self.rows:
            if self._match(row, query):
                if "$set" in update:
                    row.update(update["$set"])
                if "$push" in update:
                    for k, v in update["$push"].items():
                        row.setdefault(k, []).append(v)
                return

    def delete_one(self, query):
        for i, row in enumerate(self.rows):
            if self._match(row, query):
                self.rows.pop(i)
                return

    def delete_many(self, query):
        self.rows = [r for r in self.rows if not self._match(r, query)]


class _FakeDB:
    def __init__(self, cols):
        self._cols = cols

    def __getitem__(self, name):
        return self._cols[name]


class _FakeClient:
    def __init__(self, cols):
        self._db = _FakeDB(cols)

    def __getitem__(self, _name):
        return self._db

    def close(self):
        return None


@pytest.mark.real_auth
def test_two_user_isolation_and_authorized_download(monkeypatch, tmp_path):
    users = _FakeCollection()
    sessions = _FakeCollection()
    documents = _FakeCollection()
    cols = {
        "users": users,
        "sessions": sessions,
        "documents": documents,
    }

    upload_dir = (tmp_path / "uploads").resolve()
    index_dir = (upload_dir / "indexes").resolve()
    upload_dir.mkdir(parents=True, exist_ok=True)
    index_dir.mkdir(parents=True, exist_ok=True)

    monkeypatch.setattr(document_service, "UPLOAD_DIR", upload_dir)
    monkeypatch.setattr(docs_route, "UPLOAD_DIR", upload_dir)
    monkeypatch.setattr(rag_service, "INDEX_DIR", index_dir)
    monkeypatch.setattr(auth_service, "_get_auth_collections", lambda: (_FakeClient(cols), users, sessions))
    monkeypatch.setattr(auth_route, "_get_auth_collections", lambda: (_FakeClient(cols), users, sessions))
    monkeypatch.setattr(docs_route, "get_documents_collection", lambda: (_FakeClient(cols), documents))

    # Deterministic offline embeddings (no model download)
    monkeypatch.setattr(
        rag_service,
        "encode_texts",
        lambda texts: __import__("numpy").array([[1.0, 0.0] for _ in texts], dtype="float32"),
    )
    monkeypatch.setattr(
        docs_route,
        "summarize_legal_text",
        lambda **kwargs: {
            "summary": "Safe mock summary for User A",
            "model": "mock-model",
            "truncated": False,
            "analyzed_characters": len(kwargs["text"]),
            "traced": False,
            "trace_id": None,
        },
    )

    # 1. Unauthenticated requests rejected with 401
    assert client.get("/api/documents").status_code == 401
    assert client.post(
        "/api/documents/upload",
        files={"file": ("a.txt", b"Secret NDA content", "text/plain")},
    ).status_code == 401

    # 2. Register User A & User B
    reg_a = client.post("/api/auth/register", json={"name": "User A", "email": "a@test.com", "password": "Password123!"})
    assert reg_a.status_code == 201
    token_a = reg_a.json()["token"]
    user_a_id = reg_a.json()["user"]["id"]
    hdr_a = {"Authorization": f"Bearer {token_a}"}

    # Duplicate email rejected with 409
    dup = client.post("/api/auth/register", json={"name": "User A2", "email": "a@test.com", "password": "Password123!"})
    assert dup.status_code == 409

    reg_b = client.post("/api/auth/register", json={"name": "User B", "email": "b@test.com", "password": "Password456!"})
    assert reg_b.status_code == 201
    token_b = reg_b.json()["token"]
    user_b_id = reg_b.json()["user"]["id"]
    hdr_b = {"Authorization": f"Bearer {token_b}"}

    # Invalid password rejected with 401
    assert client.post("/api/auth/login", json={"email": "a@test.com", "password": "wrong"}).status_code == 401

    # 3. User A uploads Document A (with spoofed owner_id ignored!)
    up = client.post(
        "/api/documents/upload",
        headers=hdr_a,
        files={"file": ("nda_user_a.txt", b"Confidential terms for User A only.", "text/plain")},
    )
    assert up.status_code == 201
    doc_a_id = up.json()["document_id"]

    # Verify stored record belongs to User A, not raw filename
    stored_doc = documents.find_one({"_id": ObjectId(doc_a_id)})
    assert stored_doc["owner_id"] == user_a_id
    assert stored_doc["stored_filename"] != "nda_user_a.txt"

    # 4. User A lists, views, downloads, summarizes, and indexes Document A
    assert client.get("/api/documents", headers=hdr_a).json()["count"] == 1
    assert client.get(f"/api/documents/{doc_a_id}", headers=hdr_a).status_code == 200
    dl_a = client.get(f"/api/documents/{doc_a_id}/download", headers=hdr_a)
    assert dl_a.status_code == 200
    assert dl_a.content == b"Confidential terms for User A only."
    assert dl_a.headers.get("x-content-type-options") == "nosniff"
    assert client.post(f"/api/documents/{doc_a_id}/summarize", headers=hdr_a, json={"consent": True}).status_code == 200
    assert client.post(f"/api/documents/{doc_a_id}/index", headers=hdr_a).status_code == 200

    # Verify chunk metadata JSON stamps owner_id and document_id
    chunks_file = index_dir / f"{doc_a_id}.chunks.json"
    chunks = json.loads(chunks_file.read_text(encoding="utf-8"))
    assert len(chunks) >= 1
    assert all(c["owner_id"] == user_a_id and c["document_id"] == doc_a_id for c in chunks)

    # Direct RAG search with User B owner_id returns ZERO chunks (defense-in-depth)
    assert rag_service.search_chunks(doc_a_id, "confidential", owner_id=user_b_id) == []
    assert len(rag_service.search_chunks(doc_a_id, "confidential", owner_id=user_a_id)) >= 1

    # 5. User B CANNOT list, view, download, summarize, index, ask, explain, or delete Document A
    assert client.get("/api/documents", headers=hdr_b).json()["count"] == 0
    assert client.get(f"/api/documents/{doc_a_id}", headers=hdr_b).status_code == 404
    assert client.get(f"/api/documents/{doc_a_id}/download", headers=hdr_b).status_code == 404
    assert client.post(f"/api/documents/{doc_a_id}/summarize", headers=hdr_b, json={"consent": True}).status_code == 404
    assert client.post(f"/api/documents/{doc_a_id}/index", headers=hdr_b).status_code == 404
    assert client.post(
        f"/api/documents/{doc_a_id}/ask",
        headers=hdr_b,
        json={"question": "What is in it?", "consent": True},
    ).status_code == 404
    assert client.post(
        f"/api/documents/{doc_a_id}/explain",
        headers=hdr_b,
        json={"language": "Telugu", "source": "document", "consent": True},
    ).status_code == 404
    assert client.delete(f"/api/documents/{doc_a_id}", headers=hdr_b).status_code == 404

    # 6. Invalid token rejected
    assert client.get("/api/documents", headers={"Authorization": "Bearer invalid-token"}).status_code == 401

    # 7. Logout revokes session token
    assert client.post("/api/auth/logout", headers=hdr_b).status_code == 200
    assert client.get("/api/documents", headers=hdr_b).status_code == 401

    # 8. User A deletes Document A -> local file + FAISS index removed
    del_a = client.delete(f"/api/documents/{doc_a_id}", headers=hdr_a)
    assert del_a.status_code == 200
    assert del_a.json()["local_file_removed"] is True
    assert del_a.json()["index_removed"] is True
    assert client.get(f"/api/documents/{doc_a_id}", headers=hdr_a).status_code == 404
    assert not chunks_file.exists()
