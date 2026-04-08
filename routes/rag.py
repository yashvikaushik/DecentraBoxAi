"""
routes/rag.py — POST /rag/query

The KILLER FEATURE of DecentraBox.
User asks a natural language question about their files.
AI reasons over BOTH file content AND blockchain history.

Examples:
  "Which files contain payment terms?"
  "Have any files been accessed by someone else?"
  "Which files have sensitive information?"
  "What happened to my files last week?"
"""

import logging
from fastapi import APIRouter
from models.schemas import RagRequest, RagResponse, FileContext
from services.embeddings import find_relevant_files
from services.openai_service import answer_rag_query
from services.extractor import fetch_file_bytes, extract_text
from services.openai_service import should_fetch_full_content

logger = logging.getLogger(__name__)
router = APIRouter()

# Keywords that suggest the question needs full file content
CONTENT_KEYWORDS = [
    "mention", "contain", "say", "include", "about",
    "discuss", "refer", "payment", "clause", "term",
    "sensitive", "pii", "personal", "data", "details",
    "contract", "agreement", "section",
]

# Keywords that suggest the question needs blockchain history
HISTORY_KEYWORDS = [
    "accessed", "access", "who", "when", "history",
    "event", "uploaded", "granted", "wallet", "times",
    "recently", "last week", "last month", "suspicious",
    "shared", "revoke","explain",
]


def _needs_full_content(question: str) -> bool:
    """Heuristic: does the question need full file text?"""
    q = question.lower()
    return any(kw in q for kw in CONTENT_KEYWORDS)


def _build_context_block(file: FileContext, full_text: str = "") -> str:
    """
    Build a rich context string for one file.
    Includes metadata, blockchain history, and optionally full text.
    """
    lines = [
        f"File: {file.filename}",
        f"CID: {file.cid}",
    ]

    if file.summary:
        lines.append(f"Summary: {file.summary}")

    if file.tags:
        lines.append(f"Tags: {', '.join(file.tags)}")

    if file.blockchainEvents:
        lines.append("Blockchain history:")
        for event in file.blockchainEvents:
            lines.append(f"  - {event.action} by {event.actor} on {event.timestamp}")
    else:
        lines.append("Blockchain history: No events recorded yet.")

    if full_text.strip():
        # Trim to avoid token overflow
        trimmed = full_text[:3000]
        if len(full_text) > 3000:
            trimmed += "\n[...content truncated...]"
        lines.append(f"\nFull document content:\n{trimmed}")

    return "\n".join(lines)


@router.post("/rag/query", response_model=RagResponse)
async def rag_query(request: RagRequest) -> RagResponse:
    """
    Answer a user's natural language question about their files.

    Steps:
      1. Use embeddings to find the most relevant files
      2. Decide if full content is needed
      3. Build rich context blocks
      4. Ask GPT-4o and return the answer
    """
    logger.info(f"[/rag/query] userId={request.userId} question='{request.question}'")
    logger.info(f"[/rag/query] Total files: {len(request.files)}")

    if not request.files:
        return RagResponse(
            answer="You don't have any files yet. Upload some files first!",
            files_referenced=[],
            confidence="high",
        )

    # ── Step 1: Find relevant files via embeddings ────────────────────────────
    file_dicts = [f.model_dump() for f in request.files]
    relevant_dicts = find_relevant_files(request.question, file_dicts, top_k=5)

    # Map back to FileContext objects
    cid_to_file = {f.cid: f for f in request.files}
    relevant_files = [cid_to_file[d["cid"]] for d in relevant_dicts if d["cid"] in cid_to_file]

    logger.info(f"[/rag/query] Using {len(relevant_files)} relevant files after embedding search")

    # ── Step 2: Fetch full content if needed ─────────────────────────────────
    needs_content = should_fetch_full_content(request.question)
    context_blocks = []

    for file in relevant_files:
        full_text = ""
        if needs_content:
            try:
                file_bytes = fetch_file_bytes(file.signedUrl)
                content, is_image = extract_text(
                    # We don't have mimeType in FileContext — guess from filename
                    _guess_mime_from_filename(file.filename),
                    file_bytes
                )
                if not is_image:
                    full_text = content
                # Skip images for content-based RAG (no vision in loop)
            except Exception as e:
                logger.warning(f"[/rag/query] Could not fetch content for {file.filename}: {e}")

        block = _build_context_block(file, full_text=full_text)
        context_blocks.append(block)

    # ── Step 3: Call GPT-4o ───────────────────────────────────────────────────
    result = answer_rag_query(request.question, context_blocks)

    logger.info(f"[/rag/query] Answer confidence={result.get('confidence')} "
                f"files_referenced={result.get('files_referenced')}")

    return RagResponse(
        answer=result.get("answer", ""),
        files_referenced=result.get("files_referenced", []),
        confidence=result.get("confidence", "medium"),
    )


def _guess_mime_from_filename(filename: str) -> str:
    """Guess MIME type from file extension."""
    name = filename.lower()
    if name.endswith(".pdf"):
        return "application/pdf"
    elif name.endswith(".docx"):
        return "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    elif name.endswith(".doc"):
        return "application/msword"
    elif name.endswith(".txt"):
        return "text/plain"
    elif name.endswith(".csv"):
        return "text/csv"
    elif name.endswith((".jpg", ".jpeg")):
        return "image/jpeg"
    elif name.endswith(".png"):
        return "image/png"
    else:
        return "text/plain"