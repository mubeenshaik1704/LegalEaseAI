"""
API routes for Phase 3 Document Upload & Management (.txt only).

Stores the raw file privately in backend/uploads/ and stores document metadata
plus extracted plain text in MongoDB Atlas. Never exposes secrets or raw
database error strings containing credentials.
"""

from datetime import datetime, timezone
from pathlib import Path
from bson import ObjectId
from bson.errors import InvalidId
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import Response
from pymongo.errors import PyMongoError

from app.database.mongodb import DatabaseConfigError, get_documents_collection
from app.services.auth_service import get_current_user
from app.models.document import (
    AskQuestionRequest,
    AskQuestionResponse,
    CitationItem,
    DocumentDeleteResponse,
    DocumentDetailResponse,
    DocumentListResponse,
    DocumentSummarizeResponse,
    DocumentSummary,
    DocumentUploadResponse,
    ExplainLanguageRequest,
    ExplainLanguageResponse,
    IndexDocumentResponse,
    LanguageExplanationItem,
    QAItem,
    SummarizeRequest,
)
from app.services.analysis_service import detect_document_type_local
from app.services.document_service import (
    UPLOAD_DIR,
    DocumentValidationError,
    remove_local_upload,
    sanitize_display_filename,
    save_upload_locally,
    validate_and_extract_document,
)
from app.services.language_service import (
    UnsupportedLanguageError,
    explain_text_in_language,
    normalize_language,
)
from app.services.rag_service import (
    IndexNotFoundError,
    answer_question_with_rag,
    build_faiss_index,
    remove_document_index,
)
from app.services.summarization_service import (
    AIConfigError,
    AIServiceError,
    summarize_legal_text,
)
from app.services.metrics_service import (
    observe_ai_duration,
    record_ai_failure,
    record_document_analysis,
    record_document_upload,
    record_summarization,
)
import time

DISCLAIMER = "Legal information, not legal advice."

router = APIRouter(prefix="/api/documents", tags=["Documents"])


def _parse_object_id(document_id: str) -> ObjectId:
    try:
        return ObjectId(document_id)
    except InvalidId as exc:
        raise HTTPException(status_code=400, detail="Invalid document ID format.") from exc


def _format_timestamp(value: object) -> str | None:
    if hasattr(value, "isoformat"):
        return value.isoformat()
    if isinstance(value, str):
        return value
    return None


@router.post("/upload", response_model=DocumentUploadResponse, status_code=201)
async def upload_document(
    file: UploadFile = File(...),
    current_user: dict[str, str] = Depends(get_current_user),
) -> DocumentUploadResponse:
    """Validate a .txt/.pdf/.docx/scanned image, extract text, save locally, and store in MongoDB."""
    display_name = sanitize_display_filename(file.filename)
    data = await file.read()

    try:
        text, extraction_method = validate_and_extract_document(display_name, data)
    except DocumentValidationError as exc:
        record_document_upload("validation_error", display_name)
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    stored_filename = save_upload_locally(data, display_name)
    uploaded_at = datetime.now(timezone.utc)
    content_type = file.content_type or "application/octet-stream"

    record = {
        "owner_id": current_user["id"],
        "filename": display_name,
        "stored_filename": stored_filename,
        "content_type": content_type,
        "size_bytes": len(data),
        "characters": len(text),
        "text": text,
        "extraction_method": extraction_method,
        "doc_type": detect_document_type_local(display_name, text),
        "uploaded_at": uploaded_at,
    }

    try:
        client, collection = get_documents_collection()
    except DatabaseConfigError as exc:
        remove_local_upload(stored_filename)
        record_document_upload("error", display_name)
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    try:
        result = collection.insert_one(record)
        doc_id = str(result.inserted_id)
    except PyMongoError as exc:
        # Roll back the local file if MongoDB insert fails so nothing is orphaned.
        remove_local_upload(stored_filename)
        record_document_upload("error", display_name)
        raise HTTPException(
            status_code=503,
            detail=(
                "Could not save document metadata to MongoDB Atlas. "
                "Please check your network, IP allowlist, and backend/.env settings."
            ),
        ) from exc
    finally:
        client.close()

    record_document_upload("success", display_name)

    return DocumentUploadResponse(
        status="ok",
        document_id=doc_id,
        filename=display_name,
        content_type=content_type,
        size_bytes=len(data),
        characters=len(text),
        extraction_method=extraction_method,
        preview=text[:400],
        uploaded_at=uploaded_at.isoformat(),
        disclaimer=DISCLAIMER,
    )


