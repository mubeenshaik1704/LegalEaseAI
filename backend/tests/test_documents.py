"""
Offline unit tests for Phase 3 & 9 Document Upload (.txt, .pdf, .docx, scanned images OCR).

Uses an in-memory fake MongoDB collection and pytest's tmp_path for local
file storage so tests run fast and NEVER touch MongoDB Atlas or real uploads/.
"""

from datetime import datetime, timezone
import io
from bson import ObjectId
from docx import Document
from fastapi.testclient import TestClient
import fitz  # PyMuPDF
from PIL import Image
from pymongo.errors import PyMongoError
import pytest

from main import app
from app.routes import documents as docs_route
from app.services import document_service
from tests.conftest import TEST_USER

client = TestClient(app)


class FakeInsertResult:
    def __init__(self, inserted_id):
        self.inserted_id = inserted_id


class FakeCursor:
    def __init__(self, docs):
        self._docs = list(docs)

    def sort(self, key, direction):
        reverse = direction < 0
        self._docs.sort(
            key=lambda d: d.get(key) or datetime.min.replace(tzinfo=timezone.utc),
            reverse=reverse,
        )
        return self

    def __iter__(self):
        return iter(self._docs)


class FakeCollection:
    def __init__(self):
        self.rows = []

    def _matches(self, row, query):
        return all(row.get(k) == v for k, v in (query or {}).items())

    def insert_one(self, doc):
        oid = ObjectId()
        stored = dict(doc)
        stored["_id"] = oid
        self.rows.append(stored)
        return FakeInsertResult(oid)

    def find(self, query=None, projection=None):
        docs = []
        for row in self.rows:
            if not self._matches(row, query):
                continue
            copy = dict(row)
            if projection:
                for field, include in projection.items():
                    if not include:
                        copy.pop(field, None)
            docs.append(copy)
        return FakeCursor(docs)

    def find_one(self, query, projection=None):
        for row in self.rows:
            if self._matches(row, query):
                copy = dict(row)
                if projection:
                    for field, include in projection.items():
                        if not include:
                            copy.pop(field, None)
                return copy
        return None

    def delete_one(self, query):
        self.rows = [row for row in self.rows if not self._matches(row, query)]


class FakeClient:
    def __init__(self):
        self.closed = False

    def close(self):
        self.closed = True


@pytest.fixture
def fake_env(monkeypatch, tmp_path):
    fake_collection = FakeCollection()
    fake_client = FakeClient()

    monkeypatch.setattr(document_service, "UPLOAD_DIR", tmp_path.resolve())
    monkeypatch.setattr(
        docs_route,
        "get_documents_collection",
        lambda: (fake_client, fake_collection),
    )
    return fake_collection, fake_client, tmp_path


def test_upload_list_get_delete_txt_document(fake_env):
    fake_collection, fake_client, tmp_path = fake_env

    sample_text = "This Lease Agreement is made between Tenant and Landlord."
    response = client.post(
        "/api/documents/upload",
        files={"file": ("lease.txt", sample_text.encode("utf-8"), "text/plain")},
    )
    assert response.status_code == 201
    uploaded = response.json()
    assert uploaded["status"] == "ok"
    assert uploaded["filename"] == "lease.txt"
    assert uploaded["extraction_method"] == "text_utf8"
    assert uploaded["disclaimer"] == "Legal information, not legal advice."
    doc_id = uploaded["document_id"]
    assert fake_collection.rows[0]["owner_id"] == TEST_USER["id"]

    # Another user cannot view or delete this document
    fake_collection.rows.append(
        {
            "_id": ObjectId(),
            "owner_id": "other-user-id",
            "filename": "secret_other.txt",
            "text": "Private to someone else.",
        }
    )

    list_res = client.get("/api/documents")
    assert list_res.status_code == 200
    assert list_res.json()["count"] == 1
    assert list_res.json()["documents"][0]["id"] == doc_id

    detail_res = client.get(f"/api/documents/{doc_id}")
    assert detail_res.status_code == 200
    assert detail_res.json()["text"] == sample_text

    del_res = client.delete(f"/api/documents/{doc_id}")
    assert del_res.status_code == 200
    assert del_res.json()["local_file_removed"] is True
    assert list(tmp_path.glob("*.txt")) == []
    assert fake_client.closed is True


