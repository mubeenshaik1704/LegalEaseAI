"""
Authentication API routes for LegalEase AI.

- POST /api/auth/register — create account (name, email, password >= 8 chars)
- POST /api/auth/login    — verify password and issue session token
- GET  /api/auth/me       — return current authenticated user profile
- POST /api/auth/logout   — revoke current session token
"""

from bson import ObjectId
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel
from pymongo.errors import PyMongoError

from app.database.mongodb import DatabaseConfigError
from app.services.auth_service import (
    _extract_bearer_token,
    _get_auth_collections,
    create_session_token,
    get_current_user,
    hash_password,
    hash_token,
    normalize_email,
    validate_registration,
    verify_password,
)
from app.services.metrics_service import record_auth_request, record_successful_login

router = APIRouter(prefix="/api/auth", tags=["Authentication"])


class RegisterRequest(BaseModel):
    name: str
    email: str
    password: str


class LoginRequest(BaseModel):
    email: str
    password: str


class ChangePasswordRequest(BaseModel):
    current_password: str
    new_password: str


class UserInfo(BaseModel):
    id: str
    name: str
    email: str


class AuthResponse(BaseModel):
    status: str
    token: str
    expires_at: str
    user: UserInfo


@router.post("/register", response_model=AuthResponse, status_code=201)
def register_user(payload: RegisterRequest) -> AuthResponse:
    """Create a new user account and immediately start a session."""
    try:
        clean_name, clean_email = validate_registration(
            payload.name, payload.email, payload.password
        )
    except ValueError as exc:
        record_auth_request("register", "validation_error")
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    try:
        client, users_col, sessions_col = _get_auth_collections()
    except DatabaseConfigError as exc:
        record_auth_request("register", "error")
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    try:
        if users_col.find_one({"email": clean_email}):
            record_auth_request("register", "conflict")
            raise HTTPException(
                status_code=409,
                detail="An account with this email already exists. Please sign in.",
            )

        now = datetime.now(timezone.utc)
        user_record = {
            "name": clean_name,
            "email": clean_email,
            "password_hash": hash_password(payload.password),
            "created_at": now,
        }
        res = users_col.insert_one(user_record)
        user_id = str(res.inserted_id)

        raw_token, expires_at = create_session_token(
            sessions_col,
            user_id=user_id,
            name=clean_name,
            email=clean_email,
        )
        record_auth_request("register", "success")

        return AuthResponse(
            status="ok",
            token=raw_token,
            expires_at=expires_at.isoformat(),
            user=UserInfo(id=user_id, name=clean_name, email=clean_email),
        )
    except PyMongoError as exc:
        record_auth_request("register", "error")
        raise HTTPException(
            status_code=503,
            detail="Could not register account in MongoDB Atlas.",
        ) from exc
    finally:
        client.close()


@router.post("/login", response_model=AuthResponse)
def login_user(payload: LoginRequest) -> AuthResponse:
    """Authenticate an existing user and issue a new session token."""
    clean_email = normalize_email(payload.email)
    if not clean_email or not payload.password:
        record_auth_request("login", "validation_error")
        raise HTTPException(status_code=400, detail="Email and password are required.")

    try:
        client, users_col, sessions_col = _get_auth_collections()
    except DatabaseConfigError as exc:
        record_auth_request("login", "error")
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    try:
        user = users_col.find_one({"email": clean_email})
        if not user or not verify_password(payload.password, str(user.get("password_hash") or "")):
            record_auth_request("login", "failure")
            raise HTTPException(status_code=401, detail="Invalid email or password.")

        user_id = str(user["_id"])
        user_name = str(user.get("name") or "")
        raw_token, expires_at = create_session_token(
            sessions_col,
            user_id=user_id,
            name=user_name,
            email=clean_email,
        )
        record_successful_login()
        record_auth_request("login", "success")

        return AuthResponse(
            status="ok",
            token=raw_token,
            expires_at=expires_at.isoformat(),
            user=UserInfo(id=user_id, name=user_name, email=clean_email),
        )
    except PyMongoError as exc:
        record_auth_request("login", "error")
        raise HTTPException(
            status_code=503,
            detail="Could not verify credentials with MongoDB Atlas.",
        ) from exc
    finally:
        client.close()


@router.get("/me", response_model=UserInfo)
def get_me(current_user: dict[str, str] = Depends(get_current_user)) -> UserInfo:
    """Return the signed-in user's profile."""
    return UserInfo(
        id=current_user["id"],
        name=current_user["name"],
        email=current_user["email"],
    )


@router.post("/change-password")
def change_password(
    payload: ChangePasswordRequest,
    authorization: str | None = Header(default=None),
    current_user: dict[str, str] = Depends(get_current_user),
) -> dict[str, str]:
    """Verify current password, update scrypt hash, and keep only the current session active."""
    if len(payload.new_password or "") < 8:
        raise HTTPException(
            status_code=400,
            detail="New password must be at least 8 characters long.",
        )

    raw_token = _extract_bearer_token(authorization)
    current_hash = hash_token(raw_token)

    try:
        client, users_col, sessions_col = _get_auth_collections()
    except DatabaseConfigError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    try:
        user_oid = ObjectId(current_user["id"])
        user = users_col.find_one({"_id": user_oid})
        if not user or not verify_password(
            payload.current_password,
            str(user.get("password_hash") or ""),
        ):
            raise HTTPException(status_code=401, detail="Current password is incorrect.")

        users_col.update_one(
            {"_id": user_oid},
            {
                "$set": {
                    "password_hash": hash_password(payload.new_password),
                    "password_updated_at": datetime.now(timezone.utc),
                }
            },
        )
        # Revoke all other sessions for security while keeping current tab logged in
        sessions_col.delete_many(
            {"user_id": current_user["id"], "token_hash": {"$ne": current_hash}}
        )
        return {"status": "ok", "message": "Password updated successfully."}
    except PyMongoError as exc:
        raise HTTPException(status_code=503, detail="Could not update password.") from exc
    finally:
        client.close()


@router.post("/logout")
def logout_user(authorization: str | None = Header(default=None)) -> dict[str, str]:
    """Revoke the current session token."""
    raw_token = _extract_bearer_token(authorization)
    try:
        client, _, sessions_col = _get_auth_collections()
    except DatabaseConfigError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    try:
        sessions_col.delete_one({"token_hash": hash_token(raw_token)})
        record_auth_request("logout", "success")
        return {"status": "ok", "message": "Signed out successfully."}
    except PyMongoError as exc:
        record_auth_request("logout", "error")
        raise HTTPException(status_code=503, detail="Could not complete logout.") from exc
    finally:
        client.close()
