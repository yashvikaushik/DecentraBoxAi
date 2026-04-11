"""
openai_service.py — All OpenAI / LangChain calls.
Uses GPT-4o for: file analysis, PII detection, RAG query, chain analysis.
"""

import os
import json
import logging
from typing import Optional

from langchain_openai import ChatOpenAI
from langchain.schema import SystemMessage, HumanMessage

logger = logging.getLogger(__name__)

# ── Model setup ────────────────────────────────────────────────────────────────
MODEL = "gpt-4o"

def _get_llm(temperature: float = 0.3) -> ChatOpenAI:
    """Create a LangChain ChatOpenAI instance."""
    return ChatOpenAI(
        model=MODEL,
        temperature=temperature,
        openai_api_key=os.getenv("OPENAI_API_KEY"),
        model_kwargs={"response_format": {"type": "json_object"}},
    )


def _get_llm_text(temperature: float = 0.5) -> ChatOpenAI:
    """LLM without forced JSON (for free-form answers)."""
    return ChatOpenAI(
        model=MODEL,
        temperature=temperature,
        openai_api_key=os.getenv("OPENAI_API_KEY"),
    )


# ── PII Detection ──────────────────────────────────────────────────────────────
def detect_pii(text: str) -> dict:
    """
    Detect PII in document text.
    Returns: { pii_detected: bool, pii_warning: str | None }
    """
    if not text.strip():
        return {"pii_detected": False, "pii_warning": None}

    llm = _get_llm(temperature=0.1)

    system = """You are a data privacy expert. Scan documents for PII and return ONLY valid JSON."""

    user = f"""Scan this document for personally identifiable information (PII) such as:
- Aadhaar number, PAN card, SSN, passport number
- Phone numbers, email addresses
- Bank account numbers, credit card numbers
- Home addresses, date of birth

Return JSON:
{{
  "pii_detected": true or false,
  "pii_warning": "description of what was found, or null if nothing found"
}}

Document text:
{text[:6000]}"""

    try:
        response = llm.invoke([SystemMessage(content=system), HumanMessage(content=user)])
        result = json.loads(response.content)
        return {
            "pii_detected": bool(result.get("pii_detected", False)),
            "pii_warning": result.get("pii_warning") or None,
        }
    except Exception as e:
        logger.error(f"PII detection failed: {e}")
        return {"pii_detected": False, "pii_warning": None}


# ── PII Detection for images (GPT-4o vision) ───────────────────────────────────
def detect_pii_from_image(base64_image: str, mime_type: str) -> dict:
    """Use GPT-4o vision to detect PII in an image."""
    from openai import OpenAI

    client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))

    try:
        response = client.chat.completions.create(
            model=MODEL,
            response_format={"type": "json_object"},
            messages=[
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "image_url",
                            "image_url": {
                                "url": f"data:{mime_type};base64,{base64_image}"
                            },
                        },
                        {
                            "type": "text",
                            "text": (
                                "Scan this image for personally identifiable information (PII) such as: "
                                "Aadhaar, PAN, SSN, passport, phone, email, bank/card numbers, addresses. "
                                'Return ONLY JSON: {"pii_detected": true/false, "pii_warning": "description or null"}'
                            ),
                        },
                    ],
                }
            ],
            max_tokens=500,
        )
        result = json.loads(response.choices[0].message.content)
        return {
            "pii_detected": bool(result.get("pii_detected", False)),
            "pii_warning": result.get("pii_warning") or None,
        }
    except Exception as e:
        logger.error(f"Vision PII detection failed: {e}")
        return {"pii_detected": False, "pii_warning": None}


# ── Summarize + Tag ────────────────────────────────────────────────────────────
def summarize_and_tag(text: str) -> dict:
    """
    Summarize document and generate tags.
    Returns: { summary: str, tags: list[str] }
    """
    if not text.strip():
        return {"summary": "", "tags": []}

    llm = _get_llm(temperature=0.3)

    system = """You are a document intelligence system. Analyze documents and return ONLY valid JSON."""

    user = f"""Analyze this document and return JSON:
{{
  "summary": "2-3 sentence plain English summary of what this document is about",
  "tags": ["list", "of", "5", "keywords", "that describe this document"]
}}

Return ONLY valid JSON. No extra text.

Document text:
{text[:8000]}"""

    try:
        response = llm.invoke([SystemMessage(content=system), HumanMessage(content=user)])
        result = json.loads(response.content)
        return {
            "summary": result.get("summary", ""),
            "tags": result.get("tags", [])[:10],  # cap at 10
        }
    except Exception as e:
        logger.error(f"Summarization failed: {e}")
        return {"summary": "", "tags": []}


