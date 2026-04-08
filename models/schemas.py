from pydantic import BaseModel
from typing import List, Optional


class AnalyzeRequest(BaseModel):
    cid: str
    filename: str
    mimeType: str
    signedUrl: str


class AnalyzeResponse(BaseModel):
    summary: str
    tags: List[str]
    pii_detected: bool
    pii_warning: Optional[str] = None


class BlockchainEvent(BaseModel):
    action: str
    actor: str
    timestamp: str


class FileContext(BaseModel):
    cid: str
    filename: str
    summary: Optional[str] = None
    tags: Optional[List[str]] = None
    signedUrl: str
    blockchainEvents: List[BlockchainEvent] = []


class RagRequest(BaseModel):
    question: str
    userId: str
    files: List[FileContext]


class RagResponse(BaseModel):
    answer: str
    files_referenced: List[str]
    confidence: Optional[str] = "high"


class ChainAnalyzeRequest(BaseModel):
    cid: str
    filename: str
    events: List[BlockchainEvent]


class ChainAnalyzeResponse(BaseModel):
    summary: str
    risk_level: str
    anomalies: List[str]
    insights: List[str]
    recommendation: Optional[str] = None