@router.get("", response_model=DocumentListResponse)
def list_documents(
    current_user: dict[str, str] = Depends(get_current_user),
) -> DocumentListResponse:
    """List uploaded documents belonging to the signed-in user."""
    try:
        client, collection = get_documents_collection()
    except DatabaseConfigError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    try:
        cursor = collection.find(
            {"owner_id": current_user["id"]},
            {"text": 0, "stored_filename": 0},
        ).sort("uploaded_at", -1)
        items = [
            DocumentSummary(
                id=str(row["_id"]),
                filename=row.get("filename") or "document.txt",
                content_type=row.get("content_type") or "text/plain",
                size_bytes=row.get("size_bytes", 0),
                characters=row.get("characters", 0),
                uploaded_at=_format_timestamp(row.get("uploaded_at")),
                has_summary=bool(row.get("summary")),
                has_index=bool(row.get("indexed_at") and row.get("chunk_count", 0) > 0),
                chunk_count=int(row.get("chunk_count", 0) or 0),
                doc_type=row.get("doc_type"),
                extraction_method=row.get("extraction_method"),
            )
            for row in cursor
        ]
        return DocumentListResponse(status="ok", count=len(items), documents=items)
    except PyMongoError as exc:
        raise HTTPException(
            status_code=503,
            detail=(
                "Could not load documents from MongoDB Atlas. "
                "Please check your network, IP allowlist, and backend/.env settings."
            ),
        ) from exc
    finally:
        client.close()


@router.get("/{document_id}", response_model=DocumentDetailResponse)
def get_document(
    document_id: str,
    current_user: dict[str, str] = Depends(get_current_user),
) -> DocumentDetailResponse:
    """Fetch a single uploaded document owned by the signed-in user."""
    oid = _parse_object_id(document_id)

    try:
        client, collection = get_documents_collection()
    except DatabaseConfigError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    try:
        doc = collection.find_one(
            {"_id": oid, "owner_id": current_user["id"]},
            {"stored_filename": 0},
        )
        if not doc:
            raise HTTPException(status_code=404, detail="Document not found.")

        qa_history = [
            QAItem(
                question=str(entry.get("question") or ""),
                answer=str(entry.get("answer") or ""),
                citations=[
                    CitationItem(**c) for c in (entry.get("citations") or [])
                ],
                model=entry.get("model"),
                traced=bool(entry.get("traced", False)),
                trace_id=entry.get("trace_id"),
                asked_at=_format_timestamp(entry.get("asked_at")),
            )
            for entry in (doc.get("qa_history") or [])
        ]

        language_explanations = [
            LanguageExplanationItem(
                language=str(entry.get("language") or ""),
                native_name=str(entry.get("native_name") or entry.get("language") or ""),
                explanation=str(entry.get("explanation") or ""),
                source_used=str(entry.get("source_used") or "document"),
                model=entry.get("model"),
                truncated=bool(entry.get("truncated", False)),
                traced=bool(entry.get("traced", False)),
                trace_id=entry.get("trace_id"),
                generated_at=_format_timestamp(entry.get("generated_at")),
            )
            for entry in (doc.get("language_explanations") or [])
        ]

        return DocumentDetailResponse(
            status="ok",
            id=str(doc["_id"]),
            filename=doc.get("filename") or "document.txt",
            content_type=doc.get("content_type") or "text/plain",
            size_bytes=doc.get("size_bytes", 0),
            characters=doc.get("characters", 0),
            text=doc.get("text", ""),
            uploaded_at=_format_timestamp(doc.get("uploaded_at")),
            summary=doc.get("summary"),
            summarized_at=_format_timestamp(doc.get("summarized_at")),
            summary_model=doc.get("summary_model"),
            summary_truncated=bool(doc.get("summary_truncated", False)),
            summary_traced=bool(doc.get("summary_traced", False)),
            summary_trace_id=doc.get("summary_trace_id"),
            indexed_at=_format_timestamp(doc.get("indexed_at")),
            chunk_count=int(doc.get("chunk_count", 0) or 0),
            embedding_model=doc.get("embedding_model"),
            qa_history=qa_history,
            language_explanations=language_explanations,
            terms_faqs=doc.get("terms_faqs"),
            terms_faqs_at=_format_timestamp(doc.get("terms_faqs_at")),
            doc_type=doc.get("doc_type"),
            extraction_method=doc.get("extraction_method"),
            deadlines_and_renewals=doc.get("deadlines_and_renewals") or [],
            risk_indicators=doc.get("risk_indicators") or [],
            insights_at=_format_timestamp(doc.get("insights_at")),
            disclaimer=DISCLAIMER,
        )
    except PyMongoError as exc:
        raise HTTPException(
            status_code=503,
            detail="Could not fetch document from MongoDB Atlas.",
        ) from exc
    finally:
        client.close()


