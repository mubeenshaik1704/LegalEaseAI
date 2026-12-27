"""
Safe Langfuse v5 tracing helper for LegalEase AI.

Supports both LANGFUSE_HOST and LANGFUSE_BASE_URL environment variables.
Privacy note: callers should pass metadata/counts and summary metrics instead
of full confidential legal document bodies.
"""

import os
from functools import lru_cache


def _get_langfuse_base_url() -> str:
    host = os.getenv("LANGFUSE_HOST", "").strip()
    if host:
        return host
    base_url = os.getenv("LANGFUSE_BASE_URL", "").strip()
    if base_url:
        return base_url
    return "https://cloud.langfuse.com"


def is_langfuse_configured() -> bool:
    """Return True if both Langfuse public and secret keys are present."""
    pub = os.getenv("LANGFUSE_PUBLIC_KEY", "").strip()
    sec = os.getenv("LANGFUSE_SECRET_KEY", "").strip()
    return bool(pub and sec)


@lru_cache(maxsize=1)
def get_langfuse_client():
    """
    Lazily import and cache a Langfuse client when keys are configured.
    Deferring the SDK import saves ~2s on FastAPI cold start.
    Returns None if Langfuse is not configured.
    """
    if not is_langfuse_configured():
        return None

    from langfuse import Langfuse

    return Langfuse(
        public_key=os.getenv("LANGFUSE_PUBLIC_KEY", "").strip(),
        secret_key=os.getenv("LANGFUSE_SECRET_KEY", "").strip(),
        base_url=_get_langfuse_base_url(),
    )
