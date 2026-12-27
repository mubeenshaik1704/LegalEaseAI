"""
Phase 6 Regional Language Explanations Service.

Provides simple, accessible explanations of uploaded legal documents (or their
saved AI summaries) in English, Telugu, Hindi, Tamil, and Kannada using the
Groq Cloud API and metadata-only Langfuse tracing.
"""

import os
from groq import Groq, GroqError

from app.services.langfuse_service import get_langfuse_client
from app.services.summarization_service import (
    AIConfigError,
    AIServiceError,
    MAX_SUMMARY_INPUT_CHARS,
    get_groq_client,
    get_groq_model,
)

MAX_EXPLAIN_OUTPUT_TOKENS = 2048

SUPPORTED_LANGUAGES: dict[str, dict[str, str]] = {
    "English": {"native": "English", "disclaimer": "Legal information, not legal advice."},
    "Telugu": {
        "native": "తెలుగు",
        "disclaimer": "ఇది కేవలం చట్టపరమైన సమాచారం మాత్రమే, చట్టపరమైన సలహా కాదు. (Legal information, not legal advice.)",
    },
    "Hindi": {
        "native": "हिन्दी",
        "disclaimer": "यह केवल कानूनी जानकारी है, कानूनी सलाह नहीं। (Legal information, not legal advice.)",
    },
    "Tamil": {
        "native": "தமிழ்",
        "disclaimer": "இது சட்டத் தகவல் மட்டுமே, சட்ட ஆலோசனை அல்ல. (Legal information, not legal advice.)",
    },
    "Kannada": {
        "native": "ಕನ್ನಡ",
        "disclaimer": "ಇದು ಕಾನೂನು ಮಾಹಿತಿ ಮಾತ್ರ, ಕಾನೂನು ಸಲಹೆ ಅಲ್ಲ. (Legal information, not legal advice.)",
    },
}


class UnsupportedLanguageError(ValueError):
    """Raised when an unapproved or unsupported target language is requested."""


def normalize_language(language: str) -> str:
    """Match a requested language name case-insensitively against SUPPORTED_LANGUAGES."""
    cleaned = (language or "").strip().lower()
    for canonical in SUPPORTED_LANGUAGES:
        if canonical.lower() == cleaned:
            return canonical
    allowed = ", ".join(SUPPORTED_LANGUAGES.keys())
    raise UnsupportedLanguageError(
        f"Unsupported language '{language}'. Supported languages are: {allowed}."
    )


def _build_system_prompt(language: str) -> str:
    info = SUPPORTED_LANGUAGES[language]
    native = info["native"]
    local_disclaimer = info["disclaimer"]

    return (
        f"You are LegalEase AI, an intelligent legal information assistant helping ordinary "
        f"users understand legal documents in simple, everyday {language} ({native}).\n\n"
        "STRICT SAFETY AND ACCURACY RULES:\n"
        f"- Write the entire explanation clearly in simple {language} ({native}).\n"
        "- Preserve exact numbers, currency amounts, dates, deadlines, percentages, and party names accurately.\n"
        "- When referring to technical legal terms, keep the original English term in parentheses the first time it appears so the user can match it to their document.\n"
        "- Provide legal information and plain-language explanations ONLY — never professional legal advice.\n"
        "- Do NOT determine legal validity, guarantee outcomes, or replace a qualified lawyer.\n"
        "- Do NOT invent acts, sections, clauses, court decisions, or facts not present in the provided text.\n"
        "- If a detail (like a deadline, penalty, or payment amount) is not mentioned, explicitly state that it is not mentioned in the provided text.\n\n"
        "SUGGESTED STRUCTURE:\n"
        "1. Simple Overview (what this document is about)\n"
        "2. Key Points, Obligations & Deadlines\n"
        "3. Important Legal Terms Explained Simply\n"
        "4. Practical Things to Verify with a Qualified Lawyer (if needed)\n"
        f"5. End with: {local_disclaimer}\n"
    )


