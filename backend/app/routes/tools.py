"""
API routes for Phase 7 Extended Features:
- Contract & Agreement Comparison
- Legal Notice & Letter Drafting Assistant (with save, edit & list)
- Legal Terminology Explainer, Practical Examples & FAQs
- Document Type Classification, Deadline/Renewal Reminders & Risk Indicators
"""

from datetime import datetime, timezone
from bson import ObjectId
from bson.errors import InvalidId
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from pymongo.errors import PyMongoError

from app.database.mongodb import DatabaseConfigError, get_database_name, get_mongo_client
from app.services.auth_service import get_current_user
from app.models.tools import (
    CompareDocumentsRequest,
    CompareDocumentsResponse,
    ConsentOnlyRequest,
    DeadlineItem,
    DocumentInsightsResponse,
    DraftItemResponse,
    DraftLetterRequest,
    DraftListResponse,
    DraftTemplateInfo,
    ExportDraftRequest,
    RiskIndicatorItem,
    TermsAndFaqResponse,
    UpdateDraftRequest,
)
from app.services.analysis_service import (
    DISCLAIMER,
    DRAFT_TEMPLATES,
    compare_legal_documents,
    extract_deadlines_and_risks,
    generate_legal_draft,
    generate_terms_and_faqs,
)
from app.services.draft_export_service import (
    build_safe_export_filename,
    export_draft_as_docx,
    export_draft_as_pdf,
    export_draft_as_txt,
)
import time
from app.services.metrics_service import (
    observe_ai_duration,
    record_ai_failure,
    record_document_analysis,
)
from app.services.summarization_service import AIConfigError, AIServiceError

router = APIRouter(prefix="/api/tools", tags=["Legal Tools"])


def _parse_oid(raw_id: str, label: str = "ID") -> ObjectId:
    try:
        return ObjectId(raw_id)
    except InvalidId as exc:
        raise HTTPException(status_code=400, detail=f"Invalid {label} format.") from exc


def _fmt_ts(value: object) -> str | None:
    if hasattr(value, "isoformat"):
        return value.isoformat()
    if isinstance(value, str):
        return value
    return None


def _get_collections():
    client = get_mongo_client()
    db = client[get_database_name()]
    return client, db["documents"], db["drafts"]


@router.get("/draft-templates", response_model=list[DraftTemplateInfo])
def list_draft_templates() -> list[DraftTemplateInfo]:
    """List supported formal draft letter/notice templates."""
    return [
        DraftTemplateInfo(id=k, label=v["label"], description=v["description"])
        for k, v in DRAFT_TEMPLATES.items()
    ]


