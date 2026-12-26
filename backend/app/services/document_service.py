"""
Service layer for Phase 3 & 9 document handling and text extraction.

User-approved third-party parsing packages:
- pypdf (digital PDF text extraction)
- python-docx (Word .docx paragraphs & tables extraction)
- pymupdf (rendering scanned PDF pages to images for OCR + PDF fallback)
- Pillow + pytesseract (OCR for scanned PDF pages & image uploads; requires local Tesseract OCR engine)

Stores uploaded files privately inside backend/uploads/ using safe UUID names.
"""

import io
import os
from pathlib import Path
import shutil
from uuid import uuid4

# Absolute path to backend/uploads/
BACKEND_DIR = Path(__file__).resolve().parents[2]
UPLOAD_DIR = (BACKEND_DIR / "uploads").resolve()

IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".tif", ".tiff"}
ALLOWED_EXTENSIONS = {".txt", ".pdf", ".docx", *IMAGE_EXTENSIONS}
MAX_FILE_SIZE_BYTES = 10 * 1024 * 1024  # 10 MB
MAX_OCR_PAGES = 10

_TESSERACT_CANDIDATES = (
    r"C:\Program Files\Tesseract-OCR\tesseract.exe",
    r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
)


class DocumentValidationError(ValueError):
    """Raised when an uploaded file fails validation or text extraction checks."""


def sanitize_display_filename(raw_filename: str | None) -> str:
    """Keep only the base filename so directory traversal characters are stripped."""
    name = (raw_filename or "").replace("\\", "/").split("/")[-1].strip()
    return name or "document.txt"


def find_tesseract_binary() -> str | None:
    """Locate the Tesseract OCR executable on PATH or standard Windows install locations."""
    env_cmd = os.getenv("TESSERACT_CMD", "").strip()
    if env_cmd and Path(env_cmd).is_file():
        return env_cmd
    from_path = shutil.which("tesseract")
    if from_path:
        return from_path
    for candidate in _TESSERACT_CANDIDATES:
        if Path(candidate).is_file():
            return candidate
    local_app = os.getenv("LOCALAPPDATA", "")
    if local_app:
        user_candidate = Path(local_app) / "Programs" / "Tesseract-OCR" / "tesseract.exe"
        if user_candidate.is_file():
            return str(user_candidate)
    return None


def _ocr_pil_image(image) -> str:
    """Run Tesseract OCR on a Pillow Image object."""
    import pytesseract

    tesseract_path = find_tesseract_binary()
    if not tesseract_path:
        raise DocumentValidationError(
            "Scanned image/PDF OCR requires the Tesseract OCR engine installed on Windows "
            "(for example via UB Mannheim Tesseract installer or 'winget install UB-Mannheim.TesseractOCR'). "
            "Digital PDF, DOCX, and TXT files work without Tesseract."
        )
    pytesseract.pytesseract.tesseract_cmd = tesseract_path
    return (pytesseract.image_to_string(image) or "").strip()


def _extract_from_txt(data: bytes) -> tuple[str, str]:
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise DocumentValidationError(
            "Text file must be valid UTF-8 plain text (.txt)."
        ) from exc
    return text.strip(), "text_utf8"


def _extract_from_docx(data: bytes) -> tuple[str, str]:
    from docx import Document

    try:
        doc = Document(io.BytesIO(data))
    except Exception as exc:
        raise DocumentValidationError(
            "Could not read this .docx file. Make sure it is a valid Word (.docx) document."
        ) from exc

    parts: list[str] = []
    for p in doc.paragraphs:
        if p.text.strip():
            parts.append(p.text.strip())
    for table in doc.tables:
        for row in table.rows:
            cells = [cell.text.strip() for cell in row.cells if cell.text.strip()]
            if cells:
                parts.append(" | ".join(cells))
    return "\n".join(parts).strip(), "python_docx"


