"""
Phase 7 Legal Analysis, Contract Comparison, Drafting, Terms/FAQs & Reminders Service.

Uses strictly prescribed technologies:
- Groq Cloud API (configurable via GROQ_MODEL)
- Langfuse v5 metadata-only tracing (never logs raw confidential document bodies)
- Python standard library only (no unapproved third-party parsing packages)
"""

import json
import os
from groq import Groq, GroqError

from app.services.langfuse_service import get_langfuse_client
from app.services.summarization_service import (
    AIConfigError,
    AIServiceError,
    get_groq_client,
    get_groq_model,
)

MAX_COMPARE_CHARS_PER_DOC = 10000
MAX_TOOL_INPUT_CHARS = 16000
MAX_TOOL_OUTPUT_TOKENS = 2048

DISCLAIMER = "Legal information, not legal advice."

DRAFT_TEMPLATES: dict[str, dict[str, str]] = {
    "rental_notice": {
        "label": "Rental / Tenancy Notice",
        "description": "Formal notice regarding rent, repairs, deposit return, or vacating.",
    },
    "complaint_letter": {
        "label": "Simple Complaint Draft",
        "description": "Clear, polite complaint draft summarizing facts and requested resolution.",
    },
    "notice_response": {
        "label": "Response to Official Notice",
        "description": "Structured draft response acknowledging a notice for lawyer/human review.",
    },
    "payment_reminder": {
        "label": "Payment Reminder Letter",
        "description": "Professional reminder referencing an agreed amount and due date.",
    },
    "formal_request": {
        "label": "Formal Information / Action Request",
        "description": "General formal communication template for requesting documents or clarity.",
    },
}

_COMPARE_SYSTEM_PROMPT = """You are LegalEase AI, an intelligent legal information assistant comparing two versions of a document or agreement.

STRICT SAFETY AND ACCURACY RULES:
- Provide legal information and comparison explanations ONLY — never professional legal advice.
- Do NOT declare either document legally valid, binding, or enforceable.
- Do NOT guarantee legal outcomes or invent laws, acts, sections, or clauses.
- Only compare facts and wording that appear in Document A and Document B.
- Clearly note missing or unclear details as "Not stated in Document A/B."

FORMAT YOUR RESPONSE WITH THESE CLEAR MARKDOWN HEADINGS:
1. High-Level Summary of Differences
2. Key Clause & Term Changes (compare A vs B clearly)
3. Added or Removed Provisions
4. Missing or Unclear Information for Review
5. Checklist of Points Requiring Attention (for human/lawyer review)
6. Important Reminder: End with "Legal information, not legal advice."
"""

_DRAFT_SYSTEM_PROMPT = """You are LegalEase AI, assisting an ordinary user in preparing a clear, formal DRAFT letter or notice strictly from the user-provided details.

STRICT SAFETY AND ACCURACY RULES:
- Clearly mark the output at the top as: "DRAFT FOR REVIEW ONLY — Legal information, not legal advice."
- Use ONLY the facts provided by the user. Do NOT invent acts, statutory sections, court decisions, dates, addresses, amounts, or threats.
- Wherever a detail is missing (such as address, contract date, or reference number), insert a clear bracketed placeholder like [Insert Address] or [Insert Date].
- Keep tone respectful, factual, and clear.
- Do NOT claim the letter guarantees legal rights or outcomes; recommend review by a qualified lawyer before sending.
- End with: "Legal information, not legal advice."
"""

_TERMS_FAQ_SYSTEM_PROMPT = """You are LegalEase AI, explaining complex legal terminology and answering common questions based on the user's uploaded document.

STRICT SAFETY AND ACCURACY RULES:
- Provide legal information and plain-English education ONLY — never legal advice.
- Clearly separate document-derived facts from general terminology explanations.
- Do NOT invent acts, sections, clauses, or legal guarantees.
- End with: "Legal information, not legal advice."

FORMAT YOUR RESPONSE WITH THESE CLEAR MARKDOWN HEADINGS:
1. Key Legal Terms from This Document (simple English definition + brief practical example for each)
2. Commonly Confused Legal Terms (explain 2-4 pairs relevant to this type of document, clearly labeled as general explanations)
3. Frequently Asked Questions (5-7 practical FAQs grounded in the uploaded document; state "Not stated in the uploaded document" if missing)
4. Important Reminder: End with "Legal information, not legal advice."
"""

