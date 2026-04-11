"""
routes/analyze.py — POST /analyze

Called by Spring Boot right after every file upload.
Downloads file from IPFS, extracts text, detects PII, generates summary + tags.
NEVER crashes — always returns valid JSON even on failure.
"""

import logging
from fastapi import APIRouter
from models.schemas import AnalyzeRequest, AnalyzeResponse
from services.extractor import fetch_file_bytes, extract_text
from services.openai_service import (
    detect_pii,
    detect_pii_from_image,
    summarize_and_tag,
    summarize_and_tag_image,
)

logger = logging.getLogger(__name__)
router = APIRouter()

# Safe fallback response — returned on any failure
def _empty_response() -> AnalyzeResponse:
    return AnalyzeResponse(
        summary="",
        tags=[],
        pii_detected=False,
        pii_warning=None,
    )


@router.post("/analyze", response_model=AnalyzeResponse)
async def analyze_file(request: AnalyzeRequest) -> AnalyzeResponse:
    """
    Analyze a file uploaded to IPFS.

    Steps:
      1. Download file bytes from signed URL
      2. Extract text (or base64 for images)
      3. Detect PII
      4. Summarize and tag
      5. Return combined result
    """
    logger.info(f"[/analyze] cid={request.cid} file={request.filename} type={request.mimeType}")

    # ── Step 1: Fetch file bytes ──────────────────────────────────────────────
    try:
        file_bytes = fetch_file_bytes(request.signedUrl)
        logger.info(f"[/analyze] Fetched {len(file_bytes)} bytes from IPFS")
    except Exception as e:
        logger.error(f"[/analyze] Failed to fetch file: {e}")
        return _empty_response()

    # ── Step 2: Extract text ──────────────────────────────────────────────────
    try:
        content, is_image = extract_text(request.mimeType, file_bytes)
    except Exception as e:
        logger.error(f"[/analyze] Text extraction failed: {e}")
        return _empty_response()

    # ── Step 3 + 4: PII detection + summarization ─────────────────────────────
    try:
        if is_image:
            # GPT-4o vision path
            pii_result = detect_pii_from_image(content, request.mimeType)
            summary_result = summarize_and_tag_image(content, request.mimeType)
        else:
            # Text path
            if not content.strip():
                logger.warning(f"[/analyze] Empty text extracted for {request.filename}")
                return _empty_response()

            pii_result = detect_pii(content)
            summary_result = summarize_and_tag(content)

    except Exception as e:
        logger.error(f"[/analyze] AI analysis failed: {e}")
        return _empty_response()

    # ── Step 5: Build and return response ────────────────────────────────────
    response = AnalyzeResponse(
        summary=summary_result.get("summary", ""),
        tags=summary_result.get("tags", []),
        pii_detected=pii_result.get("pii_detected", False),
        pii_warning=pii_result.get("pii_warning"),
    )

    logger.info(
        f"[/analyze] Done — pii={response.pii_detected} "
        f"tags={response.tags} summary_len={len(response.summary)}"
    )
    return response