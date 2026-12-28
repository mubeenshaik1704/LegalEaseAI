"""
API routes for Verified Legal Knowledge Base (public browsing, Act Explorer,
side-by-side AI section explanation, and FAISS RAG Q&A).
"""

from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from pymongo.errors import PyMongoError

from app.database.mongodb import DatabaseConfigError, get_database_name, get_mongo_client
from app.services.analysis_service import DISCLAIMER
from app.services.auth_service import get_current_user
from app.services.knowledge_base_service import (
    answer_kb_question,
    build_kb_index,
    explain_verified_section,
    get_kb_index_status,
    list_acts,
    search_kb,
    seed_verified_resources,
)
import time
from app.services.metrics_service import observe_ai_duration, record_ai_failure
from app.services.summarization_service import AIConfigError, AIServiceError

router = APIRouter(prefix="/api/kb", tags=["Legal Knowledge Base"])
_kb_seeded = False


def _ensure_seeded(kb_col) -> None:
    """Seed official KB resources only once per server process (saves DB round-trips)."""
    global _kb_seeded
    if _kb_seeded:
        return
    seed_verified_resources(kb_col)
    # Cache only when real Atlas connection is used (avoids affecting fresh fake test collections).
    if type(kb_col).__module__.startswith("pymongo"):
        _kb_seeded = True


class KBResourceItem(BaseModel):
    id: str
    title: str
    topic: str
    authority: str
    official_url: str
    summary: str
    verified: bool
    verified_date: str | None = None
    source_type: str | None = None
    act_name: str | None = None
    chapter: str | None = None
    section_number: str | None = None
    score: float | None = None


class KBListResponse(BaseModel):
    status: str
    count: int
    topics: list[str]
    resources: list[KBResourceItem]
    index_status: dict[str, object] = {}
    disclaimer: str


class CreateKBResourceRequest(BaseModel):
    title: str
    topic: str
    authority: str
    official_url: str
    summary: str


class KBHistoryTurn(BaseModel):
    question: str
    answer: str


class KBAskRequest(BaseModel):
    question: str
    topic: str | None = None
    history: list[KBHistoryTurn] = []
    consent: bool = False


class KBAskResponse(BaseModel):
    status: str
    question: str
    answer: str
    sources: list[KBResourceItem]
    low_confidence: bool = False
    model: str
    traced: bool
    trace_id: str | None = None
    disclaimer: str


class KBExplainSectionRequest(BaseModel):
    section_id: str
    consent: bool = False


def _get_kb_collection():
    client = get_mongo_client()
    db = client[get_database_name()]
    return client, db["knowledge_base"]


def _row_to_item(row: dict[str, object]) -> KBResourceItem:
    return KBResourceItem(
        id=str(row.get("_id") or row.get("id") or row.get("slug") or ""),
        title=str(row.get("title") or ""),
        topic=str(row.get("topic") or ""),
        authority=str(row.get("authority") or ""),
        official_url=str(row.get("official_url") or ""),
        summary=str(row.get("summary") or ""),
        verified=bool(row.get("verified", False)),
        verified_date=str(row["verified_date"]) if row.get("verified_date") else None,
        source_type=str(row["source_type"]) if row.get("source_type") else None,
        act_name=str(row["act_name"]) if row.get("act_name") else None,
        chapter=str(row["chapter"]) if row.get("chapter") else None,
        section_number=str(row["section_number"]) if row.get("section_number") else None,
        score=float(row["score"]) if row.get("score") is not None else None,
    )


@router.get("/resources", response_model=KBListResponse)
def list_kb_resources(
    topic: str | None = Query(default=None),
    q: str | None = Query(default=None),
) -> KBListResponse:
    """PUBLIC: List verified official Indian legal resources with search and category filters."""
    try:
        client, kb_col = _get_kb_collection()
    except DatabaseConfigError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    try:
        _ensure_seeded(kb_col)
        all_rows = list(kb_col.find({}))
        topics = sorted({str(r.get("topic") or "") for r in all_rows if r.get("topic")})

        filtered = all_rows
        if topic and topic.strip() and topic.strip().lower() not in {"all", "all topics"}:
            t_low = topic.strip().lower()
            filtered = [r for r in filtered if str(r.get("topic") or "").lower() == t_low]

        if q and q.strip():
            q_low = q.strip().lower()
            filtered = [
                r
                for r in filtered
                if q_low in str(r.get("title") or "").lower()
                or q_low in str(r.get("summary") or "").lower()
                or q_low in str(r.get("topic") or "").lower()
                or q_low in str(r.get("authority") or "").lower()
            ]

        return KBListResponse(
            status="ok",
            count=len(filtered),
            topics=topics,
            resources=[_row_to_item(r) for r in filtered],
            index_status=get_kb_index_status(),
            disclaimer=DISCLAIMER,
        )
    except PyMongoError as exc:
        raise HTTPException(status_code=503, detail="Could not load knowledge base resources.") from exc
    finally:
        client.close()


@router.get("/acts")
def list_kb_acts(
    category: str | None = Query(default=None),
    q: str | None = Query(default=None),
) -> dict[str, object]:
    """PUBLIC: Browse and search verified Legal Acts, Chapters, and Sections."""
    acts = list_acts(category=category, q=q)
    return {
        "status": "ok",
        "count": len(acts),
        "acts": acts,
        "disclaimer": DISCLAIMER,
    }