def _extract_from_pdf(data: bytes) -> tuple[str, str]:
    from pypdf import PdfReader

    extracted_pages: list[str] = []
    try:
        reader = PdfReader(io.BytesIO(data))
        for page_num, page in enumerate(reader.pages, start=1):
            page_text = (page.extract_text() or "").strip()
            if page_text:
                extracted_pages.append(f"[[PAGE {page_num}]]\n{page_text}")
    except Exception as exc:
        raise DocumentValidationError(
            "Could not read this PDF file. It may be corrupted or password-protected."
        ) from exc

    combined = "\n\n".join(extracted_pages).strip()
    if combined:
        return combined, "pypdf"

    # Fallback: try PyMuPDF text extraction, then OCR for scanned PDFs.
    try:
        import pymupdf
        from PIL import Image
    except Exception as exc:
        raise DocumentValidationError(
            "This PDF has no selectable text. Scanned PDF extraction requires PyMuPDF and Tesseract OCR."
        ) from exc

    pdf_doc = None
    try:
        pdf_doc = pymupdf.open(stream=data, filetype="pdf")
        fitz_pages: list[str] = []
        for page_num, page in enumerate(pdf_doc, start=1):
            t = (page.get_text() or "").strip()
            if t:
                fitz_pages.append(f"[[PAGE {page_num}]]\n{t}")
        fitz_text = "\n\n".join(fitz_pages).strip()
        if fitz_text:
            return fitz_text, "pymupdf"

        # Scanned PDF detected — render pages and run OCR.
        ocr_pages: list[str] = []
        pages_to_scan = min(len(pdf_doc), MAX_OCR_PAGES)
        for idx in range(pages_to_scan):
            pix = pdf_doc[idx].get_pixmap(dpi=200)
            img = Image.open(io.BytesIO(pix.tobytes("png")))
            ocr_text = _ocr_pil_image(img)
            if ocr_text:
                ocr_pages.append(f"[[PAGE {idx + 1}]]\n{ocr_text}")
        return "\n\n".join(ocr_pages).strip(), "pymupdf_ocr"
    except DocumentValidationError:
        raise
    except Exception as exc:
        raise DocumentValidationError(
            "Could not extract text from this scanned PDF."
        ) from exc
    finally:
        if pdf_doc is not None:
            pdf_doc.close()


def _extract_from_image(data: bytes) -> tuple[str, str]:
    from PIL import Image

    try:
        image = Image.open(io.BytesIO(data))
    except Exception as exc:
        raise DocumentValidationError(
            "Could not open this image file. Please upload a valid PNG, JPG, WEBP, or TIFF scan."
        ) from exc
    return _ocr_pil_image(image), "tesseract_ocr"


def validate_and_extract_text(filename: str, data: bytes) -> str:
    """Backwards-compatible wrapper returning only the extracted text string."""
    text, _ = validate_and_extract_document(filename, data)
    return text


def validate_and_extract_document(filename: str, data: bytes) -> tuple[str, str]:
    """
    Validate file extension, size, and non-emptiness, then extract text using
    the matching parser (.txt, .pdf, .docx, or scanned image OCR).
    Returns (extracted_text, extraction_method).
    """
    suffix = Path(filename).suffix.lower()
    if suffix not in ALLOWED_EXTENSIONS:
        allowed_str = ", ".join(sorted(ALLOWED_EXTENSIONS))
        raise DocumentValidationError(
            f"Unsupported file format '{suffix or 'unknown'}'. Supported formats: {allowed_str}."
        )

    if not data:
        raise DocumentValidationError("The uploaded file is empty.")

    if len(data) > MAX_FILE_SIZE_BYTES:
        raise DocumentValidationError(
            "File is too large. Maximum allowed size is 10 MB."
        )

    if suffix == ".txt":
        cleaned, method = _extract_from_txt(data)
    elif suffix == ".docx":
        cleaned, method = _extract_from_docx(data)
    elif suffix == ".pdf":
        cleaned, method = _extract_from_pdf(data)
    else:
        cleaned, method = _extract_from_image(data)

    if not cleaned:
        raise DocumentValidationError(
            "No readable text could be extracted from this file."
        )

    return cleaned, method


def save_upload_locally(data: bytes, original_filename: str = "document.txt") -> str:
    """
    Save uploaded bytes inside backend/uploads/ under a random UUID filename
    preserving the validated extension. Returns stored filename only.
    """
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    suffix = Path(original_filename).suffix.lower()
    if suffix not in ALLOWED_EXTENSIONS:
        suffix = ".bin"
    stored_filename = f"{uuid4().hex}{suffix}"
    target_path = (UPLOAD_DIR / stored_filename).resolve()

    if UPLOAD_DIR not in target_path.parents:
        raise DocumentValidationError("Invalid storage destination.")

    target_path.write_bytes(data)
    return stored_filename


def remove_local_upload(stored_filename: str | None) -> bool:
    """Safely delete a stored file from backend/uploads/."""
    if not stored_filename:
        return False

    safe_name = Path(stored_filename).name
    if not safe_name or safe_name == ".gitkeep":
        return False

    target_path = (UPLOAD_DIR / safe_name).resolve()
    if UPLOAD_DIR not in target_path.parents:
        return False

    if target_path.is_file():
        target_path.unlink()
        return True
    return False
