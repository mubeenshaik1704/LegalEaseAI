"""
MongoDB Atlas connection helper for LegalEase AI.

Reads MONGODB_URI and either MONGODB_DATABASE or MONGODB_DB from environment
variables. Never prints or returns connection strings or credentials.
"""

import os
from pymongo import MongoClient
from pymongo.database import Database


class DatabaseConfigError(RuntimeError):
    """Raised when MongoDB configuration environment variables are missing."""


def get_database_name() -> str:
    """Return the configured database name, supporting both variable names."""
    db_name = os.getenv("MONGODB_DATABASE", "").strip()
    if db_name:
        return db_name
    alias_name = os.getenv("MONGODB_DB", "").strip()
    if alias_name:
        return alias_name
    return "legalease_ai"


def get_mongo_client() -> MongoClient:
    """Create a MongoClient connected to the configured MongoDB Atlas URI."""
    uri = os.getenv("MONGODB_URI", "").strip()
    if not uri:
        raise DatabaseConfigError("MONGODB_URI is not configured in backend/.env.")
    return MongoClient(uri, serverSelectionTimeoutMS=5000)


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
