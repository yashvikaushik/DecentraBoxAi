"""
test_endpoints.py — Manual test script for DecentraBox AI Service

Run AFTER starting the server:
  uvicorn main:app --reload

Then run:
  python test_endpoints.py
"""

import json
import requests

BASE_URL = "http://localhost:8000"


def print_section(title: str):
    print(f"\n{'='*60}")
    print(f"  {title}")
    print('='*60)


def print_result(response):
    try:
        data = response.json()
        print(json.dumps(data, indent=2))
    except Exception:
        print(response.text)


# ── Health Check ──────────────────────────────────────────────────────────────
print_section("1. Health Check — GET /health")
r = requests.get(f"{BASE_URL}/health")
print(f"Status: {r.status_code}")
print_result(r)


# ── Test /analyze ─────────────────────────────────────────────────────────────
print_section("2. File Analysis — POST /analyze")
analyze_payload = {
    "cid": "bafybeitest123",
    "filename": "sample_contract.pdf",
    "mimeType": "application/pdf",
    # Using a public PDF for testing — replace with a real Pinata URL
    "signedUrl": "https://www.w3.org/WAI/WCAG21/Techniques/pdf/PDF1.pdf"
}
r = requests.post(f"{BASE_URL}/analyze", json=analyze_payload, timeout=30)
print(f"Status: {r.status_code}")
print_result(r)


# ── Test /rag/query ───────────────────────────────────────────────────────────
print_section("3. RAG Query — POST /rag/query")
rag_payload = {
    "question": "Which of my files have been accessed by external wallets?",
    "userId": "user-test-001",
    "files": [
        {
            "cid": "bafybei123",
            "filename": "employment_contract.pdf",
            "summary": "An employment agreement between John Doe and Acme Corp, covering salary, benefits, and termination clauses.",
            "tags": ["contract", "employment", "legal", "salary"],
            "signedUrl": "https://example.com/file1.pdf",
            "blockchainEvents": [
                {
                    "action": "UPLOADED",
                    "actor": "0xABC123DEF456",
                    "timestamp": "2025-03-01T14:34:00"
                },
                {
                    "action": "ACCESS_GRANTED",
                    "actor": "0xABC123DEF456",
                    "timestamp": "2025-03-04T09:00:00"
                },
                {
                    "action": "ACCESSED",
                    "actor": "0xDEF456GHI789",
                    "timestamp": "2025-03-05T10:12:00"
                }
            ]
        },
        {
            "cid": "bafybei456",
            "filename": "invoice_march.pdf",
            "summary": "Invoice #1042 for consulting services rendered in March 2025, total amount $4,500.",
            "tags": ["invoice", "payment", "consulting", "finance"],
            "signedUrl": "https://example.com/file2.pdf",
            "blockchainEvents": [
                {
                    "action": "UPLOADED",
                    "actor": "0xABC123DEF456",
                    "timestamp": "2025-03-10T11:00:00"
                }
            ]
        }
    ]
}
r = requests.post(f"{BASE_URL}/rag/query", json=rag_payload, timeout=30)
print(f"Status: {r.status_code}")
print_result(r)


# ── Test /chain/analyze ───────────────────────────────────────────────────────
print_section("4. Chain Analysis — POST /chain/analyze")
chain_payload = {
    "cid": "bafybei123",
    "filename": "contract.pdf",
    "events": [
        {
            "action": "UPLOADED",
            "actor": "0xABC123DEF456",
            "timestamp": "2025-03-01T14:34:00"
        },
        {
            "action": "ACCESS_GRANTED",
            "actor": "0xABC123DEF456",
            "timestamp": "2025-03-04T09:00:00"
        },
        {
            "action": "ACCESSED",
            "actor": "0xDEF456GHI789",
            "timestamp": "2025-03-05T10:12:00"
        },
        {
            "action": "ACCESSED",
            "actor": "0xDEF456GHI789",
            "timestamp": "2025-03-05T10:14:00"
        },
        {
            "action": "ACCESSED",
            "actor": "0xDEF456GHI789",
            "timestamp": "2025-03-05T10:15:00"
        }
    ]
}
r = requests.post(f"{BASE_URL}/chain/analyze", json=chain_payload, timeout=30)
print(f"Status: {r.status_code}")
print_result(r)

print("\n✅ All tests done!")