def test_upload_docx_extracts_paragraphs_and_tables(fake_env):
    buf = io.BytesIO()
    doc = Document()
    doc.add_paragraph("Employment Offer Letter for Demo Engineer.")
    table = doc.add_table(rows=1, cols=2)
    table.rows[0].cells[0].text = "Notice Period"
    table.rows[0].cells[1].text = "30 days"
    doc.save(buf)

    res = client.post(
        "/api/documents/upload",
        files={
            "file": (
                "offer.docx",
                buf.getvalue(),
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )
        },
    )
    assert res.status_code == 201
    data = res.json()
    assert data["extraction_method"] == "python_docx"
    assert "Employment Offer Letter" in data["preview"]
    assert "30 days" in data["preview"]


def test_upload_digital_pdf_extracts_text(fake_env):
    pdf = fitz.open()
    page = pdf.new_page()
    page.insert_text((72, 72), "Rental Agreement Monthly Rent Rs. 15,000 due on 5th.")
    pdf_bytes = pdf.tobytes()
    pdf.close()

    res = client.post(
        "/api/documents/upload",
        files={"file": ("rental.pdf", pdf_bytes, "application/pdf")},
    )
    assert res.status_code == 201
    data = res.json()
    assert data["extraction_method"] in {"pypdf", "pymupdf"}
    assert "15,000" in data["preview"]


def test_upload_scanned_image_uses_ocr_hook(monkeypatch, fake_env):
    img = Image.new("RGB", (200, 60), color="white")
    buf = io.BytesIO()
    img.save(buf, format="PNG")

    monkeypatch.setattr(
        document_service,
        "_ocr_pil_image",
        lambda _img: "Official Notice: Respond within 15 days.",
    )

    res = client.post(
        "/api/documents/upload",
        files={"file": ("scan.png", buf.getvalue(), "image/png")},
    )
    assert res.status_code == 201
    data = res.json()
    assert data["extraction_method"] == "tesseract_ocr"
    assert "15 days" in data["preview"]


def test_rejects_unsupported_extension(fake_env):
    _, _, tmp_path = fake_env
    res = client.post(
        "/api/documents/upload",
        files={"file": ("malware.exe", b"MZ fake", "application/octet-stream")},
    )
    assert res.status_code == 400
    assert list(tmp_path.glob("*")) == []


def test_rejects_empty_and_whitespace_file(fake_env):
    _, _, tmp_path = fake_env
    assert (
        client.post(
            "/api/documents/upload",
            files={"file": ("empty.txt", b"", "text/plain")},
        ).status_code
        == 400
    )
    assert (
        client.post(
            "/api/documents/upload",
            files={"file": ("blank.txt", b"   \n\t  ", "text/plain")},
        ).status_code
        == 400
    )
    assert list(tmp_path.glob("*")) == []


def test_rejects_invalid_utf8_file(fake_env):
    res = client.post(
        "/api/documents/upload",
        files={"file": ("binary.txt", b"\xff\xfe\x00\x01", "text/plain")},
    )
    assert res.status_code == 400
    assert "UTF-8" in res.json()["detail"]


def test_sanitizes_path_traversal_filename(fake_env):
    fake_collection, _, tmp_path = fake_env
    res = client.post(
        "/api/documents/upload",
        files={"file": ("../../secret/notice.txt", b"Official notice text", "text/plain")},
    )
    assert res.status_code == 201
    assert res.json()["filename"] == "notice.txt"
    assert len(list(tmp_path.glob("*.txt"))) == 1
    assert len(fake_collection.rows) == 1


def test_rolls_back_local_file_if_mongo_insert_fails(monkeypatch, tmp_path):
    class BrokenCollection:
        def insert_one(self, doc):
            raise PyMongoError("Simulated failure")

    monkeypatch.setattr(document_service, "UPLOAD_DIR", tmp_path.resolve())
    monkeypatch.setattr(
        docs_route,
        "get_documents_collection",
        lambda: (FakeClient(), BrokenCollection()),
    )

    res = client.post(
        "/api/documents/upload",
        files={"file": ("notice.txt", b"Sample notice", "text/plain")},
    )
    assert res.status_code == 503
    assert list(tmp_path.glob("*")) == []


def test_invalid_object_id_and_not_found(fake_env):
    assert client.get("/api/documents/not-a-valid-id").status_code == 400
    assert client.get(f"/api/documents/{ObjectId()}").status_code == 404