_INSIGHTS_SYSTEM_PROMPT = """You are LegalEase AI performing Phase 1 (Smart Document Risk & Attention Analysis) and Phase 2 (Important Dates & Deadline Extraction).

Analyze the uploaded legal document and return ONLY valid JSON with this exact schema:
{
  "document_type": "Short label (e.g., Rental Agreement, Employment Contract, Official Notice, Service Agreement, NDA, Unknown)",
  "confidence_note": "Brief reason based on wording in the document",
  "deadlines_and_renewals": [
    {
      "event_name": "e.g., Agreement Start Date | Agreement Expiry Date | Renewal Date | Payment Due Date | Notice Period | Response Deadline | Other Date",
      "extracted_date": "Exact date or timing wording from the document (NEVER invent a date; write 'Not stated / ambiguous' if unclear)",
      "related_clause": "Clause/section name where it appears",
      "source_page_number": 1,
      "importance": "high | medium | low",
      "is_ambiguous": false,
      "warning": "Empty string if clear; otherwise explain what is missing or ambiguous",
      "excerpt": "Short verbatim quote from the document"
    }
  ],
  "risk_indicators": [
    {
      "clause_name": "Topic/Clause (e.g., Payment Conditions, Security Deposit, Termination Conditions, Penalty Clauses, Renewal Conditions, Responsibilities of Parties, Ambiguous Wording, Missing Dates)",
      "status": "CLEAR | REVIEW REQUIRED | MISSING / UNCLEAR",
      "original_text": "Short verbatim quote from the document, or 'Not stated in the uploaded document.'",
      "page_number": 1,
      "reason": "Neutral explanation of why this clause is clear, needs attention, or is missing/unclear",
      "simple_explanation": "Plain-English explanation for an ordinary reader",
      "suggested_questions": ["Helpful follow-up question 1?", "Helpful follow-up question 2?"]
    }
  ]
}

STRICT RULES:
- Output ONLY raw JSON (no markdown fences, no commentary outside JSON).
- Use [[PAGE N]] markers inside the text to determine exact page_number / source_page_number. If no [[PAGE N]] markers exist, use 1 for present quotes and null for missing clauses.
- Inspect ALL of these core areas in risk_indicators: payment conditions, security deposit conditions, termination conditions, penalty clauses, renewal conditions, responsibilities of parties, ambiguous wording, and missing dates/details.
- Status MUST be strictly one of: "CLEAR", "REVIEW REQUIRED", or "MISSING / UNCLEAR".
- NEVER invent dates, amounts, clauses, acts, or sections not present in the document.
- If a date is missing or ambiguous, set is_ambiguous=true and explain clearly in warning.
- Do NOT claim that an agreement is legally invalid or that a clause is unenforceable.
- If no dates exist, return [] for deadlines_and_renewals.
"""


def _run_groq_with_trace(
    *,
    feature: str,
    trace_name: str,
    messages: list[dict[str, str]],
    metadata: dict[str, object],
    trace_input: dict[str, object],
    max_tokens: int = MAX_TOOL_OUTPUT_TOKENS,
    temperature: float = 0.2,
) -> dict[str, object]:
    """Shared Groq Cloud API wrapper with privacy-safe metadata-only Langfuse tracing."""
    api_key = os.getenv("GROQ_API_KEY", "").strip()
    if not api_key:
        raise AIConfigError("GROQ_API_KEY is not configured in backend/.env.")

    model = get_groq_model()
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
            max_tokens=max_tokens,
            temperature=temperature,
        )

    try:
        if langfuse_client is not None:
            try:
                with langfuse_client.start_as_current_observation(
                    name=trace_name,
                    as_type="generation",
                    model=model,
                    model_parameters={
                        "temperature": temperature,
                        "max_tokens": max_tokens,
                    },
                    input=trace_input,
                    metadata={**metadata, "feature": feature, "privacy_mode": "metadata_only"},
                ) as generation:
                    response = _call_groq()
                    content = (response.choices[0].message.content or "").strip()
                    usage = getattr(response, "usage", None)
                    usage_details = {}
                    if usage is not None:
                        p = getattr(usage, "prompt_tokens", None)
                        c = getattr(usage, "completion_tokens", None)
                        t = getattr(usage, "total_tokens", None)
                        if isinstance(p, int):
                            usage_details["input"] = p
                        if isinstance(c, int):
                            usage_details["output"] = c
                        if isinstance(t, int):
                            usage_details["total"] = t
                    generation.update(
                        output={"output_characters": len(content)},
                        usage_details=usage_details or None,
                    )
                    trace_id = langfuse_client.get_current_trace_id()
                    traced = True
                langfuse_client.flush()
            except GroqError:
                raise
            except Exception:
                response = _call_groq()
                content = (response.choices[0].message.content or "").strip()
                traced = False
        else:
            response = _call_groq()
            content = (response.choices[0].message.content or "").strip()
    except GroqError as exc:
        raise AIServiceError(
            "Groq Cloud API request failed. Please check GROQ_API_KEY, GROQ_MODEL, and network."
        ) from exc

    if not content:
        raise AIServiceError("The AI model returned an empty response. Please try again.")

    return {
        "content": content,
        "model": model,
        "traced": traced,
        "trace_id": trace_id,
    }


