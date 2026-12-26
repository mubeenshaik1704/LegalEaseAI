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