@router.get("/{document_id}/download")
def download_document(
    document_id: str,
    current_user: dict[str, str] = Depends(get_current_user),
) -> Response:
    """Authorized download endpoint: serves raw file bytes only to the document owner."""
    oid = _parse_object_id(document_id)

    try:
        client, collection = get_documents_collection()
    except DatabaseConfigError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    try:
        doc = collection.find_one({"_id": oid, "owner_id": current_user["id"]})
        if not doc:
            raise HTTPException(status_code=404, detail="Document not found.")

        stored_name = Path(str(doc.get("stored_filename") or "")).name
        if not stored_name or stored_name == ".gitkeep":
            raise HTTPException(status_code=404, detail="Stored file is not available.")

        target_path = (UPLOAD_DIR / stored_name).resolve()
        if UPLOAD_DIR not in target_path.parents or not target_path.is_file():
            raise HTTPException(status_code=404, detail="Stored file is not available.")

        safe_download_name = sanitize_display_filename(doc.get("filename")).replace('"', "")
        media_type = str(doc.get("content_type") or "application/octet-stream")
        return Response(
            content=target_path.read_bytes(),
            media_type=media_type,
            headers={
                "Content-Disposition": f'attachment; filename="{safe_download_name}"',
                "X-Content-Type-Options": "nosniff",
                "Cache-Control": "private, no-store",
            },
        )
    except PyMongoError as exc:
        raise HTTPException(
            status_code=503,
            detail="Could not verify document ownership in MongoDB Atlas.",
        ) from exc
    finally:
        client.close()


@router.post("/{document_id}/summarize", response_model=DocumentSummarizeResponse)
def summarize_document(
    document_id: str,
    payload: SummarizeRequest,
    current_user: dict[str, str] = Depends(get_current_user),
) -> DocumentSummarizeResponse:
    """
    Generate a plain-English AI summary via Groq Cloud API with metadata-only
    Langfuse tracing. Requires explicit user consent before external transfer.
    """
    if not payload.consent:
        raise HTTPException(
            status_code=400,
            detail=(
                "Explicit consent is required before sending document text to "
                "Groq Cloud API for summarization."
            ),
        )

    oid = _parse_object_id(document_id)

    try:
        client, collection = get_documents_collection()
    except DatabaseConfigError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    try:
        doc = collection.find_one({"_id": oid, "owner_id": current_user["id"]})
        if not doc:
            raise HTTPException(status_code=404, detail="Document not found.")

        text = (doc.get("text") or "").strip()
        if not text:
            raise HTTPException(
                status_code=400,
                detail="This document has no extracted text to summarize.",
            )

        filename = doc.get("filename") or "document.txt"

        ai_started = time.perf_counter()
        try:
            ai_result = summarize_legal_text(
                document_id=document_id,
                filename=filename,
                text=text,
            )
        except AIConfigError as exc:
            record_summarization("error")
            record_ai_failure("summarize", "config_error")
            observe_ai_duration("summarize", "error", ai_started)
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        except AIServiceError as exc:
            record_summarization("error")
            record_ai_failure("summarize", "service_error")
            observe_ai_duration("summarize", "error", ai_started)
            raise HTTPException(status_code=502, detail=str(exc)) from exc

        record_summarization("success")
        observe_ai_duration("summarize", "success", ai_started)

        summarized_at = datetime.now(timezone.utc)
        collection.update_one(
            {"_id": oid, "owner_id": current_user["id"]},
            {
                "$set": {
                    "summary": ai_result["summary"],
                    "summarized_at": summarized_at,
                    "summary_model": ai_result["model"],
                    "summary_truncated": ai_result["truncated"],
                    "summary_traced": ai_result["traced"],
                    "summary_trace_id": ai_result["trace_id"],
                }
            },
        )

        return DocumentSummarizeResponse(
            status="ok",
            document_id=document_id,
            filename=filename,
            summary=str(ai_result["summary"]),
            model=str(ai_result["model"]),
            truncated=bool(ai_result["truncated"]),
            analyzed_characters=int(ai_result["analyzed_characters"]),
            traced=bool(ai_result["traced"]),
            trace_id=ai_result["trace_id"] if isinstance(ai_result["trace_id"], str) else None,
            summarized_at=summarized_at.isoformat(),
            disclaimer=DISCLAIMER,
        )
    except PyMongoError as exc:
        raise HTTPException(
            status_code=503,
            detail="Could not save the AI summary to MongoDB Atlas.",
        ) from exc
    finally:
        client.close()