@router.post("/compare", response_model=CompareDocumentsResponse)
def compare_documents(
    payload: CompareDocumentsRequest,
    current_user: dict[str, str] = Depends(get_current_user),
) -> CompareDocumentsResponse:
    """Compare two uploaded documents side-by-side via Groq Cloud API."""
    if not payload.consent:
        raise HTTPException(
            status_code=400,
            detail="Explicit consent is required before sending documents to Groq Cloud API for comparison.",
        )
    if payload.doc_a_id == payload.doc_b_id:
        raise HTTPException(
            status_code=400,
            detail="Please choose two different documents to compare.",
        )

    oid_a = _parse_oid(payload.doc_a_id, "doc_a_id")
    oid_b = _parse_oid(payload.doc_b_id, "doc_b_id")

    try:
        client, docs_col, _ = _get_collections()
    except DatabaseConfigError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    try:
        doc_a = docs_col.find_one({"_id": oid_a, "owner_id": current_user["id"]})
        doc_b = docs_col.find_one({"_id": oid_b, "owner_id": current_user["id"]})
        if not doc_a or not doc_b:
            raise HTTPException(status_code=404, detail="One or both selected documents were not found.")

        text_a = (doc_a.get("text") or "").strip()
        text_b = (doc_b.get("text") or "").strip()
        if not text_a or not text_b:
            raise HTTPException(status_code=400, detail="Both documents must contain extracted text.")

        name_a = doc_a.get("filename") or "Document A"
        name_b = doc_b.get("filename") or "Document B"

        ai_started = time.perf_counter()
        try:
            result = compare_legal_documents(
                doc_a_id=payload.doc_a_id,
                doc_a_name=name_a,
                doc_a_text=text_a,
                doc_b_id=payload.doc_b_id,
                doc_b_name=name_b,
                doc_b_text=text_b,
            )
        except AIConfigError as exc:
            record_document_analysis("compare", "error")
            record_ai_failure("compare", "config_error")
            observe_ai_duration("compare", "error", ai_started)
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        except AIServiceError as exc:
            record_document_analysis("compare", "error")
            record_ai_failure("compare", "service_error")
            observe_ai_duration("compare", "error", ai_started)
            raise HTTPException(status_code=502, detail=str(exc)) from exc

        record_document_analysis("compare", "success")
        observe_ai_duration("compare", "success", ai_started)

        return CompareDocumentsResponse(
            status="ok",
            doc_a_id=payload.doc_a_id,
            doc_a_name=name_a,
            doc_b_id=payload.doc_b_id,
            doc_b_name=name_b,
            comparison=str(result["comparison"]),
            model=str(result["model"]),
            truncated=bool(result["truncated"]),
            traced=bool(result["traced"]),
            trace_id=result["trace_id"] if isinstance(result["trace_id"], str) else None,
            disclaimer=DISCLAIMER,
        )
    except PyMongoError as exc:
        raise HTTPException(status_code=503, detail="Database error while loading documents.") from exc
    finally:
        client.close()


@router.post("/draft-letter", response_model=DraftItemResponse, status_code=201)
def create_draft_letter(
    payload: DraftLetterRequest,
    current_user: dict[str, str] = Depends(get_current_user),
) -> DraftItemResponse:
    """Generate and save an editable draft legal notice or formal letter."""
    if not payload.consent:
        raise HTTPException(
            status_code=400,
            detail="Explicit consent is required before sending your draft details to Groq Cloud API.",
        )
    if not payload.subject.strip() or not payload.key_facts.strip():
        raise HTTPException(
            status_code=400,
            detail="Subject and key facts are required to prepare a draft.",
        )
    if not payload.sender_name.strip() or not payload.recipient_name.strip():
        raise HTTPException(
            status_code=400,
            detail="Sender name and recipient name are required.",
        )

    ai_started = time.perf_counter()
    try:
        ai_res = generate_legal_draft(
            draft_type=payload.draft_type,
            subject=payload.subject,
            sender_name=payload.sender_name,
            recipient_name=payload.recipient_name,
            key_facts=payload.key_facts,
            desired_outcome=payload.desired_outcome,
            reference_date=payload.reference_date,
            tone=payload.tone,
        )
    except ValueError as exc:
        record_ai_failure("draft_letter", "validation_error")
        observe_ai_duration("draft_letter", "error", ai_started)
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except AIConfigError as exc:
        record_ai_failure("draft_letter", "config_error")
        observe_ai_duration("draft_letter", "error", ai_started)
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except AIServiceError as exc:
        record_ai_failure("draft_letter", "service_error")
        observe_ai_duration("draft_letter", "error", ai_started)
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    observe_ai_duration("draft_letter", "success", ai_started)

    now = datetime.now(timezone.utc)
    record = {
        "owner_id": current_user["id"],
        "draft_type": payload.draft_type,
        "template_label": ai_res["template_label"],
        "subject": payload.subject.strip(),
        "sender_name": payload.sender_name.strip(),
        "recipient_name": payload.recipient_name.strip(),
        "draft_text": ai_res["draft_text"],
        "model": ai_res["model"],
        "traced": bool(ai_res["traced"]),
        "created_at": now,
        "updated_at": now,
    }

    try:
        client, _, drafts_col = _get_collections()
    except DatabaseConfigError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    try:
        res = drafts_col.insert_one(record)
        return DraftItemResponse(
            id=str(res.inserted_id),
            draft_type=record["draft_type"],
            template_label=str(record["template_label"]),
            subject=record["subject"],
            sender_name=record["sender_name"],
            recipient_name=record["recipient_name"],
            draft_text=str(record["draft_text"]),
            model=str(record["model"]),
            traced=record["traced"],
            created_at=now.isoformat(),
            updated_at=now.isoformat(),
            disclaimer=DISCLAIMER,
        )
    except PyMongoError as exc:
        raise HTTPException(status_code=503, detail="Could not save draft to MongoDB Atlas.") from exc
    finally:
        client.close()


