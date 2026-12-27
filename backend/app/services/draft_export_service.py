"""
Professional export service for Legal Draft Assistant.

Generates formatted, multi-page documents from the user's actual edited draft
content in three formats using already-approved libraries:
- PDF: PyMuPDF (pymupdf Story + DocumentWriter) with embedded Unicode TTF font
       so Indian Rupee symbol (₹) and other Unicode characters render cleanly.
- DOCX: python-docx (editable Microsoft Word .docx, A4 page size).
- TXT: UTF-8 plain text.
"""

from datetime import datetime, timezone
import html
import io
import os
from pathlib import Path
import re
from typing import Literal

DISCLAIMER_TEXT = (
    "LegalEase AI provides legal information and document explanations for "
    "educational and informational purposes only. It does not provide "
    "professional legal advice, determine legal validity, guarantee legal "
    "outcomes, or replace a qualified lawyer. This document is a DRAFT FOR "
    "REVIEW ONLY and should be reviewed carefully before sending."
)

# A4 dimensions in points (PyMuPDF) and millimeters (python-docx)
A4_WIDTH_PT = 595.28
A4_HEIGHT_PT = 841.89
MARGIN_X_PT = 54.0
MARGIN_TOP_PT = 50.0
MARGIN_BOTTOM_PT = 56.0

_REGULAR_FONT_CANDIDATES = (
    r"C:\Windows\Fonts\segoeui.ttf",
    r"C:\Windows\Fonts\arial.ttf",
    r"C:\Windows\Fonts\calibri.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
    "/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf",
)

_BOLD_FONT_CANDIDATES = (
    r"C:\Windows\Fonts\segoeuib.ttf",
    r"C:\Windows\Fonts\arialbd.ttf",
    r"C:\Windows\Fonts\calibrib.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf",
)

_SIGNOFF_KEYWORDS = (
    "sincerely",
    "yours faithfully",
    "yours truly",
    "warm regards",
    "kind regards",
    "best regards",
    "signature",
    "signed:",
)

_HEADER_PREFIXES = (
    "from:",
    "to:",
    "date:",
    "subject:",
    "sub:",
    "ref:",
    "reference:",
)


def build_safe_export_filename(
    subject: str,
    fmt: Literal["pdf", "docx", "txt"],
) -> str:
    """Create a meaningful, filesystem-safe filename from the draft subject."""
    cleaned = re.sub(r"[^a-zA-Z0-9]+", "-", (subject or "").strip().lower()).strip("-")
    base = cleaned[:72] or "legal-draft"
    return f"{base}.{fmt}"


def _find_first_font(candidates: tuple[str, ...]) -> tuple[str | None, str | None]:
    for path in candidates:
        if os.path.isfile(path):
            p = Path(path)
            return str(p.parent), p.name
    return None, None


def _strip_inline_md(text: str) -> str:
    return re.sub(r"\*\*(.+?)\*\*", r"\1", text).replace("__", "")


def _inline_md_to_html(text: str) -> str:
    escaped = html.escape(text)
    escaped = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", escaped)
    return escaped


def _has_signature_block(text: str) -> bool:
    tail = (text or "")[-500:].lower()
    return any(keyword in tail for keyword in _SIGNOFF_KEYWORDS)


def _has_disclaimer(text: str) -> bool:
    low = (text or "").lower()
    return "not legal advice" in low