@router.post("/{document_id}/index", response_model=IndexDocumentResponse)
def index_document(
    document_id: str,
    current_user: dict[str, str] = Depends(get_current_user),
) -> IndexDocumentResponse:
    """
    Chunk the uploaded document and build a local FAISS vector index using
    sentence-transformers/all-MiniLM-L6-v2. Runs locally (no text sent to Groq).
    """
    oid = _parse_object_id(document_id)

    try:
        client, collection = get_documents_collection()
    except DatabaseConfigError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    try:
        doc = collection.find_one({"_id": oid, "owner_id": current_user["id"]})
        if not doc:
            raise HTTPException(status_code=404, detail="Document not found.")

        text = (doc.get("text") or "").strip()
        if not text:
            raise HTTPException(
                status_code=400,
                detail="This document has no extracted text to index.",
            )

        idx_started = time.perf_counter()
        try:
            stats = build_faiss_index(
                document_id=document_id,
                text=text,
                owner_id=current_user["id"],
            )
        except ValueError as exc:
            record_document_analysis("rag_index", "error")
            record_ai_failure("rag_index", "validation_error")
            observe_ai_duration("rag_index", "error", idx_started)
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        record_document_analysis("rag_index", "success")
        observe_ai_duration("rag_index", "success", idx_started)

        indexed_at = datetime.now(timezone.utc)
        collection.update_one(
            {"_id": oid, "owner_id": current_user["id"]},
            {
                "$set": {
                    "indexed_at": indexed_at,
                    "chunk_count": stats["chunk_count"],
                    "embedding_model": stats["embedding_model"],
                    "embedding_dim": stats["embedding_dim"],
                }
            },
        )

        return IndexDocumentResponse(
            status="ok",
            document_id=document_id,
            filename=doc.get("filename") or "document.txt",
            chunk_count=int(stats["chunk_count"]),
            embedding_model=str(stats["embedding_model"]),
            embedding_dim=int(stats["embedding_dim"]),
            indexed_at=indexed_at.isoformat(),
        )
    except PyMongoError as exc:
        raise HTTPException(
            status_code=503,
            detail="Could not save FAISS index metadata to MongoDB Atlas.",
        ) from exc
    finally:
        client.close()


