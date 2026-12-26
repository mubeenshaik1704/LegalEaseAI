"""
Tests for Legal Draft Assistant multi-format exports: PDF (A4), DOCX, and TXT.

Verifies:
- Meaningful subject-based filenames
- Indian Rupee symbol (₹) preservation in PDF, DOCX, and TXT
- Multi-page A4 PDF pagination with Page X of Y footers
- Editable DOCX structure compatible with Microsoft Word
- API endpoint uses the ACTUAL edited draft text sent from frontend
- Legal disclaimer and signature block preserved
"""

import io
from docx import Document
from fastapi.testclient import TestClient
import pymupdf

from main import app
from app.services.draft_export_service import (
    build_safe_export_filename,
    export_draft_as_docx,
    export_draft_as_pdf,
    export_draft_as_txt,
)

client = TestClient(app)

SAMPLE_EDITED_DRAFT = """DRAFT FOR REVIEW ONLY — Legal information, not legal advice.

Date: 24 December 2026
To: Green Valley Residency
From: Mobina Demo

Subject: Request for Security Deposit Refund of ₹24,000

Dear Sir/Madam,

I vacated Flat 204 on 15 December 2026 after providing 30 days' written notice.
As per the rental agreement, the refundable security deposit of ₹24,000 (less any documented repairs beyond normal wear and tear) was to be returned within 30 days.

Key Details:
- Monthly rent paid: ₹12,000
- Security deposit refundable: ₹24,000
- Late fee clause reference: ₹500 after the 10th of the month

Kindly process the refund to my bank account [Insert Account Details] within 14 days."""


def test_build_safe_export_filename():
    assert (
        build_safe_export_filename("Request for Refund: ₹24,000 Deposit!", "pdf")
        == "request-for-refund-24-000-deposit.pdf"
    )
    assert build_safe_export_filename("   ", "docx") == "legal-draft.docx"


def test_pdf_export_a4_rupee_symbol_and_disclaimer():
    pdf_bytes = export_draft_as_pdf(
        subject="Security Deposit Refund Request",
        template_label="Rental / Tenancy Notice",
        sender_name="Mobina Demo",
        recipient_name="Green Valley Residency",
        draft_text=SAMPLE_EDITED_DRAFT,
        date_label="24 December 2026",
    )
    assert pdf_bytes.startswith(b"%PDF")

    doc = pymupdf.open(stream=pdf_bytes, filetype="pdf")
    try:
        assert len(doc) == 1
        page = doc[0]
        # Verify A4 page dimensions (595.28 x 841.89 pt ± 1 pt)
        assert abs(page.rect.width - 595.28) < 1.5
        assert abs(page.rect.height - 841.89) < 1.5

        extracted = page.get_text()
        assert "Security Deposit Refund Request" in extracted
        assert "Mobina Demo" in extracted
        assert "Green Valley Residency" in extracted
        assert "₹24,000" in extracted
        assert "₹12,000" in extracted
        assert "Sincerely," in extracted
        assert "not legal advice" in extracted.lower()
        assert "Page 1 of 1" in extracted
    finally:
        doc.close()


def test_pdf_export_supports_multipage_documents():
    long_body = SAMPLE_EDITED_DRAFT + "\n\n" + "\n\n".join(
        f"## Clause Review Point {i}\nThis paragraph records edited clause details for ₹{1000 * i:,} regarding tenancy obligations, maintenance responsibilities, and notice period expectations."
        for i in range(1, 22)
    )
    pdf_bytes = export_draft_as_pdf(
        subject="Multi-Page Legal Notice",
        template_label="Rental / Tenancy Notice",
        sender_name="Mobina Demo",
        recipient_name="Landlord Office",
        draft_text=long_body,
    )
    doc = pymupdf.open(stream=pdf_bytes, filetype="pdf")
    try:
        assert len(doc) >= 2
        assert f"Page 1 of {len(doc)}" in doc[0].get_text()
        assert f"Page {len(doc)} of {len(doc)}" in doc[-1].get_text()
    finally:
        doc.close()


def test_docx_export_a4_editable_rupee_symbol():
    docx_bytes = export_draft_as_docx(
        subject="Security Deposit Refund Request",
        template_label="Rental / Tenancy Notice",
        sender_name="Mobina Demo",
        recipient_name="Green Valley Residency",
        draft_text=SAMPLE_EDITED_DRAFT,
        date_label="24 December 2026",
    )
    doc = Document(io.BytesIO(docx_bytes))
    # Verify A4 dimensions (~210mm x 297mm)
    sec = doc.sections[0]
    assert abs(sec.page_width.mm - 210) < 1
    assert abs(sec.page_height.mm - 297) < 1

    all_text = "\n".join(p.text for p in doc.paragraphs)
    table_text = "\n".join(
        cell.text for t in doc.tables for row in t.rows for cell in row.cells
    )
    combined = all_text + "\n" + table_text
    assert "Security Deposit Refund Request" in combined
    assert "Mobina Demo" in combined
    assert "Green Valley Residency" in combined
    assert "₹24,000" in combined
    assert "Sincerely," in combined
    assert "not legal advice" in combined.lower()


def test_txt_export_preserves_utf8_rupee_and_disclaimer():
    txt_bytes = export_draft_as_txt(
        subject="Security Deposit Refund Request",
        template_label="Rental / Tenancy Notice",
        sender_name="Mobina Demo",
        recipient_name="Green Valley Residency",
        draft_text="Edited body with amount ₹24,000 only.",
        date_label="24 December 2026",
    )
    text = txt_bytes.decode("utf-8")
    assert "Edited body with amount ₹24,000 only." in text
    assert "Mobina Demo" in text
    assert "Sincerely," in text
    assert "not provide professional legal advice" in text.lower()


def test_export_endpoint_all_three_formats_and_validation():
    # Reject invalid format
    bad_fmt = client.post(
        "/api/tools/drafts/export",
        json={"format": "rtf", "subject": "Test", "draft_text": "Hello"},
    )
    assert bad_fmt.status_code == 400

    # Reject empty text
    empty = client.post(
        "/api/tools/drafts/export",
        json={"format": "pdf", "subject": "Test", "draft_text": "   "},
    )
    assert empty.status_code == 400

    # Test PDF, DOCX, TXT with edited marker text
    edited_marker = "USER_EDITED_REVISION_₹99,500"
    for fmt, expected_ct in (
        ("pdf", "application/pdf"),
        ("docx", "application/vnd.openxmlformats-officedocument.wordprocessingml.document"),
        ("txt", "text/plain; charset=utf-8"),
    ):
        res = client.post(
            "/api/tools/drafts/export",
            json={
                "format": fmt,
                "subject": "Deposit Refund Notice",
                "template_label": "Rental / Tenancy Notice",
                "sender_name": "Mobina",
                "recipient_name": "Landlord",
                "draft_text": f"Revised draft body: {edited_marker}",
            },
        )
        assert res.status_code == 200
        assert expected_ct in res.headers["content-type"]
        assert f'filename="deposit-refund-notice.{fmt}"' in res.headers["content-disposition"]
        assert len(res.content) > 100

        if fmt == "txt":
            assert edited_marker in res.content.decode("utf-8")
        elif fmt == "pdf":
            pdf_doc = pymupdf.open(stream=res.content, filetype="pdf")
            assert edited_marker in pdf_doc[0].get_text()
            pdf_doc.close()
        elif fmt == "docx":
            wdoc = Document(io.BytesIO(res.content))
            assert edited_marker in "\n".join(p.text for p in wdoc.paragraphs)