def _parse_draft_blocks(text: str) -> list[tuple[str, str]]:
    """
    Parse markdown-lightly formatted draft text into structured blocks:
    ('heading', ...), ('meta', ...), ('bullet', ...), ('numbered', ...),
    ('hr', ''), ('paragraph', ...).
    Preserves every non-empty line faithfully.
    """
    blocks: list[tuple[str, str]] = []
    paragraph_lines: list[str] = []

    def flush_paragraph() -> None:
        if paragraph_lines:
            blocks.append(("paragraph", "\n".join(paragraph_lines)))
            paragraph_lines.clear()

    for raw_line in (text or "").replace("\r\n", "\n").split("\n"):
        stripped = raw_line.strip()
        if not stripped:
            flush_paragraph()
            continue

        if re.fullmatch(r"[-*_]{3,}", stripped):
            flush_paragraph()
            blocks.append(("hr", ""))
            continue

        heading_match = re.match(r"^(#{1,4})\s+(.*)$", stripped)
        if heading_match:
            flush_paragraph()
            blocks.append(("heading", heading_match.group(2).strip()))
            continue

        bullet_match = re.match(r"^[-*•]\s+(.*)$", stripped)
        if bullet_match:
            flush_paragraph()
            blocks.append(("bullet", bullet_match.group(1).strip()))
            continue

        num_match = re.match(r"^(\d+[.)])\s+(.*)$", stripped)
        if num_match:
            flush_paragraph()
            blocks.append(("numbered", f"{num_match.group(1)} {num_match.group(2).strip()}"))
            continue

        if any(stripped.lower().startswith(prefix) for prefix in _HEADER_PREFIXES):
            flush_paragraph()
            blocks.append(("meta", stripped))
            continue

        paragraph_lines.append(stripped)

    flush_paragraph()
    return blocks


def _build_pdf_html(
    *,
    subject: str,
    template_label: str,
    sender_name: str,
    recipient_name: str,
    draft_text: str,
    date_label: str,
    font_family: str,
) -> str:
    blocks = _parse_draft_blocks(draft_text)
    body_parts: list[str] = []

    for kind, content in blocks:
        if kind == "heading":
            body_parts.append(f"<h2>{_inline_md_to_html(content)}</h2>")
        elif kind == "hr":
            body_parts.append('<div class="rule"></div>')
        elif kind == "bullet":
            body_parts.append(f'<p class="bullet">&bull;&nbsp; {_inline_md_to_html(content)}</p>')
        elif kind == "numbered":
            body_parts.append(f'<p class="numbered">{_inline_md_to_html(content)}</p>')
        elif kind == "meta":
            body_parts.append(f'<p class="meta-line">{_inline_md_to_html(content)}</p>')
        else:
            joined = "<br/>".join(_inline_md_to_html(line) for line in content.split("\n"))
            body_parts.append(f"<p>{joined}</p>")

    signature_html = ""
    if not _has_signature_block(draft_text):
        safe_sender = html.escape(sender_name.strip() or "[Insert Sender Name]")
        signature_html = f"""
        <div class="signature-block">
          <p class="sig-label">Sincerely,</p>
          <div class="sig-line"></div>
          <p class="sig-name">{safe_sender}</p>
          <p class="sig-date">Date: {html.escape(date_label)}</p>
        </div>
        """

    disclaimer_html = f"""
    <div class="disclaimer-box">
      <p class="disclaimer-title">LEGAL DISCLAIMER</p>
      <p class="disclaimer-text">{html.escape(DISCLAIMER_TEXT)}</p>
    </div>
    """

    safe_subject = html.escape(subject.strip() or "Legal Draft Document")
    safe_template = html.escape(template_label.strip() or "Formal Draft")
    safe_sender = html.escape(sender_name.strip() or "[Not specified]")
    safe_recipient = html.escape(recipient_name.strip() or "[Not specified]")
    safe_date = html.escape(date_label)

    return f"""<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8" />
<style>
  body {{
    font-family: {font_family};
    font-size: 10.5pt;
    line-height: 1.5;
    color: #1e293b;
  }}
  .brand-row {{
    font-size: 8.5pt;
    color: #0d9488;
    font-weight: bold;
    letter-spacing: 0.8pt;
    margin-bottom: 2pt;
  }}
  h1.doc-title {{
    font-size: 16pt;
    color: #0f172a;
    margin: 0 0 4pt 0;
    line-height: 1.25;
  }}
  .draft-pill {{
    font-size: 8pt;
    color: #0f766e;
    margin: 0 0 8pt 0;
    font-weight: bold;
  }}
  .accent-bar {{
    border-top: 2pt solid #0d9488;
    margin-bottom: 12pt;
  }}
  .meta-box {{
    background-color: #f8fafc;
    border: 0.6pt solid #cbd5e1;
    padding: 8pt 10pt;
    margin-bottom: 14pt;
    font-size: 9.2pt;
  }}
  .meta-box p {{
    margin: 2pt 0;
    color: #334155;
  }}
  h2 {{
    font-size: 11.5pt;
    color: #0f172a;
    margin: 12pt 0 4pt 0;
  }}
  p {{
    margin: 0 0 8pt 0;
    text-align: left;
  }}
  p.meta-line {{
    margin: 0 0 4pt 0;
    color: #0f172a;
  }}
  p.bullet, p.numbered {{
    margin: 0 0 5pt 14pt;
  }}
  .rule {{
    border-top: 0.6pt solid #cbd5e1;
    margin: 10pt 0;
  }}
  .signature-block {{
    margin-top: 22pt;
    margin-bottom: 14pt;
  }}
  .sig-label {{
    margin-bottom: 24pt;
  }}
  .sig-line {{
    width: 190pt;
    border-top: 0.8pt solid #334155;
    margin-bottom: 4pt;
  }}
  .sig-name {{
    font-weight: bold;
    color: #0f172a;
    margin: 0 0 2pt 0;
  }}
  .sig-date {{
    font-size: 9pt;
    color: #475569;
    margin: 0;
  }}
  .disclaimer-box {{
    margin-top: 18pt;
    background-color: #f0fdfa;
    border: 0.7pt solid #99f6e4;
    padding: 8pt 10pt;
  }}
  .disclaimer-title {{
    font-size: 7.5pt;
    font-weight: bold;
    color: #0f766e;
    margin: 0 0 2pt 0;
    letter-spacing: 0.6pt;
  }}
  .disclaimer-text {{
    font-size: 8pt;
    color: #334155;
    margin: 0;
    line-height: 1.4;
  }}
</style>
</head>
<body>
  <p class="brand-row">LEGALEASE AI &bull; FORMAL DRAFT DOCUMENT</p>
  <h1 class="doc-title">{safe_subject}</h1>
  <p class="draft-pill">DRAFT FOR REVIEW ONLY &mdash; LEGAL INFORMATION, NOT LEGAL ADVICE</p>
  <div class="accent-bar"></div>

  <div class="meta-box">
    <p><b>Document Type:</b> {safe_template}</p>
    <p><b>From:</b> {safe_sender} &nbsp;&nbsp;|&nbsp;&nbsp; <b>To:</b> {safe_recipient}</p>
    <p><b>Date Prepared:</b> {safe_date}</p>
  </div>

  {"".join(body_parts)}
  {signature_html}
  {disclaimer_html}
</body>
</html>"""


