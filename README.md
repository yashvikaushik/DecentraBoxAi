# DecentraBox AI Service — API Reference

A FastAPI microservice that powers the AI features of DecentraBox. Called internally by the Spring Boot backend — never directly by the frontend.

**Base URL:** `http://localhost:8000`  
**Interactive docs:** `http://localhost:8000/docs`  
**Health check:** `http://localhost:8000/health`

---

## How it fits into the system

```
Frontend
   ↓
Spring Boot Backend  ←→  Smart Contract (blockchain)
   ↓                          ↑
AI Service (this)         event history, access control
   ↓
OpenAI GPT-4o
```

Spring Boot calls this service in two situations:
- **After every file upload** → calls `/analyze` to generate summary, tags, and PII detection
- **When user queries their files or views blockchain history** → calls `/rag/query` or `/chain/analyze`

All blockchain event data (who uploaded, who accessed, who was granted access) comes from the smart contract and is passed into this service by Spring Boot. This service does not talk to the blockchain directly.

---

## Endpoints

### `GET /health`

Quick liveness check. Spring Boot or your ops team can ping this to confirm the service is up and the OpenAI key is loaded.

**Response**
```json
{
  "status": "ok",
  "service": "DecentraBox AI",
  "version": "1.0.0",
  "openai_key_set": true
}
```

If `openai_key_set` is `false`, all AI endpoints will fail. Check your `.env` file.

---

### `POST /analyze`

**Called by:** Spring Boot, asynchronously after every file upload to IPFS.

**What it does:**
1. Downloads the file from the Pinata signed URL
2. Extracts text (PDF, DOCX, TXT, CSV) or encodes image as base64
3. Sends to GPT-4o to detect PII
4. Sends to GPT-4o to generate a summary and tags
5. Returns everything to Spring Boot, which stores it in the database

**Request**
```json
{
  "cid": "QmXoypizjW3WknFiJnKLwHCnL72vedxjQkDDP1mXWo6uco",
  "filename": "contract.pdf",
  "mimeType": "application/pdf",
  "signedUrl": "https://your-pinata-gateway.com/ipfs/Qm..."
}
```

| Field | Type | Description |
|---|---|---|
| `cid` | string | IPFS content identifier — unique hash of the file |
| `filename` | string | Original filename including extension |
| `mimeType` | string | MIME type of the file (`application/pdf`, `image/png`, etc.) |
| `signedUrl` | string | Pinata signed URL — the service downloads the file from here |

**Response**
```json
{
  "summary": "A legal services agreement between Acme Corp and Dev Studio covering software development for Q1 2025. Includes payment terms of $4500/month and a 30-day termination clause.",
  "tags": ["contract", "legal", "software", "payment", "2025"],
  "pii_detected": true,
  "pii_warning": "Document contains personal email addresses and phone numbers."
}
```

| Field | Type | Description |
|---|---|---|
| `summary` | string | 2-3 sentence plain English summary of the file |
| `tags` | string[] | Up to 10 keywords describing the file |
| `pii_detected` | boolean | Whether personally identifiable information was found |
| `pii_warning` | string \| null | Description of what PII was found, or null if none |

**Important notes:**
- The `signedUrl` must be a real, valid Pinata URL — this endpoint actually downloads the file
- If anything fails (download error, extraction error, AI error), the endpoint returns an empty safe response — it never crashes
- File size is capped at **50 MB** — larger files will be rejected
- Text is truncated before sending to GPT: 6000 chars for PII scan, 8000 chars for summarization
- Images are handled via GPT-4o vision (base64 encoded)

**Supported file types:**

| MIME type | Handling |
|---|---|
| `application/pdf` | Text extracted via pdfplumber |
| `application/vnd.openxmlformats-officedocument.wordprocessingml.document` | Text extracted via python-docx |
| `application/msword` | Text extracted via python-docx |
| `text/plain`, `text/csv`, `text/markdown` | Decoded as UTF-8 |
| `image/jpeg`, `image/png`, etc. | Sent to GPT-4o vision as base64 |
| anything else | Returns empty response, logs a warning |

---

### `POST /rag/query`

**Called by:** Spring Boot when a user asks a natural language question about their files.

**What it does:**
1. Takes the user's question and all their files (with metadata and blockchain history)
2. Uses OpenAI embeddings to find the most semantically relevant files
3. Decides if the question needs full file content or just metadata
4. Fetches full file content from IPFS if needed
5. Builds a rich context block per file (summary + tags + blockchain history + optional full text)
6. Sends everything to GPT-4o and returns a structured answer

