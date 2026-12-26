"""Pydantic models for Phase 7 extended features."""

from pydantic import BaseModel


class CompareDocumentsRequest(BaseModel):
    doc_a_id: str
    doc_b_id: str
    consent: bool = False


class CompareDocumentsResponse(BaseModel):
    status: str
    doc_a_id: str
    doc_a_name: str
    doc_b_id: str
    doc_b_name: str
    comparison: str
    model: str
    truncated: bool
    traced: bool
    trace_id: str | None = None
    disclaimer: str


class DraftTemplateInfo(BaseModel):
    id: str
    label: str
    description: str


class DraftLetterRequest(BaseModel):
    draft_type: str
    subject: str
    sender_name: str
    recipient_name: str
    key_facts: str
    desired_outcome: str = ""
    reference_date: str = ""
    tone: str = "polite_formal"
    consent: bool = False


class UpdateDraftRequest(BaseModel):
    subject: str | None = None
    draft_text: str


class ExportDraftRequest(BaseModel):
    format: str  # "pdf", "docx", or "txt"
    subject: str = "Legal Draft"
    template_label: str = "Formal Draft"
    sender_name: str = ""
    recipient_name: str = ""
    draft_text: str


class DraftItemResponse(BaseModel):
    id: str
    draft_type: str
    template_label: str
    subject: str
    sender_name: str
    recipient_name: str
    draft_text: str
    model: str | None = None
    traced: bool = False
    created_at: str | None = None
    updated_at: str | None = None
    disclaimer: str


class DraftListResponse(BaseModel):
    status: str
    count: int
    drafts: list[DraftItemResponse]


class ConsentOnlyRequest(BaseModel):
    consent: bool = False


class TermsAndFaqResponse(BaseModel):
    status: str
    document_id: str
    filename: str
    content: str
    model: str
    truncated: bool
    traced: bool
    trace_id: str | None = None
    generated_at: str
    disclaimer: str


class DeadlineItem(BaseModel):
    label: str
    date_or_timing: str
    importance: str = "medium"
    excerpt: str = ""
    event_name: str | None = None
    extracted_date: str | None = None
    related_clause: str | None = None
    source_page_number: int | None = None
    is_ambiguous: bool = False
    warning: str = ""


class RiskIndicatorItem(BaseModel):
    area: str
    severity: str = "medium"
    note: str = ""
    clause_name: str | None = None
    status: str | None = None  # CLEAR | REVIEW REQUIRED | MISSING / UNCLEAR
    original_text: str | None = None
    page_number: int | None = None
    reason: str | None = None
    simple_explanation: str | None = None
    suggested_questions: list[str] = []


class DocumentInsightsResponse(BaseModel):
    status: str
    document_id: str
    filename: str
    document_type: str
    confidence_note: str
    deadlines_and_renewals: list[DeadlineItem]
    risk_indicators: list[RiskIndicatorItem]
    risk_summary: dict[str, int] = {}
    model: str
    truncated: bool
    traced: bool
    trace_id: str | None = None
    analyzed_at: str
    disclaimer: str