def export_draft_as_pdf(
    *,
    subject: str,
    template_label: str,
    sender_name: str,
    recipient_name: str,
    draft_text: str,
    date_label: str | None = None,
) -> bytes:
    """Render the edited draft as a styled, multi-page A4 PDF with ₹ support."""
    import pymupdf

    prepared_date = date_label or datetime.now(timezone.utc).strftime("%d %B %Y")

    reg_dir, reg_file = _find_first_font(_REGULAR_FONT_CANDIDATES)
    bold_dir, bold_file = _find_first_font(_BOLD_FONT_CANDIDATES)

    css_font_face = ""
    archive = None
    font_family = "sans-serif"

    if reg_dir and reg_file:
        archive = pymupdf.Archive(reg_dir)
        font_family = "'LegalEaseSans', sans-serif"
        css_font_face = f"@font-face {{ font-family: 'LegalEaseSans'; src: url({reg_file}); font-weight: normal; }}"
        if bold_dir and bold_file and bold_dir == reg_dir:
            css_font_face += (
                f"\n@font-face {{ font-family: 'LegalEaseSans'; src: url({bold_file}); font-weight: bold; }}"
            )

    html_doc = _build_pdf_html(
        subject=subject,
        template_label=template_label,
        sender_name=sender_name,
        recipient_name=recipient_name,
        draft_text=draft_text,
        date_label=prepared_date,
        font_family=font_family,
    )

    story = pymupdf.Story(html=html_doc, user_css=css_font_face, archive=archive)
    mediabox = pymupdf.Rect(0, 0, A4_WIDTH_PT, A4_HEIGHT_PT)
    where = pymupdf.Rect(
        MARGIN_X_PT,
        MARGIN_TOP_PT,
        A4_WIDTH_PT - MARGIN_X_PT,
        A4_HEIGHT_PT - MARGIN_BOTTOM_PT,
    )

    raw_pdf = io.BytesIO()
    writer = pymupdf.DocumentWriter(raw_pdf)
    more = True
    while more:
        device = writer.begin_page(mediabox)
        more, _ = story.place(where)
        story.draw(device)
        writer.end_page()
    writer.close()

    # Re-open to stamp clean footer + page numbers across every page (multi-page safe)
    pdf = pymupdf.open(stream=raw_pdf.getvalue(), filetype="pdf")
    total_pages = len(pdf)
    footer_y = A4_HEIGHT_PT - 28
    for idx, page in enumerate(pdf, start=1):
        # Subtle divider line above footer
        page.draw_line(
            pymupdf.Point(MARGIN_X_PT, footer_y - 10),
            pymupdf.Point(A4_WIDTH_PT - MARGIN_X_PT, footer_y - 10),
            color=(0.80, 0.84, 0.88),
            width=0.5,
        )
        page.insert_text(
            pymupdf.Point(MARGIN_X_PT, footer_y),
            "LegalEase AI — Draft for review only | Legal information, not legal advice.",
            fontsize=7.5,
            color=(0.39, 0.45, 0.55),
        )
        page_label = f"Page {idx} of {total_pages}"
        page.insert_text(
            pymupdf.Point(A4_WIDTH_PT - MARGIN_X_PT - 52, footer_y),
            page_label,
            fontsize=7.5,
            color=(0.39, 0.45, 0.55),
        )

    final_bytes = pdf.tobytes(deflate=True)
    pdf.close()
    return final_bytes