**Request**
```json
{
  "question": "Have any of my files been accessed suspiciously?",
  "userId": "user-123",
  "files": [
    {
      "cid": "QmXoypizjW3WknFiJnKLwHCnL72vedxjQkDDP1mXWo6uco",
      "filename": "contract.pdf",
      "summary": "A legal services agreement between Acme Corp and Dev Studio.",
      "tags": ["contract", "legal", "software", "payment"],
      "signedUrl": "https://your-pinata-gateway.com/ipfs/Qm...",
      "blockchainEvents": [
        {
          "action": "UPLOADED",
          "actor": "0xA1B2C3D4E5F6a1b2c3d4e5f6a1b2c3d4e5f6a1b2",
          "timestamp": "2025-03-01T14:34:00"
        },
        {
          "action": "ACCESS_GRANTED",
          "actor": "0xA1B2C3D4E5F6a1b2c3d4e5f6a1b2c3d4e5f6a1b2",
          "timestamp": "2025-03-04T09:00:00"
        },
        {
          "action": "ACCESSED",
          "actor": "0xDEADBEEFdeadbeefDEADBEEFdeadbeefDEADBEEF",
          "timestamp": "2025-03-05T10:12:00"
        }
      ]
    }
  ]
}
```

| Field | Type | Description |
|---|---|---|
| `question` | string | The user's natural language question |
| `userId` | string | User identifier (used for logging) |
| `files` | FileContext[] | All files belonging to this user |

**FileContext object:**

| Field | Type | Description |
|---|---|---|
| `cid` | string | IPFS content identifier |
| `filename` | string | Original filename |
| `summary` | string \| null | AI-generated summary from `/analyze` stored in DB |
| `tags` | string[] \| null | AI-generated tags from `/analyze` stored in DB |
| `signedUrl` | string | Pinata signed URL (used only if full content fetch is needed) |
| `blockchainEvents` | BlockchainEvent[] | Tamper-proof event log from the smart contract |

**BlockchainEvent object:**

| Field | Type | Description |
|---|---|---|
| `action` | string | `UPLOADED`, `ACCESS_GRANTED`, `ACCESS_REVOKED`, `ACCESSED`, `DELETED` |
| `actor` | string | Wallet address of the person who performed the action |
| `timestamp` | string | ISO 8601 timestamp (e.g. `2025-03-01T14:34:00`) |

**Response**
```json
{
  "answer": "Yes — contract.pdf was accessed by wallet 0xDEAD...BEEF 4 times within a 2-hour window on March 5, which is unusual. You may want to revoke their access.",
  "files_referenced": ["contract.pdf"],
  "confidence": "high"
}
```

| Field | Type | Description |
|---|---|---|
| `answer` | string | GPT-4o's answer to the user's question |
| `files_referenced` | string[] | Filenames the answer is based on |
| `confidence` | string | `high`, `medium`, or `low` |

**Important notes:**
- `summary` and `tags` in the request come from your database — they were stored there after `/analyze` ran on upload
- `blockchainEvents` come from calling `getFileHistory(CID)` on the smart contract — Spring Boot fetches this and passes it here
- The service uses cosine similarity on file summaries and tags to pick the top 5 most relevant files before sending to GPT
- Whether to fetch full file content is decided by a GPT-4o-mini call that checks if the question needs it (e.g. "what does this file say about payments" → yes; "who accessed my files" → no)

**Example questions to test:**
- `"Which files contain payment terms?"` → triggers full content fetch
- `"Have any files been accessed by someone else?"` → uses blockchain history only
- `"Which files have sensitive information?"` → uses PII tags from metadata
- `"What happened to my files last week?"` → uses blockchain history only

---

### `POST /chain/analyze`

**Called by:** Spring Boot when a user views the blockchain history of a file.

**What it does:**
1. Takes the raw blockchain event log for a file
2. Formats it into human-readable text
3. Sends to GPT-4o for security analysis
4. Returns risk level, detected anomalies, insights, and a recommendation

**Request**
```json
{
  "cid": "QmXoypizjW3WknFiJnKLwHCnL72vedxjQkDDP1mXWo6uco",
  "filename": "contract.pdf",
  "events": [
    {
      "action": "UPLOADED",
      "actor": "0xA1B2C3D4E5F6a1b2c3d4e5f6a1b2c3d4e5f6a1b2",
      "timestamp": "2025-03-01T14:34:00"
    },
    {
      "action": "ACCESS_GRANTED",
      "actor": "0xA1B2C3D4E5F6a1b2c3d4e5f6a1b2c3d4e5f6a1b2",
      "timestamp": "2025-03-04T09:00:00"
    },
    {
      "action": "ACCESSED",
      "actor": "0xDEADBEEFdeadbeefDEADBEEFdeadbeefDEADBEEF",
      "timestamp": "2025-03-05T10:12:00"
    },
    {
      "action": "ACCESSED",
      "actor": "0xDEADBEEFdeadbeefDEADBEEFdeadbeefDEADBEEF",
      "timestamp": "2025-03-05T10:18:00"
    },
    {
      "action": "ACCESSED",
      "actor": "0xDEADBEEFdeadbeefDEADBEEFdeadbeefDEADBEEF",
      "timestamp": "2025-03-05T10:25:00"
    }
  ]
}
```

