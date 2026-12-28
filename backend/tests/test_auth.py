"""
Offline unit tests for Phase 9 Authentication (Python stdlib scrypt + SHA-256 sessions).
"""

from datetime import datetime, timedelta, timezone
from bson import ObjectId
from fastapi.testclient import TestClient
import pytest

from main import app
from app.routes import auth as auth_route
from app.services import auth_service

client = TestClient(app)


class FakeCollection:
    def __init__(self):
        self.rows = []

    def find_one(self, query):
        for r in self.rows:
            if all(r.get(k) == v for k, v in query.items()):
                return dict(r)
        return None

    def insert_one(self, doc):
        oid = ObjectId()
        stored = dict(doc)
        stored["_id"] = oid
        self.rows.append(stored)
        return type("Res", (), {"inserted_id": oid})()

    def delete_one(self, query):
        self.rows = [r for r in self.rows if not all(r.get(k) == v for k, v in query.items())]


class FakeClient:
    def close(self):
        pass


@pytest.fixture
def auth_db(monkeypatch):
    users = FakeCollection()
    sessions = FakeCollection()
    factory = lambda: (FakeClient(), users, sessions)
    monkeypatch.setattr(auth_route, "_get_auth_collections", factory)
    monkeypatch.setattr(auth_service, "_get_auth_collections", factory)
    return users, sessions


def test_password_hashing_and_verification():
    pw = "StrongPass#123"
    hashed = auth_service.hash_password(pw)
    assert hashed.startswith("scrypt$")
    assert pw not in hashed
    assert auth_service.verify_password(pw, hashed) is True
    assert auth_service.verify_password("wrong-password", hashed) is False


@pytest.mark.real_auth
def test_register_login_me_logout_and_protected_route(auth_db):
    users, sessions = auth_db

    # Protected route requires token
    unauth = client.get("/api/documents")
    assert unauth.status_code == 401

    # Register
    reg = client.post(
        "/api/auth/register",
        json={
            "name": "Mobina Student",
            "email": "Mobina@Example.com",
            "password": "Password123!",
        },
    )
    assert reg.status_code == 201
    reg_data = reg.json()
    token = reg_data["token"]
    assert reg_data["user"]["email"] == "mobina@example.com"
    # Raw token and raw password are never stored in MongoDB
    assert users.rows[0]["password_hash"] != "Password123!"
    assert sessions.rows[0]["token_hash"] != token

    # Duplicate register fails
    dup = client.post(
        "/api/auth/register",
        json={
            "name": "Mobina",
            "email": "mobina@example.com",
            "password": "Password123!",
        },
    )
    assert dup.status_code == 409

    # /me works with Bearer token
    me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200
    assert me.json()["name"] == "Mobina Student"

    # Bad login rejected
    bad_login = client.post(
        "/api/auth/login",
        json={"email": "mobina@example.com", "password": "WrongPassword"},
    )
    assert bad_login.status_code == 401

    # Logout revokes token
    out = client.post("/api/auth/logout", headers={"Authorization": f"Bearer {token}"})
    assert out.status_code == 200
    me_after = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me_after.status_code == 401


@pytest.mark.real_auth
def test_expired_session_rejected(auth_db):
    _, sessions = auth_db
    raw_token = "expired-demo-token"
    sessions.insert_one(
        {
            "token_hash": auth_service.hash_token(raw_token),
            "user_id": "u-old",
            "name": "Old User",
            "email": "old@example.com",
            "expires_at": datetime.now(timezone.utc) - timedelta(minutes=5),
        }
    )
    res = client.get("/api/auth/me", headers={"Authorization": f"Bearer {raw_token}"})
    assert res.status_code == 401


@pytest.mark.real_auth
def test_successful_login_metric_counts_only_valid_logins(auth_db, monkeypatch):
    from app.services.metrics_service import LOGINS_SUCCESS_TOTAL

    monkeypatch.setenv("METRICS_AUTH_TOKEN", "test-login-metrics-token")
    before = LOGINS_SUCCESS_TOTAL._value.get()

    # Health check, metrics scrape, and registration must NOT increment login counter
    assert client.get("/health").status_code == 200
    assert client.get("/metrics", headers={"Authorization": "Bearer test-login-metrics-token"}).status_code == 200
    reg = client.post(
        "/api/auth/register",
        json={"name": "Metric User", "email": "metric@example.com", "password": "Password123!"},
    )
    assert reg.status_code == 201
    assert LOGINS_SUCCESS_TOTAL._value.get() == before

    # Failed login (401) and validation error (400) must NOT increment login counter
    assert client.post("/api/auth/login", json={"email": "metric@example.com", "password": "WrongPassword"}).status_code == 401
    assert client.post("/api/auth/login", json={"email": "", "password": ""}).status_code == 400
    assert LOGINS_SUCCESS_TOTAL._value.get() == before

    # Successful login (200) MUST increment by exactly 1 with zero PII labels
    ok = client.post("/api/auth/login", json={"email": "metric@example.com", "password": "Password123!"})
    assert ok.status_code == 200
    assert LOGINS_SUCCESS_TOTAL._value.get() == before + 1

    metrics_resp = client.get("/metrics", headers={"Authorization": "Bearer test-login-metrics-token"})
    assert metrics_resp.status_code == 200
    assert "legalease_logins_success_total " in metrics_resp.text
    for line in metrics_resp.text.splitlines():
        if line.startswith("legalease_logins_success_total"):
            assert "metric@example.com" not in line
            assert "Metric User" not in line
            assert "Password123!" not in line
            assert ok.json()["token"] not in line