@router.get("/drafts", response_model=DraftListResponse)
def list_drafts(
    current_user: dict[str, str] = Depends(get_current_user),
) -> DraftListResponse:
    """List saved legal letter/notice drafts belonging to the signed-in user."""
    try:
        client, _, drafts_col = _get_collections()
    except DatabaseConfigError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    try:
        rows = drafts_col.find({"owner_id": current_user["id"]}).sort("updated_at", -1)
        items = [
            DraftItemResponse(
                id=str(r["_id"]),
                draft_type=str(r.get("draft_type") or ""),
                template_label=str(r.get("template_label") or ""),
                subject=str(r.get("subject") or ""),
                sender_name=str(r.get("sender_name") or ""),
                recipient_name=str(r.get("recipient_name") or ""),
                draft_text=str(r.get("draft_text") or ""),
                model=r.get("model"),
                traced=bool(r.get("traced", False)),
                created_at=_fmt_ts(r.get("created_at")),
                updated_at=_fmt_ts(r.get("updated_at")),
                disclaimer=DISCLAIMER,
            )
            for r in rows
        ]
        return DraftListResponse(status="ok", count=len(items), drafts=items)
    except PyMongoError as exc:
        raise HTTPException(status_code=503, detail="Could not fetch drafts from MongoDB Atlas.") from exc
    finally:
        client.close()


@router.put("/drafts/{draft_id}", response_model=DraftItemResponse)
def update_draft(
    draft_id: str,
    payload: UpdateDraftRequest,
    current_user: dict[str, str] = Depends(get_current_user),
) -> DraftItemResponse:
    """Save user edits to an existing draft."""
    if not payload.draft_text.strip():
        raise HTTPException(status_code=400, detail="Draft text cannot be empty.")

    oid = _parse_oid(draft_id, "draft_id")
    now = datetime.now(timezone.utc)
    updates: dict[str, object] = {
        "draft_text": payload.draft_text,
        "updated_at": now,
    }
    if payload.subject is not None and payload.subject.strip():
        updates["subject"] = payload.subject.strip()

    try:
        client, _, drafts_col = _get_collections()
    except DatabaseConfigError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    try:
        existing = drafts_col.find_one({"_id": oid, "owner_id": current_user["id"]})
        if not existing:
            raise HTTPException(status_code=404, detail="Draft not found.")
        drafts_col.update_one({"_id": oid, "owner_id": current_user["id"]}, {"$set": updates})
        existing.update(updates)
        return DraftItemResponse(
            id=str(existing["_id"]),
            draft_type=str(existing.get("draft_type") or ""),
            template_label=str(existing.get("template_label") or ""),
            subject=str(existing.get("subject") or ""),
            sender_name=str(existing.get("sender_name") or ""),
            recipient_name=str(existing.get("recipient_name") or ""),
            draft_text=str(existing.get("draft_text") or ""),
            model=existing.get("model"),
            traced=bool(existing.get("traced", False)),
            created_at=_fmt_ts(existing.get("created_at")),
            updated_at=now.isoformat(),
            disclaimer=DISCLAIMER,
        )
    except PyMongoError as exc:
        raise HTTPException(status_code=503, detail="Could not update draft in MongoDB Atlas.") from exc
    finally:
        client.close()


