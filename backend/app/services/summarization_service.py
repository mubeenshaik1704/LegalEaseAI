"""
Phase 4 AI Legal Document Summarization Service.

Uses the Groq Cloud API (configurable via GROQ_MODEL) and optional Langfuse v5
tracing. Strictly grounds responses in the uploaded document text and enforces
legal safety guidelines (legal information, not legal advice).
"""

import os
import threading
from groq import Groq, GroqError

from app.services.langfuse_service import get_langfuse_client

_groq_lock = threading.Lock()
_groq_clients: dict[tuple[object, str], object] = {}


def get_groq_client(api_key: str, groq_cls=None):
    """
    Reuse a persistent Groq HTTP/TLS client per (class, api_key) to avoid
    re-creating httpx pools on every AI request. Safe with test monkeypatching
    because a custom/fake class gets its own key (or is constructed fresh if not
    the real Groq SDK class).
    """
    cls = groq_cls if groq_cls is not None else Groq
    if cls is not Groq:
        return cls(api_key=api_key)
    key = (cls, api_key)
    with _groq_lock:
        if key not in _groq_clients:
            _groq_clients[key] = cls(api_key=api_key)
        return _groq_clients[key]

DEFAULT_GROQ_MODEL = "openai/gpt-oss-20b"
MAX_SUMMARY_INPUT_CHARS = 16000
MAX_SUMMARY_OUTPUT_TOKENS = 2048

SYSTEM_PROMPT = """You are LegalEase AI, an intelligent legal information assistant helping ordinary readers understand complex legal documents in plain English.

STRICT SAFETY AND ACCURACY RULES:
- Provide legal information and plain-English explanations ONLY — never professional legal advice.
- Do NOT claim to determine whether the document is legally valid or enforceable.
- Do NOT guarantee legal outcomes or tell the user what legal action they must take.
- Do NOT replace a qualified lawyer.
- Do NOT invent acts, laws, sections, clauses, dates, amounts, court decisions, or references that are not in the document.
- If a detail (such as a deadline, penalty, or payment term) is not stated in the document, explicitly write: "Not stated in the uploaded document."
- Clearly distinguish information directly derived from the document from general background explanations.

FORMAT YOUR RESPONSE WITH THESE CLEAR MARKDOWN HEADINGS:
1. Plain-English Overview
2. Parties Involved
3. Key Clauses and Obligations
4. Payment Terms, Penalties, and Deadlines
5. Risk Indicators for Human Review (note clauses a qualified lawyer should review; do not declare validity)
6. Key Legal Terms Explained Simply (explain jargon found in this document; label general explanations clearly)
7. Important Reminder: End with "Legal information, not legal advice."
"""


class AIConfigError(RuntimeError):
    """Raised when Groq API configuration is missing."""


class AIServiceError(RuntimeError):
    """Raised when Groq Cloud API fails to generate a summary."""


def get_groq_model() -> str:
    """Return the configured Groq model name."""
    model = os.getenv("GROQ_MODEL", "").strip()
    return model or DEFAULT_GROQ_MODEL


def _build_user_prompt(filename: str, document_text: str, truncated: bool) -> str:
    truncation_note = ""
    if truncated:
        truncation_note = (
            f"\n[Note: Only the first {MAX_SUMMARY_INPUT_CHARS} characters of this "
            "document were provided for this summary.]\n"
        )
    return (
        f"Filename: {filename}\n"
        f"{truncation_note}\n"
        "Summarize the following document strictly following the safety rules and headings:\n\n"
        f"{document_text}"
    )


def summarize_legal_text(
    *,
    document_id: str,
    filename: str,
    text: str,
) -> dict[str, object]:
    """
    Generate a structured plain-English summary using Groq Cloud API and record
    privacy-safe metadata in Langfuse (never logs full raw document text).
    """
    api_key = os.getenv("GROQ_API_KEY", "").strip()
    if not api_key:
        raise AIConfigError("GROQ_API_KEY is not configured in backend/.env.")

    model = get_groq_model()
    truncated = len(text) > MAX_SUMMARY_INPUT_CHARS
    excerpt = text[:MAX_SUMMARY_INPUT_CHARS]
    user_prompt = _build_user_prompt(filename, excerpt, truncated)

    client = get_groq_client(api_key, Groq)
    langfuse_client = None
    trace_id: str | None = None
    traced = False

    try:
        langfuse_client = get_langfuse_client()
    except Exception:
        # Tracing failures must never block the user's summarization request.
        langfuse_client = None

    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": user_prompt},
    ]

    def _call_groq():
        return client.chat.completions.create(
            model=model,
            messages=messages,
            max_tokens=MAX_SUMMARY_OUTPUT_TOKENS,
            temperature=0.2,
        )

    try:
        if langfuse_client is not None:
            try:
                with langfuse_client.start_as_current_observation(
                    name="legalease-summarize-document",
                    as_type="generation",
                    model=model,
                    model_parameters={
                        "temperature": 0.2,
                        "max_tokens": MAX_SUMMARY_OUTPUT_TOKENS,
                    },
                    # Privacy-safe input metadata only (no full document body sent to Langfuse).
                    input={
                        "document_id": document_id,
                        "filename": filename,
                        "original_characters": len(text),
                        "analyzed_characters": len(excerpt),
                        "truncated": truncated,
                    },
                    metadata={
                        "feature": "phase4_summarization",
                        "document_id": document_id,
                        "privacy_mode": "metadata_only",
                    },
                ) as generation:
                    response = _call_groq()
                    summary_text = (response.choices[0].message.content or "").strip()
                    usage = getattr(response, "usage", None)
                    usage_details = {}
                    if usage is not None:
                        prompt_tokens = getattr(usage, "prompt_tokens", None)
                        completion_tokens = getattr(usage, "completion_tokens", None)
                        total_tokens = getattr(usage, "total_tokens", None)
                        if isinstance(prompt_tokens, int):
                            usage_details["input"] = prompt_tokens
                        if isinstance(completion_tokens, int):
                            usage_details["output"] = completion_tokens
                        if isinstance(total_tokens, int):
                            usage_details["total"] = total_tokens

                    generation.update(
                        output={"summary_characters": len(summary_text)},
                        usage_details=usage_details or None,
                    )
                    trace_id = langfuse_client.get_current_trace_id()
                    traced = True
                langfuse_client.flush()
            except GroqError:
                raise
            except Exception:
                # If Langfuse tracing throws, still proceed safely with Groq alone.
                response = _call_groq()
                summary_text = (response.choices[0].message.content or "").strip()
                traced = False
        else:
            response = _call_groq()
            summary_text = (response.choices[0].message.content or "").strip()
    except GroqError as exc:
        raise AIServiceError(
            "Groq Cloud API could not generate a summary right now. "
            "Please check GROQ_API_KEY, GROQ_MODEL, and your network connection."
        ) from exc

    if not summary_text:
        raise AIServiceError(
            "The AI model returned an empty summary. Please try again."
        )

    return {
        "summary": summary_text,
        "model": model,
        "truncated": truncated,
        "analyzed_characters": len(excerpt),
        "traced": traced,
        "trace_id": trace_id,
    }
