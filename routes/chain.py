"""
routes/chain.py — POST /chain/analyze

Called when a user views a file's blockchain history.
AI reads the raw event log and returns:
  - Plain English summary
  - Risk level (low / medium / high)
  - Anomalies detected
  - Insights + recommendations

This makes raw blockchain data human-readable and actionable.
"""

import logging
from datetime import datetime
from fastapi import APIRouter
from models.schemas import ChainAnalyzeRequest, ChainAnalyzeResponse, BlockchainEvent
from services.openai_service import analyze_blockchain_events

logger = logging.getLogger(__name__)
router = APIRouter()


def _format_events(events: list[BlockchainEvent]) -> str:
    """
    Convert raw blockchain events into a readable formatted string for the LLM.

    Example output:
      UPLOADED by 0xABC... on March 1 2025 at 14:34
      ACCESS_GRANTED to 0xDEF... on March 4 2025 at 09:00
      ACCESSED by 0xDEF... on March 5 2025 at 10:12
    """
    lines = []
    for event in events:
        # Try to parse and reformat the timestamp
        try:
            ts = datetime.fromisoformat(event.timestamp)
            formatted_ts = ts.strftime("%B %d %Y at %H:%M")
        except Exception:
            # If raw timestamp looks like a Unix epoch, convert it
            try:
                epoch = float(event.timestamp)
                from datetime import timezone
                ts = datetime.fromtimestamp(epoch, tz=timezone.utc)
                formatted_ts = ts.strftime("%B %d %Y at %H:%M UTC")
            except (ValueError, OSError):
                formatted_ts = event.timestamp  # fallback to raw as last resort

        # Human-friendly action descriptions
        action = event.action.upper()
        actor = event.actor

        if action == "UPLOADED":
            lines.append(f"UPLOADED by {actor} on {formatted_ts}")
        elif action == "ACCESS_GRANTED":
            lines.append(f"ACCESS_GRANTED to {actor} on {formatted_ts}")
        elif action == "ACCESS_REVOKED":
            lines.append(f"ACCESS_REVOKED from {actor} on {formatted_ts}")
        elif action == "ACCESSED":
            lines.append(f"ACCESSED by {actor} on {formatted_ts}")
        elif action == "DELETED":
            lines.append(f"DELETED by {actor} on {formatted_ts}")
        else:
            lines.append(f"{action} by {actor} on {formatted_ts}")

    return "\n".join(lines)


@router.post("/chain/analyze", response_model=ChainAnalyzeResponse)
async def chain_analyze(request: ChainAnalyzeRequest) -> ChainAnalyzeResponse:
    """
    Analyze blockchain event log for a file.

    Steps:
      1. Format raw events into readable text
      2. Send to GPT-4o for security analysis
      3. Return structured insights
    """
    logger.info(
        f"[/chain/analyze] cid={request.cid} file={request.filename} "
        f"events={len(request.events)}"
    )

    if not request.events:
        return ChainAnalyzeResponse(
            summary="No blockchain events recorded for this file yet.",
            risk_level="low",
            anomalies=[],
            insights=["This file has no on-chain activity yet."],
            recommendation=None,
        )

    # ── Step 1: Format events ─────────────────────────────────────────────────
    events_text = _format_events(request.events)
    logger.info(f"[/chain/analyze] Formatted events:\n{events_text}")

    # ── Step 2: Call GPT-4o ───────────────────────────────────────────────────
    result = analyze_blockchain_events(request.filename, events_text)

    # ── Step 3: Validate and return ───────────────────────────────────────────
    valid_risk_levels = {"low", "medium", "high"}
    risk_level = result.get("risk_level", "low").lower()
    if risk_level not in valid_risk_levels:
        risk_level = "low"

    response = ChainAnalyzeResponse(
        summary=result.get("summary", ""),
        risk_level=risk_level,
        anomalies=result.get("anomalies", []),
        insights=result.get("insights", []),
        recommendation=result.get("recommendation") or None,
    )

    logger.info(
        f"[/chain/analyze] Done — risk={response.risk_level} "
        f"anomalies={len(response.anomalies)}"
    )
    return response