def _add_paragraph_bottom_border(paragraph, color_hex: str = "0D9488", sz: str = "12") -> None:
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn

    p_pr = paragraph._p.get_or_add_pPr()
    p_bdr = OxmlElement("w:pBdr")
    bottom = OxmlElement("w:bottom")
    bottom.set(qn("w:val"), "single")
    bottom.set(qn("w:sz"), sz)
    bottom.set(qn("w:space"), "4")
    bottom.set(qn("w:color"), color_hex)
    p_bdr.append(bottom)
    p_pr.append(p_bdr)


def _shade_paragraph(paragraph, fill_hex: str = "F0FDFA") -> None:
    from docx.oxml import parse_xml
    from docx.oxml.ns import nsdecls

    shd = parse_xml(f'<w:shd {nsdecls("w")} w:fill="{fill_hex}"/>')
    paragraph._p.get_or_add_pPr().append(shd)


def _append_inline_md_runs(paragraph, text: str, font_name: str = "Calibri", size_pt: float = 10.5) -> None:
    from docx.shared import Pt, RGBColor

    parts = re.split(r"(\*\*.+?\*\*)", text)
    for part in parts:
        if not part:
            continue
        is_bold = part.startswith("**") and part.endswith("**") and len(part) > 4
        value = part[2:-2] if is_bold else part
        run = paragraph.add_run(value)
        run.bold = is_bold
        run.font.name = font_name
        run.font.size = Pt(size_pt)
        run.font.color.rgb = RGBColor(0x1E, 0x29, 0x3B)


