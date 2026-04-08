"""
embeddings.py — In-memory vector search for RAG.

Generates embeddings for file summaries + tags using LangChain + OpenAI embeddings.
Uses cosine similarity to find the most relevant files for a query.
Falls back to returning all files if embeddings fail.
"""

import os
import logging
import numpy as np
from typing import Optional

logger = logging.getLogger(__name__)

# Lazy-loaded embeddings model
_embeddings_model = None


def _get_embeddings_model():
    """Lazy-load LangChain OpenAI embeddings."""
    global _embeddings_model
    if _embeddings_model is None:
        from langchain_openai import OpenAIEmbeddings
        _embeddings_model = OpenAIEmbeddings(
            model="text-embedding-3-small",
            openai_api_key=os.getenv("OPENAI_API_KEY"),
        )
    return _embeddings_model


def _cosine_similarity(vec_a: list[float], vec_b: list[float]) -> float:
    """Compute cosine similarity between two vectors."""
    a = np.array(vec_a)
    b = np.array(vec_b)
    norm_a = np.linalg.norm(a)
    norm_b = np.linalg.norm(b)
    if norm_a == 0 or norm_b == 0:
        return 0.0
    return float(np.dot(a, b) / (norm_a * norm_b))


def build_file_text(file: dict) -> str:
    """Build a searchable text representation of a file for embedding."""
    parts = []

    filename = file.get("filename", "")
    if filename:
        parts.append(f"File: {filename}")

    summary = file.get("summary", "")
    if summary:
        parts.append(f"Summary: {summary}")

    tags = file.get("tags", [])
    if tags:
        parts.append(f"Tags: {', '.join(tags)}")

    return " ".join(parts)


def find_relevant_files(question: str, files: list[dict], top_k: int = 5) -> list[dict]:
    """
    Given a question and list of file dicts, return the top_k most relevant files
    using semantic similarity on summary + tags.

    Falls back to returning all files if embedding fails.
    """
    if not files:
        return []

    # If very few files, skip embedding overhead
    if len(files) <= top_k:
        return files

    try:
        model = _get_embeddings_model()

        # Build text for each file
        file_texts = [build_file_text(f) for f in files]

        # Embed question + all files in one batch
        all_texts = [question] + file_texts
        all_embeddings = model.embed_documents(all_texts)

        question_embedding = all_embeddings[0]
        file_embeddings = all_embeddings[1:]

        # Score each file
        scores = [
            _cosine_similarity(question_embedding, file_emb)
            for file_emb in file_embeddings
        ]

        # Sort by score descending, take top_k
        ranked = sorted(zip(scores, files), key=lambda x: x[0], reverse=True)
        top_files = [f for _, f in ranked[:top_k]]

        logger.info(f"Embedding search: top scores = {[round(s, 3) for s, _ in ranked[:top_k]]}")
        return top_files

    except Exception as e:
        logger.warning(f"Embedding search failed, returning all files: {e}")
        return files