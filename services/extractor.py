"""
extractor.py — Fetches files from IPFS signed URLs and extracts text content.
Supports: PDF, DOCX, TXT, and images (via GPT-4o vision).
"""

import io
import base64
import logging
import requests

logger = logging.getLogger(__name__)


MAX_FILE_SIZE_BYTES = 50 * 1024 * 1024  # 50 MB hard limit


def fetch_file_bytes(signed_url: str) -> bytes:
    """Download file bytes from a Pinata signed URL."""
    response = requests.get(signed_url, timeout=30, stream=True)
    response.raise_for_status()

    content_length = response.headers.get("Content-Length")
    if content_length and int(content_length) > MAX_FILE_SIZE_BYTES:
        raise ValueError(
            f"File too large: {int(content_length) / (1024*1024):.1f} MB "
            f"(limit is {MAX_FILE_SIZE_BYTES // (1024*1024)} MB)"
        )

    chunks = []
    total = 0
    for chunk in response.iter_content(chunk_size=1024 * 1024):
        total += len(chunk)
        if total > MAX_FILE_SIZE_BYTES:
            raise ValueError(
                f"File exceeds {MAX_FILE_SIZE_BYTES // (1024*1024)} MB limit during download"
            )
        chunks.append(chunk)

    return b"".join(chunks)


def extract_text_from_pdf(file_bytes: bytes) -> str:
    """Extract all text from a PDF using pdfplumber."""
    import pdfplumber

    text_parts = []
    with pdfplumber.open(io.BytesIO(file_bytes)) as pdf:
        for page in pdf.pages:
            page_text = page.extract_text()
            if page_text:
                text_parts.append(page_text)

    return "\n".join(text_parts)


def extract_text_from_docx(file_bytes: bytes) -> str:
    """Extract all text from a DOCX file using python-docx."""
    from docx import Document

    doc = Document(io.BytesIO(file_bytes))
    paragraphs = [para.text for para in doc.paragraphs if para.text.strip()]
    return "\n".join(paragraphs)


def extract_text_from_txt(file_bytes: bytes) -> str:
    """Decode plain text bytes."""
    try:
        return file_bytes.decode("utf-8")
    except UnicodeDecodeError:
        return file_bytes.decode("latin-1", errors="replace")


def encode_image_base64(file_bytes: bytes) -> str:
    """Encode image bytes as base64 string for GPT-4o vision."""
    return base64.b64encode(file_bytes).decode("utf-8")


def extract_text(mime_type: str, file_bytes: bytes) -> tuple[str, bool]:
    """
    Main dispatcher — extracts text based on MIME type.

    Returns:
        (text: str, is_image: bool)
        is_image=True means caller should use GPT-4o vision with base64
    """
    mime = mime_type.lower()

    if mime == "application/pdf":
        text = extract_text_from_pdf(file_bytes)
        return text, False

    elif mime in (
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "application/msword",
    ):
        text = extract_text_from_docx(file_bytes)
        return text, False

    elif mime in ("text/plain", "text/csv", "text/markdown"):
        text = extract_text_from_txt(file_bytes)
        return text, False

    elif mime.startswith("image/"):
        # Caller will use base64 + GPT-4o vision
        return encode_image_base64(file_bytes), True

    else:
        logger.warning(f"Unsupported MIME type: {mime_type} — skipping extraction")
        return "", False