def export_draft_as_docx(
    *,
    subject: str,
    template_label: str,
    sender_name: str,
    recipient_name: str,
    draft_text: str,
    date_label: str | None = None,
) -> bytes:
    """Create an editable Microsoft Word (.docx) A4 document preserving ₹ and formatting."""
    from docx import Document
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.shared import Mm, Pt, RGBColor

    prepared_date = date_label or datetime.now(timezone.utc).strftime("%d %B %Y")
    font_name = "Calibri"

    doc = Document()
    section = doc.sections[0]
    section.page_width = Mm(210)
    section.page_height = Mm(297)
    section.top_margin = Mm(19)
    section.bottom_margin = Mm(19)
    section.left_margin = Mm(20)
    section.right_margin = Mm(20)

    # Normal style defaults
    normal_style = doc.styles["Normal"]
    normal_style.font.name = font_name
    normal_style.font.size = Pt(10.5)
    normal_style.font.color.rgb = RGBColor(0x1E, 0x29, 0x3B)

    # Running footer across all pages
    footer = section.footer
    fp = footer.paragraphs[0]
    fp.alignment = WD_ALIGN_PARAGRAPH.CENTER
    frun = fp.add_run("LegalEase AI — Draft for review only | Legal information, not legal advice.")
    frun.font.name = font_name
    frun.font.size = Pt(8)
    frun.font.color.rgb = RGBColor(0x64, 0x74, 0x8B)

    # Brand tag
    brand = doc.add_paragraph()
    brand.paragraph_format.space_after = Pt(2)
    br = brand.add_run("LEGALEASE AI • FORMAL DRAFT DOCUMENT")
    br.bold = True
    br.font.name = font_name
    br.font.size = Pt(8.5)
    br.font.color.rgb = RGBColor(0x0D, 0x94, 0x88)

    # Main subject title
    title = doc.add_paragraph()
    title.paragraph_format.space_before = Pt(0)
    title.paragraph_format.space_after = Pt(3)
    tr = title.add_run(subject.strip() or "Legal Draft Document")
    tr.bold = True
    tr.font.name = font_name
    tr.font.size = Pt(16)
    tr.font.color.rgb = RGBColor(0x0F, 0x17, 0x2A)

    # Draft pill subtitle with teal underline
    sub = doc.add_paragraph()
    sub.paragraph_format.space_after = Pt(10)
    sr = sub.add_run("DRAFT FOR REVIEW ONLY — LEGAL INFORMATION, NOT LEGAL ADVICE")
    sr.bold = True
    sr.font.name = font_name
    sr.font.size = Pt(8.5)
    sr.font.color.rgb = RGBColor(0x0F, 0x76, 0x6E)
    _add_paragraph_bottom_border(sub, color_hex="0D9488", sz="12")

    # Compact metadata block
    meta_table = doc.add_table(rows=3, cols=2)
    meta_table.autofit = True
    meta_rows = [
        ("Document Type", template_label.strip() or "Formal Draft"),
        ("From / To", f"{sender_name.strip() or '[Not specified]'}  →  {recipient_name.strip() or '[Not specified]'}"),
        ("Date Prepared", prepared_date),
    ]
    for idx, (label, val) in enumerate(meta_rows):
        key_cell, val_cell = meta_table.rows[idx].cells
        kp = key_cell.paragraphs[0]
        kp.paragraph_format.space_after = Pt(2)
        kr = kp.add_run(label)
        kr.bold = True
        kr.font.name = font_name
        kr.font.size = Pt(9)
        kr.font.color.rgb = RGBColor(0x33, 0x41, 0x55)

        vp = val_cell.paragraphs[0]
        vp.paragraph_format.space_after = Pt(2)
        vr = vp.add_run(val)
        vr.font.name = font_name
        vr.font.size = Pt(9)
        vr.font.color.rgb = RGBColor(0x0F, 0x17, 0x2A)

    spacer = doc.add_paragraph()
    spacer.paragraph_format.space_after = Pt(6)

    # Complete edited draft body
    for kind, content in _parse_draft_blocks(draft_text):
        if kind == "heading":
            p = doc.add_paragraph()
            p.paragraph_format.space_before = Pt(10)
            p.paragraph_format.space_after = Pt(4)
            r = p.add_run(_strip_inline_md(content))
            r.bold = True
            r.font.name = font_name
            r.font.size = Pt(11.5)
            r.font.color.rgb = RGBColor(0x0F, 0x17, 0x2A)
        elif kind == "hr":
            p = doc.add_paragraph()
            p.paragraph_format.space_before = Pt(4)
            p.paragraph_format.space_after = Pt(6)
            _add_paragraph_bottom_border(p, color_hex="CBD5E1", sz="4")
        elif kind == "bullet":
            p = doc.add_paragraph(style="List Bullet")
            p.paragraph_format.space_after = Pt(3)
            _append_inline_md_runs(p, content, font_name=font_name, size_pt=10.5)
        elif kind == "numbered":
            p = doc.add_paragraph()
            p.paragraph_format.left_indent = Mm(6)
            p.paragraph_format.space_after = Pt(3)
            _append_inline_md_runs(p, content, font_name=font_name, size_pt=10.5)
        elif kind == "meta":
            p = doc.add_paragraph()
            p.paragraph_format.space_after = Pt(3)
            _append_inline_md_runs(p, content, font_name=font_name, size_pt=10.5)
        else:
            p = doc.add_paragraph()
            p.paragraph_format.space_after = Pt(6)
            p.paragraph_format.line_spacing = 1.2
            lines = content.split("\n")
            for idx, line in enumerate(lines):
                if idx > 0:
                    p.add_run("\n")
                _append_inline_md_runs(p, line, font_name=font_name, size_pt=10.5)

    # Signature section (only appended if the edited draft doesn't already include one)
    if not _has_signature_block(draft_text):
        sig_intro = doc.add_paragraph()
        sig_intro.paragraph_format.space_before = Pt(18)
        sig_intro.paragraph_format.space_after = Pt(24)
        sig_intro.add_run("Sincerely,")

        sig_line = doc.add_paragraph()
        sig_line.paragraph_format.space_after = Pt(2)
        sr_line = sig_line.add_run("_______________________________")
        sr_line.font.color.rgb = RGBColor(0x47, 0x55, 0x69)

        sig_name = doc.add_paragraph()
        sig_name.paragraph_format.space_after = Pt(1)
        sn = sig_name.add_run(sender_name.strip() or "[Insert Sender Name]")
        sn.bold = True
        sn.font.name = font_name
        sn.font.size = Pt(10.5)

        sig_date = doc.add_paragraph()
        sig_date.paragraph_format.space_after = Pt(10)
        sd = sig_date.add_run(f"Date: {prepared_date}")
        sd.font.size = Pt(9)
        sd.font.color.rgb = RGBColor(0x47, 0x55, 0x69)

    # Shaded legal disclaimer box
    disc = doc.add_paragraph()
    disc.paragraph_format.space_before = Pt(16)
    disc.paragraph_format.space_after = Pt(0)
    disc.paragraph_format.left_indent = Mm(2)
    disc.paragraph_format.right_indent = Mm(2)
    _shade_paragraph(disc, fill_hex="F0FDFA")
    dt = disc.add_run("LEGAL DISCLAIMER: ")
    dt.bold = True
    dt.font.name = font_name
    dt.font.size = Pt(8.5)
    dt.font.color.rgb = RGBColor(0x0F, 0x76, 0x6E)
    db = disc.add_run(DISCLAIMER_TEXT)
    db.font.name = font_name
    db.font.size = Pt(8.5)
    db.font.color.rgb = RGBColor(0x33, 0x41, 0x55)

    out = io.BytesIO()
    doc.save(out)
    return out.getvalue()


