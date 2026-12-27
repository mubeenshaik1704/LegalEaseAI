"""
MongoDB Atlas connection helper for LegalEase AI.

Reads MONGODB_URI and either MONGODB_DATABASE or MONGODB_DB from environment
variables. Never prints or returns connection strings or credentials.
"""

import os
import threading
from pymongo import MongoClient
from pymongo.database import Database

_client_lock = threading.Lock()
_cached_uri: str | None = None
_cached_client: MongoClient | None = None


class DatabaseConfigError(RuntimeError):
    """Raised when MongoDB configuration environment variables are missing."""


class _PooledMongoHandle:
    """
    Lightweight proxy around a shared MongoClient connection pool.
    Makes route-level `client.close()` calls a safe no-op so TLS + DNS SRV +
    SCRAM handshakes to MongoDB Atlas are reused across requests instead of
    re-established on every single API call.
    """

    def __init__(self, client: MongoClient):
        self._client = client

    def __getitem__(self, name: str) -> Database:
        return self._client[name]

    def __getattr__(self, item: str):
        return getattr(self._client, item)

    def close(self) -> None:
        # Keep the shared connection pool warm across requests.
        return None


def get_database_name() -> str:
    """Return the configured database name, supporting both variable names."""
    db_name = os.getenv("MONGODB_DATABASE", "").strip()
    if db_name:
        return db_name
    alias_name = os.getenv("MONGODB_DB", "").strip()
    if alias_name:
        return alias_name
    return "legalease_ai"


def get_mongo_client() -> _PooledMongoHandle:
    """Return a handle to the shared pooled MongoClient for the configured URI."""
    global _cached_uri, _cached_client
    uri = os.getenv("MONGODB_URI", "").strip()
    if not uri:
        raise DatabaseConfigError("MONGODB_URI is not configured in backend/.env.")

    with _client_lock:
        if _cached_client is None or _cached_uri != uri:
            if _cached_client is not None:
                try:
                    _cached_client.close()
                except Exception:
                    pass
            _cached_client = MongoClient(
                uri,
                maxPoolSize=10,
                minPoolSize=1,
                serverSelectionTimeoutMS=5000,
                connectTimeoutMS=5000,
            )
            _cached_uri = uri
        return _PooledMongoHandle(_cached_client)


def close_pooled_mongo_client() -> None:
    """Cleanly close the shared MongoClient pool (call on app shutdown)."""
    global _cached_uri, _cached_client
    with _client_lock:
        if _cached_client is not None:
            try:
                _cached_client.close()
            except Exception:
                pass
            _cached_client = None
            _cached_uri = None


def get_documents_collection() -> tuple[MongoClient, Database]:
    """
    Open a MongoClient and return (client, documents_collection).
    Caller is responsible for closing the client in a finally block.
    """
    client = get_mongo_client()
    db = client[get_database_name()]
    return client, db["documents"]


def ensure_security_indexes(db: Database) -> list[str]:
    """
    Idempotently create unique and ownership indexes for secure multi-user isolation.
    Does NOT modify or delete any existing documents or legacy records.
    """
    created: list[str] = []
    created.append(db["users"].create_index("email", unique=True, name="uniq_users_email"))
    created.append(
        db["sessions"].create_index("token_hash", unique=True, name="uniq_sessions_token_hash")
    )
    created.append(
        db["sessions"].create_index(
            "expires_at", expireAfterSeconds=0, name="ttl_sessions_expires_at"
        )
    )
    created.append(db["sessions"].create_index("user_id", name="idx_sessions_user_id"))
    created.append(
        db["documents"].create_index(
            [("owner_id", 1), ("uploaded_at", -1)], name="idx_documents_owner_uploaded"
        )
    )
    created.append(
        db["drafts"].create_index(
            [("owner_id", 1), ("updated_at", -1)], name="idx_drafts_owner_updated"
        )
    )
    return created
