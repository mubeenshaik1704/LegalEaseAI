"""
LegalEase AI - Backend Entry Point (Phase 1)

This file initializes the FastAPI server, loads environment variables safely,
configures CORS for the React frontend, sets up Prometheus metrics at /metrics,
and provides basic root (/) and health (/health) endpoints.

Important: Phase 1 does NOT make any external API calls to Groq, Langfuse,
or MongoDB Atlas. It only reports whether their configuration variables exist.
"""

import os
from contextlib import asynccontextmanager
from dotenv import load_dotenv
from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from prometheus_fastapi_instrumentator import Instrumentator

from app.database.mongodb import (
    close_pooled_mongo_client,
    ensure_security_indexes,
    get_database_name,
    get_mongo_client,
)
from app.routes.auth import router as auth_router
from app.routes.documents import router as documents_router
from app.routes.knowledge_base import router as kb_router
from app.routes.tools import router as tools_router
from app.services.metrics_service import (
    collect_system_metrics,
    legalease_http_metrics_middleware,
    set_health_status,
    verify_metrics_auth,
)

# Load environment variables from backend/.env if the file exists.
# Using an explicit path next to main.py keeps it working even if uvicorn
# is launched from the project root folder.
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
load_dotenv(os.path.join(BASE_DIR, ".env"))


def is_configured(var_name: str) -> bool:
    """Return True if an environment variable exists and is non-empty."""
    value = os.getenv(var_name, "")
    return bool(value and value.strip())


def get_env_with_alias(primary: str, alias: str, default: str = "") -> str:
    """Return the first non-empty value between primary and alias env var names."""
    primary_value = os.getenv(primary, "").strip()
    if primary_value:
        return primary_value
    alias_value = os.getenv(alias, "").strip()
    if alias_value:
        return alias_value
    return default


def get_langfuse_host() -> str:
    """Support both LANGFUSE_HOST and existing LANGFUSE_BASE_URL."""
    return get_env_with_alias("LANGFUSE_HOST", "LANGFUSE_BASE_URL", "https://cloud.langfuse.com")


def get_mongodb_database() -> str:
    """Support both MONGODB_DATABASE and existing MONGODB_DB."""
    return get_env_with_alias("MONGODB_DATABASE", "MONGODB_DB", "legalease_ai")


def get_allowed_origins() -> list[str]:
    """Read FRONTEND_URL from the environment and include localhost/127.0.0.1 variants."""
    frontend_url = os.getenv("FRONTEND_URL", "http://localhost:5173").strip()
    if not frontend_url:
        frontend_url = "http://localhost:5173"
    origins = [
        origin.strip().rstrip("/")
        for origin in frontend_url.split(",")
        if origin.strip().rstrip("/")
    ]
    # Ensure both localhost and 127.0.0.1 work smoothly during local development.
    for local_origin in ("http://localhost:5173", "http://127.0.0.1:5173"):
        if local_origin not in origins:
            origins.append(local_origin)
    return origins


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Pre-warm MongoDB connection pool and ensure security indexes on startup."""
    if is_configured("MONGODB_URI"):
        try:
            client = get_mongo_client()
            ensure_security_indexes(client[get_database_name()])
        except Exception:
            # Never block server startup or offline tests if Atlas is temporarily unreachable.
            pass
    try:
        yield
    finally:
        close_pooled_mongo_client()


# Create the FastAPI application with the required title.
app = FastAPI(
    title="LegalEase AI",
    description=(
        "Intelligent Legal Information Assistant API. "
        "Provides legal information and document explanations, not legal advice."
    ),
    version="0.1.0",
    lifespan=lifespan,
)

# Configure CORS so the React frontend can call this backend using Fetch API.
app.add_middleware(
    CORSMiddleware,
    allow_origins=get_allowed_origins(),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["Content-Disposition"],
)

# Register Phase 3-9 API routes.
app.include_router(auth_router)
app.include_router(documents_router)
app.include_router(tools_router)
app.include_router(kb_router)

# Record privacy-safe legalease_* HTTP request counts and durations.
app.middleware("http")(legalease_http_metrics_middleware)

# Keep standard FastAPI Prometheus HTTP metrics enabled (without auto-exposing
# an unprotected /metrics route — our authenticated GET /metrics endpoint below serves all metrics).
Instrumentator(excluded_handlers=["/metrics"]).instrument(app)


@app.get("/metrics", include_in_schema=True, tags=["Monitoring"])
def prometheus_metrics(_auth: None = Depends(verify_metrics_auth)) -> Response:
    """
    Protected Prometheus metrics endpoint for Grafana Cloud scraping.
    Requires `Authorization: Bearer <METRICS_AUTH_TOKEN>`.
    Exposes zero document contents, user details, tokens, or secrets.
    """
    collect_system_metrics()
    return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)


@app.get("/")
def read_root() -> dict[str, str]:
    """Root welcome endpoint."""
    return {
        "message": "Welcome to LegalEase AI - Intelligent Legal Information Assistant.",
        "disclaimer": "Legal information, not legal advice.",
        "phase": "Phase 9 - Authentication & Multi-Format Upload (PDF, DOCX, OCR)",
    }


@app.get("/health")
def health_check() -> dict[str, object]:
    """
    Health check endpoint.

    Returns ONLY boolean configuration status for external services.
    Never returns actual API keys, secrets, or connection strings.
    Does NOT connect to external services during Phase 1.
    """
    groq_configured = is_configured("GROQ_API_KEY")
    langfuse_configured = is_configured("LANGFUSE_PUBLIC_KEY") and is_configured(
        "LANGFUSE_SECRET_KEY"
    )
    langfuse_url_configured = is_configured("LANGFUSE_HOST") or is_configured(
        "LANGFUSE_BASE_URL"
    )
    mongodb_configured = is_configured("MONGODB_URI")
    mongodb_database_configured = is_configured("MONGODB_DATABASE") or is_configured(
        "MONGODB_DB"
    )
    metrics_auth_configured = is_configured("METRICS_AUTH_TOKEN")
    set_health_status(True)

    return {
        "status": "ok",
        "service": "LegalEase AI Backend",
        "configuration": {
            "groq_configured": groq_configured,
            "langfuse_configured": langfuse_configured,
            "langfuse_url_configured": langfuse_url_configured,
            "mongodb_uri_configured": mongodb_configured,
            "mongodb_database_configured": mongodb_database_configured,
            "metrics_auth_configured": metrics_auth_configured,
        },
        "note": (
            "Boolean values indicate only whether environment variables are set. "
            "No external connections are tested in Phase 1/2."
        ),
    }