def detect_document_type_local(filename: str, text: str) -> str:
    """Quick local keyword-based document type hint (zero external calls)."""
    combined = f"{filename} {text[:3000]}".lower()
    if any(k in combined for k in ("landlord", "tenant", "lease", "rental", "security deposit", "rent")):
        return "Rental Agreement"
    if any(k in combined for k in ("employee", "employer", "salary", "probation", "employment")):
        return "Employment Contract"
    if any(k in combined for k in ("legal notice", "demand notice", "show cause", "official notice", "notice is hereby")):
        return "Official Notice"
    if any(k in combined for k in ("non-disclosure", "confidentiality", "nda")):
        return "NDA / Confidentiality Agreement"
    if any(k in combined for k in ("service provider", "client", "statement of work", "deliverables")):
        return "Service Agreement"
    if any(k in combined for k in ("invoice", "purchase order", "payment due")):
        return "Payment / Invoice Document"
    return "General Legal Document"


def compare_legal_documents(
    *,
    doc_a_id: str,
    doc_a_name: str,
    doc_a_text: str,
    doc_b_id: str,
    doc_b_name: str,
    doc_b_text: str,
) -> dict[str, object]:
    """Compare two uploaded documents via Groq Cloud API + metadata-only Langfuse."""
    trunc_a = len(doc_a_text) > MAX_COMPARE_CHARS_PER_DOC
    trunc_b = len(doc_b_text) > MAX_COMPARE_CHARS_PER_DOC
    excerpt_a = doc_a_text[:MAX_COMPARE_CHARS_PER_DOC]
    excerpt_b = doc_b_text[:MAX_COMPARE_CHARS_PER_DOC]

    user_prompt = (
        f"Document A Filename: {doc_a_name}\n"
        f"{'[Note: Document A truncated to first 10,000 characters.]' if trunc_a else ''}\n"
        f"--- DOCUMENT A START ---\n{excerpt_a}\n--- DOCUMENT A END ---\n\n"
        f"Document B Filename: {doc_b_name}\n"
        f"{'[Note: Document B truncated to first 10,000 characters.]' if trunc_b else ''}\n"
        f"--- DOCUMENT B START ---\n{excerpt_b}\n--- DOCUMENT B END ---\n\n"
        "Compare Document A and Document B clearly following all safety rules and headings."
    )

    result = _run_groq_with_trace(
        feature="phase7_contract_comparison",
        trace_name="legalease-compare-documents",
        messages=[
            {"role": "system", "content": _COMPARE_SYSTEM_PROMPT},
            {"role": "user", "content": user_prompt},
        ],
        trace_input={
            "doc_a_id": doc_a_id,
            "doc_b_id": doc_b_id,
            "doc_a_chars": len(excerpt_a),
            "doc_b_chars": len(excerpt_b),
            "truncated": trunc_a or trunc_b,
        },
        metadata={"doc_a_id": doc_a_id, "doc_b_id": doc_b_id},
    )

    return {
        "comparison": result["content"],
        "model": result["model"],
        "truncated": trunc_a or trunc_b,
        "traced": result["traced"],
        "trace_id": result["trace_id"],
    }