@router.post("/{document_id}/ask", response_model=AskQuestionResponse)
def ask_document(
    document_id: str,
    payload: AskQuestionRequest,
    current_user: dict[str, str] = Depends(get_current_user),
) -> AskQuestionResponse:
    """
    Answer a question using retrieved FAISS chunks, Groq Cloud API, and
    metadata-only Langfuse tracing. Requires explicit user consent.
    """
    if not payload.consent:
        raise HTTPException(
            status_code=400,
            detail=(
                "Explicit consent is required before sending retrieved document "
                "excerpts to Groq Cloud API."
            ),
        )

    question = (payload.question or "").strip()
    if not question:
        raise HTTPException(status_code=400, detail="Question cannot be empty.")

    oid = _parse_object_id(document_id)

    try:
        client, collection = get_documents_collection()
    except DatabaseConfigError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    try:
        doc = collection.find_one({"_id": oid, "owner_id": current_user["id"]})
        if not doc:
            raise HTTPException(status_code=404, detail="Document not found.")

        filename = doc.get("filename") or "document.txt"
        qa_history = doc.get("qa_history") or []

        rag_started = time.perf_counter()
        try:
            rag_result = answer_question_with_rag(
                document_id=document_id,
                filename=filename,
                question=question,
                qa_history=qa_history,
                owner_id=current_user["id"],
            )
        except IndexNotFoundError as exc:
            record_ai_failure("rag_qa", "index_missing")
            observe_ai_duration("rag_qa", "error", rag_started)
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except AIConfigError as exc:
            record_ai_failure("rag_qa", "config_error")
            observe_ai_duration("rag_qa", "error", rag_started)
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        except AIServiceError as exc:
            record_ai_failure("rag_qa", "service_error")
            observe_ai_duration("rag_qa", "error", rag_started)
            raise HTTPException(status_code=502, detail=str(exc)) from exc

        observe_ai_duration("rag_qa", "success", rag_started)

        asked_at = datetime.now(timezone.utc)
        qa_entry = {
            "question": question,
            "answer": str(rag_result["answer"]),
            "citations": rag_result["citations"],
            "model": str(rag_result["model"]),
            "traced": bool(rag_result["traced"]),
            "trace_id": rag_result["trace_id"],
            "asked_at": asked_at,
        }
        collection.update_one(
            {"_id": oid, "owner_id": current_user["id"]},
            {"$push": {"qa_history": qa_entry}},
        )

        return AskQuestionResponse(
            status="ok",
            document_id=document_id,
            filename=filename,
            question=question,
            answer=str(rag_result["answer"]),
            citations=[CitationItem(**c) for c in rag_result["citations"]],
            model=str(rag_result["model"]),
            traced=bool(rag_result["traced"]),
            trace_id=rag_result["trace_id"] if isinstance(rag_result["trace_id"], str) else None,
            asked_at=asked_at.isoformat(),
            disclaimer=DISCLAIMER,
        )
    except PyMongoError as exc:
        raise HTTPException(
            status_code=503,
            detail="Could not save the Q&A entry to MongoDB Atlas.",
        ) from exc
    finally:
        client.close()