def explain_text_in_language(
    *,
    document_id: str,
    filename: str,
    text: str,
    language: str,
    source_used: str,
) -> dict[str, object]:
    """
    Generate a regional-language explanation via Groq Cloud API with
    privacy-safe metadata-only Langfuse tracing.
    """
    canonical_language = normalize_language(language)

    api_key = os.getenv("GROQ_API_KEY", "").strip()
    if not api_key:
        raise AIConfigError("GROQ_API_KEY is not configured in backend/.env.")

    model = get_groq_model()
    truncated = len(text) > MAX_SUMMARY_INPUT_CHARS
    excerpt = text[:MAX_SUMMARY_INPUT_CHARS]

    truncation_note = ""
    if truncated:
        truncation_note = (
            f"\n[Note: Only the first {MAX_SUMMARY_INPUT_CHARS} characters were provided.]\n"
        )

    user_prompt = (
        f"Filename: {filename}\n"
        f"Source type: {source_used}\n"
        f"Target language: {canonical_language} ({SUPPORTED_LANGUAGES[canonical_language]['native']})\n"
        f"{truncation_note}\n"
        "Explain the following content in simple language following all safety rules:\n\n"
        f"{excerpt}"
    )

    messages = [
        {"role": "system", "content": _build_system_prompt(canonical_language)},
        {"role": "user", "content": user_prompt},
    ]

    client = get_groq_client(api_key, Groq)
    langfuse_client = None
    trace_id: str | None = None
    traced = False

    try:
        langfuse_client = get_langfuse_client()
    except Exception:
        langfuse_client = None

    def _call_groq():
        return client.chat.completions.create(
            model=model,
            messages=messages,
            max_tokens=MAX_EXPLAIN_OUTPUT_TOKENS,
            temperature=0.2,
        )

    try:
        if langfuse_client is not None:
            try:
                with langfuse_client.start_as_current_observation(
                    name="legalease-regional-explanation",
                    as_type="generation",
                    model=model,
                    model_parameters={
                        "temperature": 0.2,
                        "max_tokens": MAX_EXPLAIN_OUTPUT_TOKENS,
                    },
                    # Privacy-safe metadata only (no raw private text sent to Langfuse).
                    input={
                        "document_id": document_id,
                        "filename": filename,
                        "target_language": canonical_language,
                        "source_used": source_used,
                        "original_characters": len(text),
                        "analyzed_characters": len(excerpt),
                        "truncated": truncated,
                    },
                    metadata={
                        "feature": "phase6_regional_language",
                        "document_id": document_id,
                        "language": canonical_language,
                        "privacy_mode": "metadata_only",
                    },
                ) as generation:
                    response = _call_groq()
                    explanation_text = (response.choices[0].message.content or "").strip()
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
                        output={"explanation_characters": len(explanation_text)},
                        usage_details=usage_details or None,
                    )
                    trace_id = langfuse_client.get_current_trace_id()
                    traced = True
                langfuse_client.flush()
            except GroqError:
                raise
            except Exception:
                response = _call_groq()
                explanation_text = (response.choices[0].message.content or "").strip()
                traced = False
        else:
            response = _call_groq()
            explanation_text = (response.choices[0].message.content or "").strip()
    except GroqError as exc:
        raise AIServiceError(
            "Groq Cloud API could not generate the explanation right now. "
            "Please check GROQ_API_KEY, GROQ_MODEL, and your network connection."
        ) from exc

    if not explanation_text:
        raise AIServiceError(
            "The AI model returned an empty explanation. Please try again."
        )

    return {
        "language": canonical_language,
        "native_name": SUPPORTED_LANGUAGES[canonical_language]["native"],
        "explanation": explanation_text,
        "source_used": source_used,
        "model": model,
        "truncated": truncated,
        "analyzed_characters": len(excerpt),
        "traced": traced,
        "trace_id": trace_id,
    }
