"""
Offline tests for Phases 1 & 2:
- Smart Document Risk & Attention Analysis (CLEAR / REVIEW REQUIRED / MISSING / UNCLEAR)
- Page marker preservation in PDF extraction
- Structured Important Dates & Deadlines Extraction with ambiguity warnings
"""

from datetime import datetime, timezone
import json
from bson import ObjectId
from fastapi.testclient import TestClient
import pymupdf
import pytest

from main import app
from app.routes import tools as tools_route
from app.services import analysis_service, document_service
from tests.conftest import TEST_USER

client = TestClient(app)


class FakeCollection:
    def __init__(self, rows):
        self.rows = list(rows)

    def find_one(self, query):
        for r in self.rows:
            if all(r.get(k) == v for k, v in query.items()):
                return dict(r)
        return None

    def update_one(self, query, update):
        for r in self.rows:
            if all(r.get(k) == v for k, v in query.items()):
                r.update(update.get("$set", {}))
                break


class FakeClient:
    def close(self):
        pass


def test_pdf_extraction_preserves_page_markers():
    pdf = pymupdf.open()
    p1 = pdf.new_page()
    p1.insert_text((72, 72), "Page One: Rent is Rs. 12,000 due on the 5th.")
    p2 = pdf.new_page()
    p2.insert_text((72, 72), "Page Two: Notice period is 30 days written notice.")
    data = pdf.tobytes()
    pdf.close()

    text, method = document_service.validate_and_extract_document("lease.pdf", data)
    assert method in {"pypdf", "pymupdf"}
    assert "[[PAGE 1]]" in text
    assert "[[PAGE 2]]" in text


def test_smart_risk_and_date_extraction_schema(monkeypatch):
    fake_llm_payload = {
        "document_type": "Rental Agreement",
        "confidence_note": "Mentions rent, deposit, and notice period.",
        "deadlines_and_renewals": [
            {
                "event_name": "Payment Due Date",
                "extracted_date": "5th day of each month",
                "related_clause": "Payment Terms",
                "source_page_number": 1,
                "importance": "high",
                "is_ambiguous": False,
                "warning": "",
                "excerpt": "Rent is due on the 5th day of each month.",
            },
            {
                "event_name": "Agreement Expiry Date",
                "extracted_date": "Not stated / ambiguous",
                "related_clause": "Term & Renewal",
                "source_page_number": None,
                "importance": "high",
                "is_ambiguous": True,
                "warning": "No expiry date is stated — verify before signing.",
                "excerpt": "",
            },
        ],
        "risk_indicators": [
            {
                "clause_name": "Payment Conditions",
                "status": "CLEAR",
                "original_text": "Rent is Rs. 12,000 due on the 5th.",
                "page_number": 1,
                "reason": "Amount and due date are explicitly stated.",
                "simple_explanation": "You pay Rs. 12,000 by the 5th every month.",
                "suggested_questions": ["Is there a grace period after the 5th?"],
            },
            {
                "clause_name": "Penalty Clauses",
                "status": "REVIEW REQUIRED",
                "original_text": "Late charges may apply.",
                "page_number": 2,
                "reason": "The exact penalty amount is not specified.",
                "simple_explanation": "A late fee might be charged, so clarify how much.",
                "suggested_questions": ["What is the exact late fee amount?"],
            },
            {
                "clause_name": "Renewal Conditions",
                "status": "MISSING / UNCLEAR",
                "original_text": "Not stated in the uploaded document.",
                "page_number": None,
                "reason": "No renewal terms are mentioned.",
                "simple_explanation": "It is unclear how the lease renews after the term ends.",
                "suggested_questions": ["Does the lease auto-renew?"],
            },
        ],
    }

    monkeypatch.setattr(
        analysis_service,
        "_run_groq_with_trace",
        lambda **kwargs: {
            "content": json.dumps(fake_llm_payload),
            "model": "openai/gpt-oss-20b",
            "traced": True,
            "trace_id": "p12-trace",
        },
    )

    oid = ObjectId()
    docs_col = FakeCollection(
        [
            {
                "_id": oid,
                "owner_id": TEST_USER["id"],
                "filename": "rental.pdf",
                "text": "[[PAGE 1]]\nRent is Rs. 12,000 due on the 5th.\n\n[[PAGE 2]]\nLate charges may apply.",
                "uploaded_at": datetime.now(timezone.utc),
            }
        ]
    )
    monkeypatch.setattr(
        tools_route,
        "_get_collections",
        lambda: (FakeClient(), docs_col, FakeCollection([])),
    )

    res = client.post(
        f"/api/tools/documents/{oid}/insights",
        json={"consent": True},
    )
    assert res.status_code == 200
    data = res.json()
    assert data["risk_summary"] == {"clear": 1, "review_required": 1, "missing_unclear": 1}
    assert data["risk_indicators"][0]["status"] == "CLEAR"
    assert data["risk_indicators"][1]["status"] == "REVIEW REQUIRED"
    assert data["risk_indicators"][1]["page_number"] == 2
    assert data["risk_indicators"][2]["status"] == "MISSING / UNCLEAR"
    assert len(data["risk_indicators"][0]["suggested_questions"]) == 1

    assert data["deadlines_and_renewals"][0]["event_name"] == "Payment Due Date"
    assert data["deadlines_and_renewals"][0]["source_page_number"] == 1
    assert data["deadlines_and_renewals"][1]["is_ambiguous"] is True
    assert "No expiry date" in data["deadlines_and_renewals"][1]["warning"]