@router.post("/{document_id}/explain", response_model=ExplainLanguageResponse)
def explain_document_language(
    document_id: str,
    payload: ExplainLanguageRequest,
    current_user: dict[str, str] = Depends(get_current_user),
) -> ExplainLanguageResponse:
    """
    Explain a document (or its saved AI summary) in English, Telugu, Hindi,
    Tamil, or Kannada using Groq Cloud API and metadata-only Langfuse tracing.
    Requires explicit user consent.
    """
    if not payload.consent:
        raise HTTPException(
            status_code=400,
            detail=(
                "Explicit consent is required before sending document text to "
                "Groq Cloud API for regional language explanation."
            ),
        )

    try:
        canonical_language = normalize_language(payload.language)
    except UnsupportedLanguageError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    source_pref = (payload.source or "auto").strip().lower()
    if source_pref not in {"auto", "summary", "document"}:
        raise HTTPException(
            status_code=400,
            detail="Invalid source option. Choose 'auto', 'summary', or 'document'.",
        )

    oid = _parse_object_id(document_id)

    try:
        client, collection = get_documents_collection()
    except DatabaseConfigError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    try:
        doc = collection.find_one({"_id": oid, "owner_id": current_user["id"]})
        if not doc:
            raise HTTPException(status_code=404, detail="Document not found.")

        summary_text = (doc.get("summary") or "").strip()
        raw_text = (doc.get("text") or "").strip()

        if source_pref == "summary":
            if not summary_text:
                raise HTTPException(
                    status_code=400,
                    detail="No saved AI summary exists yet. Generate a summary or choose 'document' source.",
                )
            text_to_explain = summary_text
            source_used = "summary"
        elif source_pref == "document":
            if not raw_text:
                raise HTTPException(
                    status_code=400,
                    detail="This document has no extracted text to explain.",
                )
            text_to_explain = raw_text
            source_used = "document"
        else:
            if summary_text:
                text_to_explain = summary_text
                source_used = "summary"
            elif raw_text:
                text_to_explain = raw_text
                source_used = "document"
            else:
                raise HTTPException(
                    status_code=400,
                    detail="This document has no readable text or summary to explain.",
                )

        filename = doc.get("filename") or "document.txt"

        exp_started = time.perf_counter()
        try:
            result = explain_text_in_language(
                document_id=document_id,
                filename=filename,
                text=text_to_explain,
                language=canonical_language,
                source_used=source_used,
            )
        except AIConfigError as exc:
            record_document_analysis("language_explain", "error")
            record_ai_failure("language_explain", "config_error")
            observe_ai_duration("language_explain", "error", exp_started)
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        except AIServiceError as exc:
            record_document_analysis("language_explain", "error")
            record_ai_failure("language_explain", "service_error")
            observe_ai_duration("language_explain", "error", exp_started)
            raise HTTPException(status_code=502, detail=str(exc)) from exc

        record_document_analysis("language_explain", "success")
        observe_ai_duration("language_explain", "success", exp_started)

        generated_at = datetime.now(timezone.utc)
        new_entry = {
            "language": str(result["language"]),
            "native_name": str(result["native_name"]),
            "explanation": str(result["explanation"]),
            "source_used": str(result["source_used"]),
            "model": str(result["model"]),
            "truncated": bool(result["truncated"]),
            "traced": bool(result["traced"]),
            "trace_id": result["trace_id"],
            "generated_at": generated_at,
        }

        existing = [
            e
            for e in (doc.get("language_explanations") or [])
            if str(e.get("language") or "").lower() != canonical_language.lower()
        ]
        existing.append(new_entry)
        collection.update_one(
            {"_id": oid, "owner_id": current_user["id"]},
            {"$set": {"language_explanations": existing}},
        )

        return ExplainLanguageResponse(
            status="ok",
            document_id=document_id,
            filename=filename,
            language=str(result["language"]),
            native_name=str(result["native_name"]),
            explanation=str(result["explanation"]),
            source_used=str(result["source_used"]),
            model=str(result["model"]),
            truncated=bool(result["truncated"]),
            analyzed_characters=int(result["analyzed_characters"]),
            traced=bool(result["traced"]),
            trace_id=result["trace_id"] if isinstance(result["trace_id"], str) else None,
            generated_at=generated_at.isoformat(),
            disclaimer=DISCLAIMER,
        )
    except PyMongoError as exc:
        raise HTTPException(
            status_code=503,
            detail="Could not save the language explanation to MongoDB Atlas.",
        ) from exc
    finally:
        client.close()


@router.delete("/{document_id}", response_model=DocumentDeleteResponse)
def delete_document(
    document_id: str,
    current_user: dict[str, str] = Depends(get_current_user),
) -> DocumentDeleteResponse:
    """Delete a document owned by the signed-in user and remove its local file and FAISS index."""
    oid = _parse_object_id(document_id)

    try:
        client, collection = get_documents_collection()
    except DatabaseConfigError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    try:
        doc = collection.find_one({"_id": oid, "owner_id": current_user["id"]})
        if not doc:
            raise HTTPException(status_code=404, detail="Document not found.")

        stored_filename = doc.get("stored_filename")
        collection.delete_one({"_id": oid, "owner_id": current_user["id"]})
        local_removed = remove_local_upload(stored_filename)
        index_removed = remove_document_index(document_id)

        return DocumentDeleteResponse(
            status="ok",
            deleted_id=document_id,
            local_file_removed=local_removed,
            index_removed=index_removed,
        )
    except PyMongoError as exc:
        raise HTTPException(
            status_code=503,
            detail="Could not delete document from MongoDB Atlas.",
        ) from exc
    finally:
        client.close()
