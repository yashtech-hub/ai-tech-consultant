# Knowledge Brain API Contract (Task 1 -> Tasks 2 & 3)

Base URL: `http://127.0.0.1:8001` (configurable via `KB_API_URL`)  
Auth Header (for mutating/admin routes and optional for `/query`): `X-API-Key: <KB_API_KEY>` (when `KB_API_KEY` is configured)

Tasks 2 (Inbox Agent, TypeScript) and 3 (Meeting to Scope, Python) **must** communicate with Task 1 exclusively through these HTTP endpoints.

---

## 1. `GET /health`
Returns service readiness, active document/chunk counts, and LLM mode.

**Response `200 OK`**
```json
{
  "status": "ok",
  "service": "knowledge-brain",
  "llm_provider": "anthropic|mock",
  "active_articles": 18,
  "active_chunks": 64,
  "open_escalations": 1,
  "last_sync_at": "2026-12-13T07:00:00Z"
}
```

---

## 2. `POST /query`
Retrieves relevant article chunks + screenshot descriptions and generates a grounded answer with citations.

**Request**
```json
{
  "question": "How do I upload a website logo in Brilliant Directories?",
  "context": "Customer email asking where logo settings live in admin.",
  "top_k": 5,
  "model": "claude-haiku-4-5-20251001",
  "create_escalation_on_missing": false,
  "caller": "inbox-agent",
  "request_id": "req-12345"
}
```

**Response `200 OK`**
```json
{
  "request_id": "req-12345",
  "answer": "Go to Settings -> Design Settings -> General tab -> Website Logo...",
  "status": "answered",
  "sources": [
    {
      "article_id": "bd-design-logo",
      "title": "How to Upload Your Website Logo",
      "url": "https://support.brilliantdirectories.com/support/solutions/articles/12000001001",
      "heading": "Uploading the Main Logo",
      "relevance": 0.91,
      "snippet": "Navigate to Settings > Design Settings...",
      "images": [
        {
          "image_id": "img-logo-1",
          "url": "https://support.brilliantdirectories.com/images/design-logo-settings.png",
          "description": "Design Settings screen showing General tab and Website Logo upload button."
        }
      ]
    }
  ],
  "confidence": 0.86,
  "needs_human": false,
  "escalation_id": null,
  "model_used": "claude-haiku-4-5-20251001",
  "latency_ms": 142,
  "cost_usd": 0.00042
}
```

**Statuses**
- `answered`: Grounded in retrieved chunks/images.
- `insufficient_evidence`: Retrieved evidence does not confirm an answer; `needs_human` is `true`.
- `escalated`: Insufficient evidence and an escalation task was created (`escalation_id` populated).

**Error Codes**
- `400 Bad Request`: Empty or invalid input.
- `401 Unauthorized`: Invalid `X-API-Key` when auth is enforced.
- `503 Service Unavailable`: Upstream LLM failed after retries.

---

## 3. `POST /ingestion/run`
Triggers a crawl/sync job (live sitemap or fixture mode).

**Request**
```json
{
  "mode": "incremental",
  "source": "fixtures|sitemap",
  "max_pages": 25,
  "chunk_strategy": "heading_aware"
}
```

**Response `202 Accepted` / `200 OK`**
```json
{
  "job_id": "job-20261213-001",
  "status": "completed",
  "added": 18,
  "updated": 0,
  "removed": 0,
  "unchanged": 0,
  "failed": 0
}
```

---

## 4. `GET /ingestion/status`
Inspects latest job, manifest counts, and per-page checkpoint summary.

---

## 5. `POST /ingestion/rollback`
Restores active chunks/articles to a previous snapshot version if an ingestion run corrupted content.

---

## 6. `POST /escalations` & `GET /escalations`
Creates or lists human expert tasks for unanswered questions.

**Request (`POST /escalations`)**
```json
{
  "question": "Can Brilliant Directories sync real-time inventory via GraphQL?",
  "reason": "insufficient_evidence",
  "caller": "scope-agent",
  "retrieved_context": "..."
}
```

---

## 7. `POST /escalations/{id}/resolve`
Records an approved expert answer into a versioned knowledge record (`kb_overrides`) so future `/query` calls can retrieve it.

**Request**
```json
{
  "answer": "No native GraphQL inventory sync exists; use the REST API v2 webhooks or custom middleware.",
  "supporting_url": "https://support.brilliantdirectories.com/support/solutions/articles/12000099999",
  "approved_by": "senior-engineer",
  "scope_note": "Applies to BD Enterprise REST API v2",
  "expires_in_days": 90
}
```
