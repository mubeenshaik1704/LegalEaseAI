"""
Offline unit tests for Phase 7 Legal Tools:
- Contract & Agreement Comparison
- Legal Notice & Letter Drafting Assistant (create, list, edit, delete)
- Terms, Practical Examples, Confused Terms & FAQs
- Document Type Detection, Deadlines/Renewals & Risk Indicators
"""

from datetime import datetime, timezone
from bson import ObjectId
from fastapi.testclient import TestClient
import pytest

from main import app
from app.routes import tools as tools_route
from app.services import analysis_service
from tests.conftest import TEST_USER

client = TestClient(app)


class FakeCursor:
    def __init__(self, rows):
        self._rows = list(rows)

    def sort(self, key, direction):
        reverse = direction < 0
        self._rows.sort(
            key=lambda r: r.get(key) or datetime.min.replace(tzinfo=timezone.utc),
            reverse=reverse,
        )
        return self

    def __iter__(self):
        return iter(self._rows)


class FakeCollection:
    def __init__(self, rows=None):
        self.rows = list(rows or [])

    def insert_one(self, doc):
        oid = ObjectId()
        stored = dict(doc)
        stored["_id"] = oid
        self.rows.append(stored)
        return type("Res", (), {"inserted_id": oid})()

    def find(self, query=None):
        return FakeCursor(self.rows)

    def find_one(self, query):
        oid = query.get("_id")
        for r in self.rows:
            if r["_id"] == oid:
                return dict(r)
        return None

    def update_one(self, query, update):
        oid = query.get("_id")
        for r in self.rows:
            if r["_id"] == oid:
                r.update(update.get("$set", {}))
                break

    def delete_one(self, query):
        oid = query.get("_id")
        self.rows = [r for r in self.rows if r["_id"] != oid]


class FakeClient:
    def close(self):
        pass


@pytest.fixture
def tools_env(monkeypatch):
    id_a = ObjectId()
    id_b = ObjectId()
    docs_col = FakeCollection(
        [
            {
                "_id": id_a,
                "owner_id": TEST_USER["id"],
                "filename": "lease_v1.txt",
                "text": "Rent is Rs. 10,000 due on the 5th. Notice period 30 days.",
            },
            {
                "_id": id_b,
                "owner_id": TEST_USER["id"],
                "filename": "lease_v2.txt",
                "text": "Rent is Rs. 12,000 due on the 5th. Notice period 60 days. Late fee Rs. 500.",
            },
        ]
    )
    drafts_col = FakeCollection([])
    monkeypatch.setattr(
        tools_route,
        "_get_collections",
        lambda: (FakeClient(), docs_col, drafts_col),
    )
    return id_a, id_b, docs_col, drafts_col


def test_detect_document_type_local():
    assert analysis_service.detect_document_type_local("rent.txt", "Tenant pays monthly rent to Landlord.") == "Rental Agreement"
    assert analysis_service.detect_document_type_local("offer.txt", "Employee salary and probation period.") == "Employment Contract"
    assert analysis_service.detect_document_type_local("notice.txt", "Legal notice regarding demand.") == "Official Notice"


def test_list_draft_templates():
    res = client.get("/api/tools/draft-templates")
    assert res.status_code == 200
    ids = [t["id"] for t in res.json()]
    assert "rental_notice" in ids
    assert "complaint_letter" in ids
    assert "notice_response" in ids


def test_compare_validation_and_success(monkeypatch, tools_env):
    id_a, id_b, _, _ = tools_env

    # Consent required
    assert (
        client.post(
            "/api/tools/compare",
            json={"doc_a_id": str(id_a), "doc_b_id": str(id_b), "consent": False},
        ).status_code
        == 400
    )

    # Same document rejected
    assert (
        client.post(
            "/api/tools/compare",
            json={"doc_a_id": str(id_a), "doc_b_id": str(id_a), "consent": True},
        ).status_code
        == 400
    )

    monkeypatch.setattr(
        tools_route,
        "compare_legal_documents",
        lambda **kwargs: {
            "comparison": "1. High-Level Summary\nRent increased from Rs. 10,000 to Rs. 12,000.",
            "model": "openai/gpt-oss-20b",
            "truncated": False,
            "traced": True,
            "trace_id": "cmp-1",
        },
    )

    ok_res = client.post(
        "/api/tools/compare",
        json={"doc_a_id": str(id_a), "doc_b_id": str(id_b), "consent": True},
    )
    assert ok_res.status_code == 200
    data = ok_res.json()
    assert data["doc_a_name"] == "lease_v1.txt"
    assert data["doc_b_name"] == "lease_v2.txt"
    assert "12,000" in data["comparison"]
    assert data["disclaimer"] == "Legal information, not legal advice."


