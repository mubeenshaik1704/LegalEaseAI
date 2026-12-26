"""
Offline unit tests for MongoDB-backed Reminders API & Change Password endpoint.
"""

from datetime import datetime, timezone
from bson import ObjectId
from fastapi.testclient import TestClient
import pytest

from main import app
from app.routes import auth as auth_route
from app.routes import reminders as rem_route
from app.services import auth_service

client = TestClient(app)


class FakeCursor:
    def __init__(self, rows):
        self._rows = list(rows)

    def sort(self, key, direction):
        reverse = direction < 0
        self._rows.sort(
            key=lambda r: r.get(key) or datetime.min.replace(tzinfo=timezone.utc),
            reverse=reverse,
        )
        return self

    def __iter__(self):
        return iter(self._rows)


class FakeCollection:
    def __init__(self):
        self.rows = []

    def _matches(self, row, query):
        for k, v in (query or {}).items():
            if isinstance(v, dict) and "$ne" in v:
                if row.get(k) == v["$ne"]:
                    return False
            elif row.get(k) != v:
                return False
        return True

    def find_one(self, query):
        for r in self.rows:
            if self._matches(r, query):
                return dict(r)
        return None

    def find(self, query=None):
        return FakeCursor([dict(r) for r in self.rows if self._matches(r, query)])

    def insert_one(self, doc):
        oid = ObjectId()
        stored = dict(doc)
        stored["_id"] = oid
        self.rows.append(stored)
        return type("Res", (), {"inserted_id": oid})()

    def update_one(self, query, update):
        for r in self.rows:
            if self._matches(r, query):
                r.update(update.get("$set", {}))
                break

    def delete_one(self, query):
        for i, r in enumerate(self.rows):
            if self._matches(r, query):
                self.rows.pop(i)
                break

    def delete_many(self, query):
        self.rows = [r for r in self.rows if not self._matches(r, query)]


class FakeClient:
    def close(self):
        pass


def test_reminders_crud_scoped_by_user(monkeypatch):
    col = FakeCollection()
    monkeypatch.setattr(rem_route, "_get_reminders_collection", lambda: (FakeClient(), col))

    created = client.post(
        "/api/reminders",
        json={"title": "Pay Rent", "due_date": "2027-01-05", "category": "Deadline"},
    )
    assert created.status_code == 201
    rem_id = created.json()["id"]

    # Insert another user's reminder
    col.insert_one({"owner_id": "someone-else", "title": "Private", "due_date": "2027-02-01"})

    listed = client.get("/api/reminders")
    assert listed.status_code == 200
    assert listed.json()["count"] == 1
    assert listed.json()["reminders"][0]["title"] == "Pay Rent"

    updated = client.put(f"/api/reminders/{rem_id}", json={"completed": True})
    assert updated.status_code == 200
    assert updated.json()["completed"] is True

    deleted = client.delete(f"/api/reminders/{rem_id}")
    assert deleted.status_code == 200


@pytest.mark.real_auth
def test_change_password_updates_hash_and_revokes_other_sessions(monkeypatch):
    users = FakeCollection()
    sessions = FakeCollection()
    factory = lambda: (FakeClient(), users, sessions)
    monkeypatch.setattr(auth_route, "_get_auth_collections", factory)
    monkeypatch.setattr(auth_service, "_get_auth_collections", factory)

    reg = client.post(
        "/api/auth/register",
        json={"name": "Mobina", "email": "pw@example.com", "password": "OldPassword#1"},
    )
    token1 = reg.json()["token"]
    log2 = client.post(
        "/api/auth/login",
        json={"email": "pw@example.com", "password": "OldPassword#1"},
    )
    token2 = log2.json()["token"]

    # Wrong current password rejected
    bad = client.post(
        "/api/auth/change-password",
        headers={"Authorization": f"Bearer {token1}"},
        json={"current_password": "WrongPassword", "new_password": "NewPassword#2"},
    )
    assert bad.status_code == 401

    # Valid change succeeds and revokes token2 while keeping token1 active
    ok = client.post(
        "/api/auth/change-password",
        headers={"Authorization": f"Bearer {token1}"},
        json={"current_password": "OldPassword#1", "new_password": "NewPassword#2"},
    )
    assert ok.status_code == 200
    assert client.get("/api/auth/me", headers={"Authorization": f"Bearer {token1}"}).status_code == 200
    assert client.get("/api/auth/me", headers={"Authorization": f"Bearer {token2}"}).status_code == 401
    # New password works for fresh login
    assert (
        client.post(
            "/api/auth/login",
            json={"email": "pw@example.com", "password": "NewPassword#2"},
        ).status_code
        == 200
    )