| Field | Type | Description |
|---|---|---|
| `cid` | string | IPFS content identifier |
| `filename` | string | Original filename |
| `events` | BlockchainEvent[] | Full event log from `getFileHistory(CID)` on the smart contract |

**Response**
```json
{
  "summary": "The file was uploaded by the owner on March 1 and access was granted to one wallet on March 4. That wallet then accessed the file 3 times within 13 minutes on March 5.",
  "risk_level": "high",
  "anomalies": [
    "Wallet 0xDEAD...BEEF accessed the file 3 times within 13 minutes — possible automated scraping."
  ],
  "insights": [
    "All accesses came from a single wallet that was explicitly granted access.",
    "The rapid repeated access pattern is unusual for normal human file viewing.",
    "No access revocation has occurred despite the suspicious pattern."
  ],
  "recommendation": "Consider revoking access for wallet 0xDEAD...BEEF and reviewing whether this access was authorized."
}
```

| Field | Type | Description |
|---|---|---|
| `summary` | string | Plain English summary of the file's complete history |
| `risk_level` | string | `low`, `medium`, or `high` |
| `anomalies` | string[] | List of suspicious patterns detected. Empty array if none. |
| `insights` | string[] | 2-3 observations about file usage patterns |
| `recommendation` | string \| null | Suggested action for the owner, or null if no action needed |

**What GPT looks for:**
- Same wallet accessing many times in a short window (possible scraping)
- Access at unusual hours (before 6 AM or after 11 PM)
- Unusually high number of unique wallets
- Access from wallets that were never granted access

**Important notes:**
- Events come from `getFileHistory(CID)` on the smart contract — Spring Boot fetches and passes them here
- Timestamps should be ISO 8601 format. Unix epoch integers (e.g. `1741824000`) are also handled and converted automatically
- If `events` is an empty array, the endpoint returns a low-risk response immediately without calling GPT

---

## Data flow summary

```
UPLOAD FLOW
───────────
User uploads file
    → Spring Boot validates + uploads to IPFS → gets CID
    → Spring Boot calls contract.registerFile(CID, 0xUSER)
    → Spring Boot saves to DB
    → Spring Boot calls POST /analyze (async)
        → AI downloads file, extracts text, detects PII, generates summary+tags
        → Spring Boot stores summary, tags, pii_detected in DB

VIEW FILE FLOW
──────────────
User views file
    → Spring Boot calls contract.canAccess(CID, wallet) → true/false
    → Spring Boot generates Pinata signed URL
    → Spring Boot calls contract.recordAccess(CID, wallet) async
    → Signed URL returned to frontend

RAG QUERY FLOW
──────────────
User asks "which files have payment terms?"
    → Spring Boot loads all user files from DB (with summary, tags)
    → Spring Boot calls contract.getFileHistory(CID) for each file → blockchain events
    → Spring Boot calls POST /rag/query with files + events
        → AI ranks files by relevance, fetches content if needed, answers question
        → Answer + referenced filenames returned to Spring Boot → frontend

CHAIN ANALYSIS FLOW
────────────────────
User views blockchain history of a file
    → Spring Boot calls contract.getFileHistory(CID) → raw events
    → Spring Boot calls POST /chain/analyze with events
        → AI formats events, detects anomalies, returns risk assessment
        → Risk level + insights returned to Spring Boot → frontend
```

---

## Running locally

```bash
# Install dependencies
pip install -r requirements.txt

# Create .env file
echo "OPENAI_API_KEY=sk-..." > .env

# Start the service
uvicorn main:app --host 0.0.0.0 --port 8000 --reload
```

Open `http://localhost:8000/docs` for the interactive Swagger UI where you can test all endpoints.

---

## Environment variables

| Variable | Required | Description |
|---|---|---|
| `OPENAI_API_KEY` | Yes | OpenAI API key — used for all GPT-4o calls and embeddings |

---

## Models used

| Model | Used for |
|---|---|
| `gpt-4o` | PII detection, summarization, RAG answers, chain analysis, vision (images) |
| `gpt-4o-mini` | Deciding whether a RAG question needs full file content |
| `text-embedding-3-small` | Semantic similarity search to find relevant files |
