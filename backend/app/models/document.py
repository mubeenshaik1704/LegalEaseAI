"""Pydantic response schemas for Phase 3 document upload endpoints."""

from pydantic import BaseModel


class DocumentUploadResponse(BaseModel):
    status: str
    document_id: str
    filename: str
    content_type: str
    size_bytes: int
    characters: int
    extraction_method: str = "text_utf8"
    preview: str
    uploaded_at: str
    disclaimer: str


class DocumentSummary(BaseModel):
    id: str
    filename: str
    content_type: str
    size_bytes: int
    characters: int
    uploaded_at: str | None
    has_summary: bool = False
    has_index: bool = False
    chunk_count: int = 0
    doc_type: str | None = None
    extraction_method: str | None = None


class DocumentListResponse(BaseModel):
    status: str
    count: int
    documents: list[DocumentSummary]


class CitationItem(BaseModel):
    chunk_id: int
    score: float
    start_char: int
    end_char: int
    text: str


class QAItem(BaseModel):
    question: str
    answer: str
    citations: list[CitationItem] = []
    model: str | None = None
    traced: bool = False
    trace_id: str | None = None
    asked_at: str | None = None


class LanguageExplanationItem(BaseModel):
    language: str
    native_name: str
    explanation: str
    source_used: str
    model: str | None = None
    truncated: bool = False
    traced: bool = False
    trace_id: str | None = None
    generated_at: str | None = None


class DocumentDetailResponse(BaseModel):
    status: str
    id: str
    filename: str
    content_type: str
    size_bytes: int
    characters: int
    text: str
    uploaded_at: str | None
    summary: str | None = None
    summarized_at: str | None = None
    summary_model: str | None = None
    summary_truncated: bool = False
    summary_traced: bool = False
    summary_trace_id: str | None = None
    indexed_at: str | None = None
    chunk_count: int = 0
    embedding_model: str | None = None
    qa_history: list[QAItem] = []
    language_explanations: list[LanguageExplanationItem] = []
    terms_faqs: str | None = None
    terms_faqs_at: str | None = None
    doc_type: str | None = None
    extraction_method: str | None = None
    deadlines_and_renewals: list[dict[str, object]] = []
    risk_indicators: list[dict[str, object]] = []
    insights_at: str | None = None
    disclaimer: str


class SummarizeRequest(BaseModel):
    consent: bool = False


class DocumentSummarizeResponse(BaseModel):
    status: str
    document_id: str
    filename: str
    summary: str
    model: str
    truncated: bool
    analyzed_characters: int
    traced: bool
    trace_id: str | None = None
    summarized_at: str
    disclaimer: str


class IndexDocumentResponse(BaseModel):
    status: str
    document_id: str
    filename: str
    chunk_count: int
    embedding_model: str
    embedding_dim: int
    indexed_at: str


class AskQuestionRequest(BaseModel):
    question: str
    consent: bool = False


class AskQuestionResponse(BaseModel):
    status: str
    document_id: str
    filename: str
    question: str
    answer: str
    citations: list[CitationItem]
    model: str
    traced: bool
    trace_id: str | None = None
    asked_at: str
    disclaimer: str


class ExplainLanguageRequest(BaseModel):
    language: str
    source: str = "auto"  # "auto" (prefers saved summary), "summary", or "document"
    consent: bool = False


class ExplainLanguageResponse(BaseModel):
    status: str
    document_id: str
    filename: str
    language: str
    native_name: str
    explanation: str
    source_used: str
    model: str
    truncated: bool
    analyzed_characters: int
    traced: bool
    trace_id: str | None = None
    generated_at: str
    disclaimer: str


class DocumentDeleteResponse(BaseModel):
    status: str
    deleted_id: str
    local_file_removed: bool
    index_removed: bool = False