@router.post("/drafts/export")
def export_draft_document(
    payload: ExportDraftRequest,
    current_user: dict[str, str] = Depends(get_current_user),
) -> Response:
    """
    Export the user's ACTUAL edited draft content as a formatted A4 PDF,
    editable DOCX, or UTF-8 TXT file. Preserves ₹ symbols, multi-page layout,
    signature section, and the legal disclaimer.
    """
    fmt = (payload.format or "").strip().lower()
    if fmt not in {"pdf", "docx", "txt"}:
        raise HTTPException(
            status_code=400,
            detail="Unsupported export format. Choose 'pdf', 'docx', or 'txt'.",
        )

    edited_content = (payload.draft_text or "").strip()
    if not edited_content:
        raise HTTPException(
            status_code=400,
            detail="Draft text cannot be empty when exporting.",
        )

    export_kwargs = {
        "subject": payload.subject,
        "template_label": payload.template_label,
        "sender_name": payload.sender_name,
        "recipient_name": payload.recipient_name,
        "draft_text": edited_content,
    }

    try:
        if fmt == "pdf":
            content_bytes = export_draft_as_pdf(**export_kwargs)
            media_type = "application/pdf"
        elif fmt == "docx":
            content_bytes = export_draft_as_docx(**export_kwargs)
            media_type = (
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
            )
        else:
            content_bytes = export_draft_as_txt(**export_kwargs)
            media_type = "text/plain; charset=utf-8"
    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail=f"Failed to generate {fmt.upper()} file. Please try again.",
        ) from exc

    filename = build_safe_export_filename(payload.subject, fmt)
    return Response(
        content=content_bytes,
        media_type=media_type,
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
        },
    )


@router.delete("/drafts/{draft_id}")
def delete_draft(
    draft_id: str,
    current_user: dict[str, str] = Depends(get_current_user),
) -> dict[str, str]:
    """Delete a saved draft owned by the signed-in user."""
    oid = _parse_oid(draft_id, "draft_id")
    try:
        client, _, drafts_col = _get_collections()
    except DatabaseConfigError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    try:
        existing = drafts_col.find_one({"_id": oid, "owner_id": current_user["id"]})
        if not existing:
            raise HTTPException(status_code=404, detail="Draft not found.")
        drafts_col.delete_one({"_id": oid, "owner_id": current_user["id"]})
        return {"status": "ok", "deleted_id": draft_id}
    except PyMongoError as exc:
        raise HTTPException(status_code=503, detail="Could not delete draft.") from exc
    finally:
        client.close()


@router.post("/documents/{document_id}/terms-faqs", response_model=TermsAndFaqResponse)
def build_terms_and_faqs(
    document_id: str,
    payload: ConsentOnlyRequest,
    current_user: dict[str, str] = Depends(get_current_user),
) -> TermsAndFaqResponse:
    """Generate legal term explanations, practical examples, confused terms, and FAQs."""
    if not payload.consent:
        raise HTTPException(
            status_code=400,
            detail="Explicit consent is required before sending document text to Groq Cloud API.",
        )

    oid = _parse_oid(document_id, "document_id")
    try:
        client, docs_col, _ = _get_collections()
    except DatabaseConfigError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    try:
        doc = docs_col.find_one({"_id": oid, "owner_id": current_user["id"]})
        if not doc:
            raise HTTPException(status_code=404, detail="Document not found.")
        text = (doc.get("text") or "").strip()
        if not text:
            raise HTTPException(status_code=400, detail="Document has no extracted text.")
        filename = doc.get("filename") or "document.txt"

        ai_started = time.perf_counter()
        try:
            ai_res = generate_terms_and_faqs(
                document_id=document_id,
                filename=filename,
                text=text,
            )
        except AIConfigError as exc:
            record_document_analysis("terms_faqs", "error")
            record_ai_failure("terms_faqs", "config_error")
            observe_ai_duration("terms_faqs", "error", ai_started)
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        except AIServiceError as exc:
            record_document_analysis("terms_faqs", "error")
            record_ai_failure("terms_faqs", "service_error")
            observe_ai_duration("terms_faqs", "error", ai_started)
            raise HTTPException(status_code=502, detail=str(exc)) from exc

        record_document_analysis("terms_faqs", "success")
        observe_ai_duration("terms_faqs", "success", ai_started)

        now = datetime.now(timezone.utc)
        docs_col.update_one(
            {"_id": oid, "owner_id": current_user["id"]},
            {
                "$set": {
                    "terms_faqs": ai_res["content"],
                    "terms_faqs_at": now,
                    "terms_faqs_model": ai_res["model"],
                    "terms_faqs_traced": bool(ai_res["traced"]),
                }
            },
        )

        return TermsAndFaqResponse(
            status="ok",
            document_id=document_id,
            filename=filename,
            content=str(ai_res["content"]),
            model=str(ai_res["model"]),
            truncated=bool(ai_res["truncated"]),
            traced=bool(ai_res["traced"]),
            trace_id=ai_res["trace_id"] if isinstance(ai_res["trace_id"], str) else None,
            generated_at=now.isoformat(),
            disclaimer=DISCLAIMER,
        )
    except PyMongoError as exc:
        raise HTTPException(status_code=503, detail="Database error while saving terms & FAQs.") from exc
    finally:
        client.close()