def generate_legal_draft(
    *,
    draft_type: str,
    subject: str,
    sender_name: str,
    recipient_name: str,
    key_facts: str,
    desired_outcome: str = "",
    reference_date: str = "",
    tone: str = "polite_formal",
) -> dict[str, object]:
    """Generate an editable draft legal notice/letter from user-provided details."""
    template = DRAFT_TEMPLATES.get(draft_type)
    if not template:
        allowed = ", ".join(DRAFT_TEMPLATES.keys())
        raise ValueError(f"Unsupported draft_type '{draft_type}'. Allowed: {allowed}.")

    user_prompt = (
        f"Template Type: {template['label']} ({template['description']})\n"
        f"Tone: {tone}\n"
        f"Subject: {subject.strip()}\n"
        f"Sender Name: {sender_name.strip()}\n"
        f"Recipient Name: {recipient_name.strip()}\n"
        f"Reference Date (if any): {reference_date.strip() or 'Not provided — use [Insert Date]'}\n"
        f"Key Facts Provided by User:\n{key_facts.strip()}\n\n"
        f"Requested Resolution / Outcome:\n{desired_outcome.strip() or 'Not specified — use [Insert Requested Action]'}\n\n"
        "Prepare a clear, editable draft using ONLY these facts and bracketed placeholders for missing details."
    )

    result = _run_groq_with_trace(
        feature="phase7_draft_assistant",
        trace_name="legalease-draft-letter",
        messages=[
            {"role": "system", "content": _DRAFT_SYSTEM_PROMPT},
            {"role": "user", "content": user_prompt},
        ],
        trace_input={
            "draft_type": draft_type,
            "tone": tone,
            "facts_characters": len(key_facts),
        },
        metadata={"draft_type": draft_type},
        temperature=0.3,
    )

    return {
        "draft_text": result["content"],
        "template_label": template["label"],
        "model": result["model"],
        "traced": result["traced"],
        "trace_id": result["trace_id"],
    }


def generate_terms_and_faqs(
    *,
    document_id: str,
    filename: str,
    text: str,
) -> dict[str, object]:
    """Explain legal terms with practical examples, confused terms, and FAQs."""
    truncated = len(text) > MAX_TOOL_INPUT_CHARS
    excerpt = text[:MAX_TOOL_INPUT_CHARS]

    user_prompt = (
        f"Filename: {filename}\n"
        f"{'[Note: Document truncated to first 16,000 characters.]' if truncated else ''}\n\n"
        f"{excerpt}"
    )

    result = _run_groq_with_trace(
        feature="phase7_terms_faqs",
        trace_name="legalease-terms-and-faqs",
        messages=[
            {"role": "system", "content": _TERMS_FAQ_SYSTEM_PROMPT},
            {"role": "user", "content": user_prompt},
        ],
        trace_input={
            "document_id": document_id,
            "filename": filename,
            "analyzed_characters": len(excerpt),
            "truncated": truncated,
        },
        metadata={"document_id": document_id},
    )

    return {
        "content": result["content"],
        "model": result["model"],
        "truncated": truncated,
        "traced": result["traced"],
        "trace_id": result["trace_id"],
    }


def _strip_json_fences(raw: str) -> str:
    cleaned = raw.strip()
    if cleaned.startswith("```"):
        lines = cleaned.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip().startswith("```"):
            lines = lines[:-1]
        cleaned = "\n".join(lines).strip()
    return cleaned


def _normalize_attention_status(raw_status: object, fallback_severity: object = "") -> str:
    val = str(raw_status or "").strip().upper()
    if val in {"CLEAR", "OK", "LOW"}:
        return "CLEAR"
    if val in {"MISSING / UNCLEAR", "MISSING", "UNCLEAR", "HIGH"}:
        return "MISSING / UNCLEAR"
    if val in {"REVIEW REQUIRED", "REVIEW", "MEDIUM"}:
        return "REVIEW REQUIRED"

    sev = str(fallback_severity or "").strip().lower()
    if sev == "high":
        return "MISSING / UNCLEAR"
    if sev == "low":
        return "CLEAR"
    return "REVIEW REQUIRED"


def _status_to_severity(status: str) -> str:
    if status == "MISSING / UNCLEAR":
        return "high"
    if status == "CLEAR":
        return "low"
    return "medium"


def _safe_page_number(raw_val: object) -> int | None:
    if isinstance(raw_val, bool) or raw_val is None:
        return None
    try:
        num = int(str(raw_val).strip())
        return num if num >= 1 else None
    except (ValueError, TypeError):
        return None