def export_draft_as_txt(
    *,
    subject: str,
    template_label: str,
    sender_name: str,
    recipient_name: str,
    draft_text: str,
    date_label: str | None = None,
) -> bytes:
    """Export the edited draft as UTF-8 plain text with preserved disclaimer."""
    prepared_date = date_label or datetime.now(timezone.utc).strftime("%d %B %Y")
    parts = [
        "LEGALEASE AI - FORMAL DRAFT DOCUMENT",
        f"Subject: {subject.strip() or 'Legal Draft Document'}",
        f"Document Type: {template_label.strip() or 'Formal Draft'}",
        f"From: {sender_name.strip() or '[Not specified]'}",
        f"To: {recipient_name.strip() or '[Not specified]'}",
        f"Date Prepared: {prepared_date}",
        "=" * 64,
        "",
        draft_text.strip(),
    ]

    if not _has_signature_block(draft_text):
        parts.extend(
            [
                "",
                "Sincerely,",
                "",
                "_______________________________",
                sender_name.strip() or "[Insert Sender Name]",
                f"Date: {prepared_date}",
            ]
        )

    if not _has_disclaimer(draft_text):
        parts.extend(
            [
                "",
                "-" * 64,
                f"LEGAL DISCLAIMER: {DISCLAIMER_TEXT}",
            ]
        )
    else:
        parts.extend(
            [
                "",
                "-" * 64,
                "LegalEase AI — Legal information, not legal advice.",
            ]
        )

    return ("\n".join(parts) + "\n").encode("utf-8")