@router.post("/documents/{document_id}/insights", response_model=DocumentInsightsResponse)
def build_document_insights(
    document_id: str,
    payload: ConsentOnlyRequest,
    current_user: dict[str, str] = Depends(get_current_user),
) -> DocumentInsightsResponse:
    """Detect document type, extract deadlines/renewals, and list risk indicators."""
    if not payload.consent:
        raise HTTPException(
            status_code=400,
            detail="Explicit consent is required before sending document text to Groq Cloud API.",
        )

    oid = _parse_oid(document_id, "document_id")
    try:
        client, docs_col, _ = _get_collections()
    except DatabaseConfigError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    try:
        doc = docs_col.find_one({"_id": oid, "owner_id": current_user["id"]})
        if not doc:
            raise HTTPException(status_code=404, detail="Document not found.")
        text = (doc.get("text") or "").strip()
        if not text:
            raise HTTPException(status_code=400, detail="Document has no extracted text.")
        filename = doc.get("filename") or "document.txt"

        ai_started = time.perf_counter()
        try:
            ai_res = extract_deadlines_and_risks(
                document_id=document_id,
                filename=filename,
                text=text,
            )
        except AIConfigError as exc:
            record_document_analysis("insights", "error")
            record_ai_failure("insights", "config_error")
            observe_ai_duration("insights", "error", ai_started)
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        except AIServiceError as exc:
            record_document_analysis("insights", "error")
            record_ai_failure("insights", "service_error")
            observe_ai_duration("insights", "error", ai_started)
            raise HTTPException(status_code=502, detail=str(exc)) from exc

        record_document_analysis("insights", "success")
        observe_ai_duration("insights", "success", ai_started)

        now = datetime.now(timezone.utc)
        risk_summary = ai_res.get("risk_summary") or {}
        docs_col.update_one(
            {"_id": oid, "owner_id": current_user["id"]},
            {
                "$set": {
                    "doc_type": ai_res["document_type"],
                    "insights_confidence_note": ai_res["confidence_note"],
                    "deadlines_and_renewals": ai_res["deadlines_and_renewals"],
                    "risk_indicators": ai_res["risk_indicators"],
                    "insights_risk_summary": risk_summary,
                    "insights_at": now,
                    "insights_model": ai_res["model"],
                }
            },
        )

        return DocumentInsightsResponse(
            status="ok",
            document_id=document_id,
            filename=filename,
            document_type=str(ai_res["document_type"]),
            confidence_note=str(ai_res["confidence_note"]),
            deadlines_and_renewals=[DeadlineItem(**d) for d in ai_res["deadlines_and_renewals"]],
            risk_indicators=[RiskIndicatorItem(**r) for r in ai_res["risk_indicators"]],
            risk_summary=risk_summary,
            model=str(ai_res["model"]),
            truncated=bool(ai_res["truncated"]),
            traced=bool(ai_res["traced"]),
            trace_id=ai_res["trace_id"] if isinstance(ai_res["trace_id"], str) else None,
            analyzed_at=now.isoformat(),
            disclaimer=DISCLAIMER,
        )
    except PyMongoError as exc:
        raise HTTPException(status_code=503, detail="Database error while saving document insights.") from exc
    finally:
        client.close()
