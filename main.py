"""
main.py — DecentraBox AI Service Entry Point

FastAPI service that powers the AI features of DecentraBox.
Called by Spring Boot over HTTP.

Endpoints:
  POST /analyze       → analyze a file after upload
  POST /rag/query     → answer questions about user's files
  POST /chain/analyze → analyze blockchain event history

Run with:
  uvicorn main:app --host 0.0.0.0 --port 8000 --reload
"""

import os
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from dotenv import load_dotenv

# Load .env first so OPENAI_API_KEY is available
load_dotenv()

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger(__name__)

# Import routers
from routes.analyze import router as analyze_router
from routes.rag import router as rag_router
from routes.chain import router as chain_router


@asynccontextmanager
async def lifespan(app: FastAPI):

    #demo changes
    """Startup / shutdown lifecycle."""
    # Validate that API key is set
    if not os.getenv("OPENAI_API_KEY"):
        logger.error("OPENAI_API_KEY is not set! Add it to your .env file.")
    else:
        logger.info(" OPENAI_API_KEY loaded successfully")

    logger.info("DecentraBox AI Service starting on port 8000")
    logger.info("   POST /analyze       → file analysis")
    logger.info("   POST /rag/query     → natural language Q&A")
    logger.info("   POST /chain/analyze → blockchain history analysis")

    yield  # App is running

    logger.info(" DecentraBox AI Service shutting down")


# ── App initialization ────────────────────────────────────────────────────────
app = FastAPI(
    title="DecentraBox AI Service",
    description="AI-powered file intelligence for decentralized storage",
    version="1.0.0",
    lifespan=lifespan,
)

# ── CORS — allow Spring Boot on localhost to call us ──────────────────────────
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Tighten in production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── Register routes ───────────────────────────────────────────────────────────
app.include_router(analyze_router)
app.include_router(rag_router)
app.include_router(chain_router)


# ── Health check ──────────────────────────────────────────────────────────────
@app.get("/health")
async def health():
    """Quick health check for Spring Boot or ops team."""
    return {
        "status": "ok",
        "service": "DecentraBox AI",
        "version": "1.0.0",
        "openai_key_set": bool(os.getenv("OPENAI_API_KEY")),
    }


@app.get("/")
async def root():
    return {
        "message": "DecentraBox AI Service is running",
        "docs": "/docs",
        "endpoints": ["/analyze", "/rag/query", "/chain/analyze", "/health"],
    }