def test_draft_create_list_edit_delete(monkeypatch, tools_env):
    _, _, _, drafts_col = tools_env

    monkeypatch.setattr(
        tools_route,
        "generate_legal_draft",
        lambda **kwargs: {
            "draft_text": "DRAFT FOR REVIEW ONLY\nDear Landlord, please refund Rs. 24,000.",
            "template_label": "Rental / Tenancy Notice",
            "model": "openai/gpt-oss-20b",
            "traced": True,
            "trace_id": "draft-1",
        },
    )

    # Requires consent
    assert (
        client.post(
            "/api/tools/draft-letter",
            json={
                "draft_type": "rental_notice",
                "subject": "Deposit Refund",
                "sender_name": "Demo Tenant",
                "recipient_name": "Green Valley",
                "key_facts": "Vacated on 1st; deposit unpaid.",
                "consent": False,
            },
        ).status_code
        == 400
    )

    created = client.post(
        "/api/tools/draft-letter",
        json={
            "draft_type": "rental_notice",
            "subject": "Deposit Refund",
            "sender_name": "Demo Tenant",
            "recipient_name": "Green Valley",
            "key_facts": "Vacated on 1st; deposit unpaid.",
            "consent": True,
        },
    )
    assert created.status_code == 201
    draft_id = created.json()["id"]

    listed = client.get("/api/tools/drafts")
    assert listed.status_code == 200
    assert listed.json()["count"] == 1

    updated = client.put(
        f"/api/tools/drafts/{draft_id}",
        json={"draft_text": "Updated draft text for review."},
    )
    assert updated.status_code == 200
    assert updated.json()["draft_text"] == "Updated draft text for review."

    deleted = client.delete(f"/api/tools/drafts/{draft_id}")
    assert deleted.status_code == 200
    assert len(drafts_col.rows) == 0


def test_terms_faqs_and_insights(monkeypatch, tools_env):
    id_a, _, docs_col, _ = tools_env

    monkeypatch.setattr(
        tools_route,
        "generate_terms_and_faqs",
        lambda **kwargs: {
            "content": "1. Key Legal Terms\n- Notice Period: Advance written warning before ending a lease.",
            "model": "openai/gpt-oss-20b",
            "truncated": False,
            "traced": True,
            "trace_id": "tf-1",
        },
    )

    tf_res = client.post(
        f"/api/tools/documents/{id_a}/terms-faqs",
        json={"consent": True},
    )
    assert tf_res.status_code == 200
    assert "Notice Period" in tf_res.json()["content"]
    assert docs_col.rows[0]["terms_faqs"]

    monkeypatch.setattr(
        tools_route,
        "extract_deadlines_and_risks",
        lambda **kwargs: {
            "document_type": "Rental Agreement",
            "confidence_note": "Mentions rent and notice period.",
            "deadlines_and_renewals": [
                {
                    "label": "Monthly Rent",
                    "date_or_timing": "5th of each month",
                    "importance": "high",
                    "excerpt": "Rent is Rs. 10,000 due on the 5th.",
                }
            ],
            "risk_indicators": [
                {
                    "area": "Missing Deposit Clause",
                    "severity": "medium",
                    "note": "No security deposit return window is mentioned.",
                }
            ],
            "model": "openai/gpt-oss-20b",
            "truncated": False,
            "traced": True,
            "trace_id": "ins-1",
        },
    )

    ins_res = client.post(
        f"/api/tools/documents/{id_a}/insights",
        json={"consent": True},
    )
    assert ins_res.status_code == 200
    data = ins_res.json()
    assert data["document_type"] == "Rental Agreement"
    assert len(data["deadlines_and_renewals"]) == 1
    assert len(data["risk_indicators"]) == 1
    assert docs_col.rows[0]["doc_type"] == "Rental Agreement"