def extract_deadlines_and_risks(
    *,
    document_id: str,
    filename: str,
    text: str,
) -> dict[str, object]:
    """
    Phase 1 & Phase 2:
    - Smart risk & attention analysis (CLEAR / REVIEW REQUIRED / MISSING / UNCLEAR)
      with original text, page number, reason, simple explanation, and suggested questions.
    - Structured date & deadline extraction with ambiguity warnings and source page numbers.
    """
    truncated = len(text) > MAX_TOOL_INPUT_CHARS
    excerpt = text[:MAX_TOOL_INPUT_CHARS]

    user_prompt = (
        f"Filename: {filename}\n"
        f"Analyze the following text and return ONLY valid JSON matching the schema:\n\n{excerpt}"
    )

    result = _run_groq_with_trace(
        feature="phase1_2_risk_and_dates",
        trace_name="legalease-extract-insights",
        messages=[
            {"role": "system", "content": _INSIGHTS_SYSTEM_PROMPT},
            {"role": "user", "content": user_prompt},
        ],
        trace_input={
            "document_id": document_id,
            "filename": filename,
            "analyzed_characters": len(excerpt),
            "truncated": truncated,
        },
        metadata={"document_id": document_id},
        temperature=0.1,
    )

    raw_json = _strip_json_fences(str(result["content"]))
    fallback_type = detect_document_type_local(filename, text)
    try:
        parsed = json.loads(raw_json)
        if not isinstance(parsed, dict):
            raise ValueError("JSON root is not an object")
    except (json.JSONDecodeError, ValueError):
        parsed = {
            "document_type": fallback_type,
            "confidence_note": "Fallback keyword detection used because model output was not strict JSON.",
            "deadlines_and_renewals": [],
            "risk_indicators": [],
        }

    raw_deadlines = parsed.get("deadlines_and_renewals")
    if not isinstance(raw_deadlines, list):
        raw_deadlines = []
    raw_risks = parsed.get("risk_indicators")
    if not isinstance(raw_risks, list):
        raw_risks = []

    deadlines: list[dict[str, object]] = []
    for item in raw_deadlines:
        if not isinstance(item, dict):
            continue
        event_name = str(item.get("event_name") or item.get("label") or "Important Date").strip()
        extracted_date = str(
            item.get("extracted_date") or item.get("date_or_timing") or "Not stated / ambiguous"
        ).strip()
        warning = str(item.get("warning") or "").strip()
        is_ambiguous = bool(item.get("is_ambiguous", False)) or (
            "not stated" in extracted_date.lower() or "ambiguous" in extracted_date.lower()
        )
        deadlines.append(
            {
                # Backwards-compatible keys
                "label": event_name,
                "date_or_timing": extracted_date,
                "importance": str(item.get("importance") or "medium").lower(),
                "excerpt": str(item.get("excerpt") or ""),
                # Rich Phase 2 keys
                "event_name": event_name,
                "extracted_date": extracted_date,
                "related_clause": str(item.get("related_clause") or "General").strip(),
                "source_page_number": _safe_page_number(item.get("source_page_number") or item.get("page_number")),
                "is_ambiguous": is_ambiguous,
                "warning": warning or (
                    "Date is missing or ambiguous in the document — verify before setting a deadline."
                    if is_ambiguous
                    else ""
                ),
            }
        )

    risks: list[dict[str, object]] = []
    counts = {"clear": 0, "review_required": 0, "missing_unclear": 0}
    for item in raw_risks:
        if not isinstance(item, dict):
            continue
        status = _normalize_attention_status(item.get("status"), item.get("severity"))
        if status == "CLEAR":
            counts["clear"] += 1
        elif status == "MISSING / UNCLEAR":
            counts["missing_unclear"] += 1
        else:
            counts["review_required"] += 1

        clause_name = str(item.get("clause_name") or item.get("area") or "Clause Review").strip()
        reason = str(item.get("reason") or item.get("note") or "").strip()
        suggested = item.get("suggested_questions")
        if not isinstance(suggested, list):
            suggested = []

        risks.append(
            {
                # Backwards-compatible keys
                "area": clause_name,
                "severity": _status_to_severity(status),
                "note": reason,
                # Rich Phase 1 keys
                "clause_name": clause_name,
                "status": status,
                "original_text": str(
                    item.get("original_text") or "Not stated in the uploaded document."
                ).strip(),
                "page_number": _safe_page_number(item.get("page_number")),
                "reason": reason,
                "simple_explanation": str(item.get("simple_explanation") or reason).strip(),
                "suggested_questions": [str(q).strip() for q in suggested if str(q).strip()][:3],
            }
        )

    return {
        "document_type": str(parsed.get("document_type") or fallback_type),
        "confidence_note": str(parsed.get("confidence_note") or ""),
        "deadlines_and_renewals": deadlines,
        "risk_indicators": risks,
        "risk_summary": counts,
        "model": result["model"],
        "truncated": truncated,
        "traced": result["traced"],
        "trace_id": result["trace_id"],
    }