@router.post("/explain-section")
def explain_section(payload: KBExplainSectionRequest) -> dict[str, object]:
    """PUBLIC: Explain a verified legal section in simple English using Groq LLM."""
    if not payload.consent:
        raise HTTPException(
            status_code=400,
            detail="Please confirm consent before generating an AI explanation via Groq Cloud API.",
        )

    ai_started = time.perf_counter()
    try:
        result = explain_verified_section(payload.section_id)
        observe_ai_duration("kb_explain", "success", ai_started)
        return {"status": "ok", **result}
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except AIConfigError as exc:
        record_ai_failure("kb_explain", "config_error")
        observe_ai_duration("kb_explain", "error", ai_started)
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except AIServiceError as exc:
        record_ai_failure("kb_explain", "service_error")
        observe_ai_duration("kb_explain", "error", ai_started)
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.post("/resources", response_model=KBResourceItem, status_code=201)
def add_kb_resource(
    payload: CreateKBResourceRequest,
    current_user: dict[str, str] = Depends(get_current_user),
) -> KBResourceItem:
    """Add a custom reference note (always marked verified=False until checked)."""
    if not payload.title.strip() or not payload.summary.strip():
        raise HTTPException(status_code=400, detail="Title and summary are required.")
    url = payload.official_url.strip()
    if not (url.startswith("https://") or url.startswith("http://")):
        raise HTTPException(status_code=400, detail="Please provide a valid http(s) URL.")

    try:
        client, kb_col = _get_kb_collection()
    except DatabaseConfigError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    try:
        record = {
            "slug": f"custom-{int(datetime.now(timezone.utc).timestamp() * 1000)}",
            "title": payload.title.strip(),
            "topic": payload.topic.strip() or "General",
            "authority": payload.authority.strip() or "User-submitted reference",
            "official_url": url,
            "summary": payload.summary.strip(),
            "verified": False,
            "verified_date": None,
            "created_at": datetime.now(timezone.utc),
        }
        res = kb_col.insert_one(record)
        record["_id"] = res.inserted_id
        return _row_to_item(record)
    except PyMongoError as exc:
        raise HTTPException(status_code=503, detail="Could not save reference resource.") from exc
    finally:
        client.close()


@router.post("/reindex")
def reindex_kb(
    current_user: dict[str, str] = Depends(get_current_user),
) -> dict[str, object]:
    """Rebuild the local FAISS semantic index over official resources AND Act sections."""
    try:
        client, kb_col = _get_kb_collection()
    except DatabaseConfigError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    try:
        _ensure_seeded(kb_col)
        rows = list(kb_col.find({}))
        stats = build_kb_index(rows)
        return {"status": "ok", **stats}
    except PyMongoError as exc:
        raise HTTPException(status_code=503, detail="Could not index knowledge base.") from exc
    finally:
        client.close()


@router.post("/ask", response_model=KBAskResponse)
def ask_knowledge_base(payload: KBAskRequest) -> KBAskResponse:
    """PUBLIC: RAG Q&A over verified KB chunks using FAISS + Groq (supports follow-ups)."""
    if not payload.consent:
        raise HTTPException(
            status_code=400,
            detail="Explicit consent is required before sending your question to Groq Cloud API.",
        )
    question = (payload.question or "").strip()
    if not question:
        raise HTTPException(status_code=400, detail="Question cannot be empty.")

    try:
        client, kb_col = _get_kb_collection()
    except DatabaseConfigError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    try:
        _ensure_seeded(kb_col)
        rows = list(kb_col.find({}))
        retrieved = search_kb(query=question, resources=rows, topic=payload.topic, top_k=4)
        if not retrieved:
            raise HTTPException(
                status_code=404,
                detail="No matching verified legal resources found for that topic.",
            )

        ai_started = time.perf_counter()
        try:
            history_dicts = [
                {"question": t.question, "answer": t.answer}
                for t in payload.history
            ]
            ai_res = answer_kb_question(
                question=question,
                retrieved=retrieved,
                history=history_dicts,
            )
            observe_ai_duration("kb_ask", "success", ai_started)
        except AIConfigError as exc:
            record_ai_failure("kb_ask", "config_error")
            observe_ai_duration("kb_ask", "error", ai_started)
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        except AIServiceError as exc:
            record_ai_failure("kb_ask", "service_error")
            observe_ai_duration("kb_ask", "error", ai_started)
            raise HTTPException(status_code=502, detail=str(exc)) from exc

        return KBAskResponse(
            status="ok",
            question=question,
            answer=str(ai_res["answer"]),
            sources=[_row_to_item(r) for r in ai_res["sources"]],
            low_confidence=bool(ai_res["low_confidence"]),
            model=str(ai_res["model"]),
            traced=bool(ai_res["traced"]),
            trace_id=ai_res["trace_id"] if isinstance(ai_res["trace_id"], str) else None,
            disclaimer=DISCLAIMER,
        )
    except PyMongoError as exc:
        raise HTTPException(status_code=503, detail="Database error querying knowledge base.") from exc
    finally:
        client.close()
