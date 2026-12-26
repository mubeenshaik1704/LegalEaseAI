"""
API routes for user-confirmed Deadline & Renewal Reminders (MongoDB-backed).

All endpoints require authentication and are scoped strictly by owner_id.
"""

from datetime import datetime, timezone
from bson import ObjectId
from bson.errors import InvalidId
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from pymongo.errors import PyMongoError

from app.database.mongodb import DatabaseConfigError, get_database_name, get_mongo_client
from app.services.auth_service import get_current_user

router = APIRouter(prefix="/api/reminders", tags=["Reminders"])


class CreateReminderRequest(BaseModel):
    title: str
    due_date: str
    category: str = "Deadline"
    source_document_id: str | None = None
    notes: str = ""


class UpdateReminderRequest(BaseModel):
    title: str | None = None
    due_date: str | None = None
    category: str | None = None
    completed: bool | None = None
    notes: str | None = None


class ReminderItem(BaseModel):
    id: str
    title: str
    due_date: str
    category: str
    completed: bool = False
    source_document_id: str | None = None
    notes: str = ""
    created_at: str | None = None


class ReminderListResponse(BaseModel):
    status: str
    count: int
    reminders: list[ReminderItem]


def _get_reminders_collection():
    client = get_mongo_client()
    db = client[get_database_name()]
    return client, db["reminders"]


def _parse_oid(raw_id: str) -> ObjectId:
    try:
        return ObjectId(raw_id)
    except InvalidId as exc:
        raise HTTPException(status_code=400, detail="Invalid reminder ID format.") from exc


def _fmt_ts(value: object) -> str | None:
    if hasattr(value, "isoformat"):
        return value.isoformat()
    if isinstance(value, str):
        return value
    return None


def _row_to_item(row: dict[str, object]) -> ReminderItem:
    return ReminderItem(
        id=str(row["_id"]),
        title=str(row.get("title") or ""),
        due_date=str(row.get("due_date") or ""),
        category=str(row.get("category") or "Deadline"),
        completed=bool(row.get("completed", False)),
        source_document_id=row.get("source_document_id"),
        notes=str(row.get("notes") or ""),
        created_at=_fmt_ts(row.get("created_at")),
    )


@router.get("", response_model=ReminderListResponse)
def list_reminders(
    current_user: dict[str, str] = Depends(get_current_user),
) -> ReminderListResponse:
    try:
        client, col = _get_reminders_collection()
    except DatabaseConfigError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    try:
        rows = list(col.find({"owner_id": current_user["id"]}).sort("created_at", -1))
        return ReminderListResponse(
            status="ok",
            count=len(rows),
            reminders=[_row_to_item(r) for r in rows],
        )
    except PyMongoError as exc:
        raise HTTPException(status_code=503, detail="Could not load reminders.") from exc
    finally:
        client.close()


@router.post("", response_model=ReminderItem, status_code=201)
def create_reminder(
    payload: CreateReminderRequest,
    current_user: dict[str, str] = Depends(get_current_user),
) -> ReminderItem:
    title = payload.title.strip()
    due_date = payload.due_date.strip()
    if not title or not due_date:
        raise HTTPException(status_code=400, detail="Title and due date are required.")

    now = datetime.now(timezone.utc)
    record = {
        "owner_id": current_user["id"],
        "title": title,
        "due_date": due_date,
        "category": payload.category.strip() or "Deadline",
        "completed": False,
        "source_document_id": payload.source_document_id,
        "notes": payload.notes.strip(),
        "created_at": now,
    }

    try:
        client, col = _get_reminders_collection()
    except DatabaseConfigError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    try:
        res = col.insert_one(record)
        record["_id"] = res.inserted_id
        return _row_to_item(record)
    except PyMongoError as exc:
        raise HTTPException(status_code=503, detail="Could not save reminder.") from exc
    finally:
        client.close()


@router.put("/{reminder_id}", response_model=ReminderItem)
def update_reminder(
    reminder_id: str,
    payload: UpdateReminderRequest,
    current_user: dict[str, str] = Depends(get_current_user),
) -> ReminderItem:
    oid = _parse_oid(reminder_id)
    updates: dict[str, object] = {}
    if payload.title is not None and payload.title.strip():
        updates["title"] = payload.title.strip()
    if payload.due_date is not None and payload.due_date.strip():
        updates["due_date"] = payload.due_date.strip()
    if payload.category is not None and payload.category.strip():
        updates["category"] = payload.category.strip()
    if payload.completed is not None:
        updates["completed"] = bool(payload.completed)
    if payload.notes is not None:
        updates["notes"] = payload.notes.strip()

    if not updates:
        raise HTTPException(status_code=400, detail="No valid fields provided to update.")

    try:
        client, col = _get_reminders_collection()
    except DatabaseConfigError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    try:
        existing = col.find_one({"_id": oid, "owner_id": current_user["id"]})
        if not existing:
            raise HTTPException(status_code=404, detail="Reminder not found.")
        col.update_one({"_id": oid, "owner_id": current_user["id"]}, {"$set": updates})
        existing.update(updates)
        return _row_to_item(existing)
    except PyMongoError as exc:
        raise HTTPException(status_code=503, detail="Could not update reminder.") from exc
    finally:
        client.close()


@router.delete("/{reminder_id}")
def delete_reminder(
    reminder_id: str,
    current_user: dict[str, str] = Depends(get_current_user),
) -> dict[str, str]:
    oid = _parse_oid(reminder_id)
    try:
        client, col = _get_reminders_collection()
    except DatabaseConfigError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    try:
        existing = col.find_one({"_id": oid, "owner_id": current_user["id"]})
        if not existing:
            raise HTTPException(status_code=404, detail="Reminder not found.")
        col.delete_one({"_id": oid, "owner_id": current_user["id"]})
        return {"status": "ok", "deleted_id": reminder_id}
    except PyMongoError as exc:
        raise HTTPException(status_code=503, detail="Could not delete reminder.") from exc
    finally:
        client.close()
