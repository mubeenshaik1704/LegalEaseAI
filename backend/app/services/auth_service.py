"""
Authentication helper using Python's standard library ONLY (no unapproved JWT/bcrypt packages).

Security design:
- Password hashing: hashlib.scrypt with unique 16-byte random salt per user.
- Timing-safe verification: hmac.compare_digest.
- Sessions: random opaque tokens (secrets.token_urlsafe(32)) stored in MongoDB
  as SHA-256 hashes with a 7-day expiry. Raw session tokens are never stored in DB.
"""

from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import re
import secrets
from fastapi import Depends, HTTPException, Header
from pymongo.errors import PyMongoError

from app.database.mongodb import DatabaseConfigError, get_database_name, get_mongo_client

SESSION_DURATION_DAYS = 7
SCRYPT_N = 2**14
SCRYPT_R = 8
SCRYPT_P = 1
EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def normalize_email(email: str) -> str:
    return (email or "").strip().lower()


def validate_registration(name: str, email: str, password: str) -> tuple[str, str]:
    clean_name = (name or "").strip()
    clean_email = normalize_email(email)
    if len(clean_name) < 2:
        raise ValueError("Name must be at least 2 characters long.")
    if not EMAIL_PATTERN.match(clean_email):
        raise ValueError("Please enter a valid email address.")
    if len(password or "") < 8:
        raise ValueError("Password must be at least 8 characters long.")
    return clean_name, clean_email


def hash_password(password: str) -> str:
    """Hash a password with scrypt and a random per-user salt."""
    salt = secrets.token_bytes(16)
    derived = hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt,
        n=SCRYPT_N,
        r=SCRYPT_R,
        p=SCRYPT_P,
    )
    return f"scrypt${salt.hex()}${derived.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Verify a password against a stored scrypt hash in constant time."""
    try:
        algo, salt_hex, expected_hex = stored_hash.split("$", 2)
        if algo != "scrypt":
            return False
        salt = bytes.fromhex(salt_hex)
        expected = bytes.fromhex(expected_hex)
    except (ValueError, TypeError):
        return False

    derived = hashlib.scrypt(
        (password or "").encode("utf-8"),
        salt=salt,
        n=SCRYPT_N,
        r=SCRYPT_R,
        p=SCRYPT_P,
    )
    return hmac.compare_digest(derived, expected)


def hash_token(raw_token: str) -> str:
    """Store only the SHA-256 hash of session tokens in MongoDB."""
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def create_session_token(sessions_col, *, user_id: str, name: str, email: str) -> tuple[str, datetime]:
    """Create a random session token, save its hash in MongoDB, and return (raw_token, expires_at)."""
    raw_token = secrets.token_urlsafe(32)
    now = datetime.now(timezone.utc)
    expires_at = now + timedelta(days=SESSION_DURATION_DAYS)
    sessions_col.insert_one(
        {
            "token_hash": hash_token(raw_token),
            "user_id": user_id,
            "name": name,
            "email": email,
            "created_at": now,
            "expires_at": expires_at,
        }
    )
    return raw_token, expires_at


def _get_auth_collections():
    client = get_mongo_client()
    db = client[get_database_name()]
    return client, db["users"], db["sessions"]


def _extract_bearer_token(authorization: str | None) -> str:
    if not authorization:
        raise HTTPException(status_code=401, detail="Authentication required. Please sign in.")
    parts = authorization.strip().split(" ", 1)
    if len(parts) != 2 or parts[0].lower() != "bearer" or not parts[1].strip():
        raise HTTPException(status_code=401, detail="Invalid authorization header.")
    return parts[1].strip()


def lookup_session_user(raw_token: str) -> dict[str, str] | None:
    """Validate a raw bearer token against MongoDB sessions and return user info."""
    try:
        client, _, sessions_col = _get_auth_collections()
    except DatabaseConfigError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    try:
        session = sessions_col.find_one({"token_hash": hash_token(raw_token)})
        if not session:
            return None

        expires_at = session.get("expires_at")
        if expires_at is not None:
            if expires_at.tzinfo is None:
                expires_at = expires_at.replace(tzinfo=timezone.utc)
            if expires_at < datetime.now(timezone.utc):
                sessions_col.delete_one({"_id": session["_id"]})
                return None

        return {
            "id": str(session["user_id"]),
            "name": str(session.get("name") or ""),
            "email": str(session.get("email") or ""),
        }
    except PyMongoError as exc:
        raise HTTPException(status_code=503, detail="Database error verifying session.") from exc
    finally:
        client.close()


def get_current_user(authorization: str | None = Header(default=None)) -> dict[str, str]:
    """FastAPI dependency returning the authenticated user or raising 401."""
    raw_token = _extract_bearer_token(authorization)
    user = lookup_session_user(raw_token)
    if not user:
        raise HTTPException(
            status_code=401,
            detail="Your session is invalid or expired. Please sign in again.",
        )
    return user