# ── Summarize + Tag for images ─────────────────────────────────────────────────
def summarize_and_tag_image(base64_image: str, mime_type: str) -> dict:
    """Use GPT-4o vision to summarize and tag an image."""
    from openai import OpenAI

    client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))

    try:
        response = client.chat.completions.create(
            model=MODEL,
            response_format={"type": "json_object"},
            messages=[
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "image_url",
                            "image_url": {
                                "url": f"data:{mime_type};base64,{base64_image}"
                            },
                        },
                        {
                            "type": "text",
                            "text": (
                                "Analyze this image and return JSON: "
                                '{"summary": "2-3 sentence description of what this image shows", '
                                '"tags": ["5", "descriptive", "keywords", "for", "thisimage"]} '
                                "Return ONLY valid JSON."
                            ),
                        },
                    ],
                }
            ],
            max_tokens=500,
        )
        result = json.loads(response.choices[0].message.content)
        return {
            "summary": result.get("summary", ""),
            "tags": result.get("tags", [])[:10],
        }
    except Exception as e:
        logger.error(f"Vision summarization failed: {e}")
        return {"summary": "", "tags": []}


# ── RAG Query ──────────────────────────────────────────────────────────────────
def answer_rag_query(question: str, context_blocks: list[str]) -> dict:
    """
    Answer a natural language question about the user's files.
    Returns: { answer: str, files_referenced: list[str], confidence: str }
    """
    llm = _get_llm(temperature=0.5)

    system = """You are an intelligent file assistant for DecentraBox, a decentralized file storage system.
You have access to a user's files and their complete blockchain access history.
The blockchain history is tamper-proof and permanent.
Answer the user's question based on the files and history provided.
Be specific — mention filenames, wallet addresses, and dates when relevant.
If you detect suspicious patterns (like a file being accessed many times in a short period), point it out.
Return ONLY valid JSON in this format:
{
  "answer": "your full answer here",
  "files_referenced": ["filename1.pdf", "filename2.docx"],
  "confidence": "high" or "medium" or "low"
}"""

    combined_context = "\n\n---\n\n".join(context_blocks)

    user = f"""Question: {question}

My files and their history:
{combined_context}"""

    try:
        response = llm.invoke([SystemMessage(content=system), HumanMessage(content=user)])
        result = json.loads(response.content)
        files_referenced = result.get("files_referenced", [])
        confidence = result.get("confidence", "medium").lower()
        if confidence not in {"high", "medium", "low"}:
            confidence = "medium"
        return {
            "answer": result.get("answer", ""),
            "files_referenced": files_referenced,
            "confidence": confidence,
        }
    except Exception as e:
        logger.error(f"RAG query failed: {e}")
        return {
            "answer": "I was unable to process your query at this time. Please try again.",
            "files_referenced": [],
            "confidence": "low",
        }


# ── Chain Analysis ─────────────────────────────────────────────────────────────
def analyze_blockchain_events(filename: str, events_text: str) -> dict:
    """
    Analyze blockchain event log and return security insights.
    Returns: { summary, risk_level, anomalies, insights, recommendation }
    """
    llm = _get_llm(temperature=0.2)

    system = """You are a blockchain security analyst for a decentralized file storage system.
Analyze tamper-proof event logs and return ONLY valid JSON."""

    user = f"""Analyze this tamper-proof event log for file '{filename}' and return JSON:
{{
  "summary": "plain English summary of the file history",
  "risk_level": "low" or "medium" or "high",
  "anomalies": [
    "list of suspicious patterns found, empty list if none"
  ],
  "insights": [
    "2-3 interesting observations about the file usage"
  ],
  "recommendation": "what should the owner do? null if no action needed"
}}

Look for these anomalies:
- Same wallet accessing file many times quickly (possible scraping or automated access)
- Access happening at unusual hours (before 6 AM or after 11 PM)
- Unusual number of unique wallets accessing
- Access from wallets that were never granted access

Event log:
{events_text}

Return ONLY valid JSON. No extra text."""

    try:
        response = llm.invoke([SystemMessage(content=system), HumanMessage(content=user)])
        result = json.loads(response.content)
        return {
            "summary": result.get("summary", ""),
            "risk_level": result.get("risk_level", "low"),
            "anomalies": result.get("anomalies", []),
            "insights": result.get("insights", []),
            "recommendation": result.get("recommendation") or None,
        }
    except Exception as e:
        logger.error(f"Chain analysis failed: {e}")
        return {
            "summary": "Unable to analyze blockchain history at this time.",
            "risk_level": "low",
            "anomalies": [],
            "insights": [],
            "recommendation": None,
        }
    

def should_fetch_full_content(question: str) -> bool:
    """
    Ask GPT whether this question requires full document content
    or just summary-level information.
    """
    from openai import OpenAI
    import os

    client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))

    prompt = f"""
    You are a system deciding how to answer a question.

    If the question requires detailed explanation, concepts, or content from a document,
    return YES.

    If the question can be answered using just summary or metadata,
    return NO.

    Question: {question}

    Answer ONLY YES or NO.
    """

    try:
        response = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[{"role": "user", "content": prompt}],
            temperature=0
        )
        answer = response.choices[0].message.content.strip().lower()
        return "yes" in answer
    except Exception as e:
        logger.warning(f"should_fetch_full_content failed, defaulting to False: {e}")
        return False