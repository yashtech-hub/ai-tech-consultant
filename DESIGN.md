# System Design — AI Tech Consultant

## 1. The Business Problem
Software agencies and SaaS service teams face a 10x price compression: work that previously sold for $2,000 now sells near $200. Writing code is no longer the main bottleneck; the expensive, slow work is everything surrounding delivery:
1. **Product Knowledge Lookup**: Staff repeatedly search hundreds of evolving help-center articles and UI screenshots to confirm settings, limitations, and refund rules.
2. **Customer Inbox Triage & Replies**: Staff read emails, look up facts, write replies in the company voice, and avoid unauthorized refund or pricing promises.
3. **Meeting-to-Scope Conversion**: Vague client requests (*"make search better"*) take days to turn into requirements, feasibility checks, hour estimates, and proposals—and follow-up meetings silently cause scope creep.

To scale 10x without multiplying headcount, a business needs **one shared source of product truth** consumed by two specialized workflows—not three disconnected chatbots.

---

## 2. Architecture Overview

```mermaid
flowchart LR
    S["Public Help Center Sitemap<br/>(support.brilliantdirectories.com)"] --> C["Task 1: Polite Resumable Crawler<br/>+ Vision Image Analyzer"]
    C --> DB1[("SQLite + FTS5 + Vector Chunks<br/>+ Manifest + Escalations")]
    DB1 --> API1["Task 1 REST API (:8001)<br/>/query, /escalations, /ingestion"]

    API1 -->|"HTTP POST /query (typed TS client)"| T2["Task 2: Inbox Agent (:8002)<br/>TypeScript · Node 25"]
    T2 --> DB2[("Inbox SQLite<br/>55 Emails, Drafts, Feedback,<br/>20-Streak Autonomy & Prompt Versions")]

    API1 -->|"HTTP POST /query (Feasibility Agent)"| T3["Task 3: Meeting to Scope (:8003)<br/>Python 5-Agent Pipeline"]
    T3 --> DB3[("Scope SQLite<br/>Transcripts, Baselines,<br/>Scope Diffs & Human Approvals")]

    P["Unified Portal (:8000)"] --> API1
    P --> T2
    P --> T3
```

### Why Task 1 Is a Shared HTTP Service
Tasks 2 and 3 **never** import Task 1's retrieval or chunking code. Calling `POST /query` over HTTP guarantees:
- **Single source of updates**: When a daily sitemap sync updates an article or a human resolves an escalation, both the Inbox Agent and Feasibility Agent inherit the fix immediately.
- **Language independence**: Task 2 runs in strict TypeScript (`node:http` + `node:sqlite`), while Tasks 1 and 3 run in async Python (`Starlette` + `Pydantic`).
- **Clear failure boundary**: If Task 1 goes down, Task 2 explicitly displays `"Knowledge service unavailable"` and requires human review rather than guessing product steps.

---

## 3. Features Chosen and Why

### Task 1 — Knowledge Brain (`task1-knowledge-brain/`)
- **Polite Resumable Crawler (`ingestion/crawler.py`)**: Uses `asyncio.Semaphore` concurrency limits, configurable delay (`0.6s`), exponential backoff on `429`/`5xx`, and SQLite checkpointing (`crawl_manifest`). Permanent `4xx` errors do not retry forever.
- **Snapshot Rollback (`db.create_snapshot`)**: Every ingestion job captures a snapshot first so corrupted crawls can be rolled back in one call (`POST /ingestion/rollback`).
- **Multimodal Screenshot Indexing (`multimodal/vision.py`)**: Extracts `<img>` tags with surrounding heading/paragraph context and sends them to Claude Vision (with fixture fallback offline). Unclear screenshots record an explicit `uncertainty_note` instead of guessing UI labels.
- **Hybrid + Rerank Retrieval (`retrieval/store.py`)**: Combines 256-dim normalized n-gram/token cosine similarity with SQLite FTS5 BM25 via Reciprocal Rank Fusion, then reranks by non-boilerplate term coverage.
- **Human Escalations (`app/escalations.py`)**: Low-evidence queries return `insufficient_evidence` (`needs_human=true`). Expert answers become versioned, expiring `kb_overrides` records searchable on the next query.

### Task 2 — Inbox Agent (`task2-inbox-agent/`)
- **Strict TypeScript + Runtime Schema Validation (`src/types.ts`)**: Enforces typed contracts end-to-end and rejects malformed LLM payloads.
- **55-Email Balanced Dataset (`data/customer_emails.json`)**: Covers 7 categories (`how_to`, `troubleshooting`, `project_request`, `refund_cancellation`, `complaint`, `quote_request`, `follow_up`), split into `dev` and held-out `test` sets.
- **20-Consecutive-Approval Gate (`src/feedback/autonomy.ts`)**: Normalizes and diffs `generated_draft` vs `final_sent_reply`. Clicking "Approve" after editing still counts as an edit and resets the streak to `0`.
- **Hard Safety Locks (`SAFETY_LOCKED_CATEGORIES`)**: `refund_cancellation`, `complaint`, `quote_request`, and `project_request`—plus any prompt-injection or legal/security flag—are permanently blocked from autonomous sending even if a streak reaches 20.
- **Idempotency & PII Redaction**: `sent_idempotency` prevents duplicate sends on retries; audit logs redact emails and card-like numbers.

### Task 3 — Meeting to Scope (`task3-meeting-to-scope/`)
- **5 Single-Job Agents (`agents/`)**:
  1. `TranscriptAnalystAgent`: Splits long transcripts into overlapping line chunks, keeping `[HH:MM:SS] Speaker` citations verbatim.
  2. `FeasibilityAgent`: Queries Task 1 API to classify each requirement as `existing_configuration`, `existing_with_limitation`, `custom_development`, or `needs_clarification`.
  3. `ScopeAgent`: Separates deliverables, testable acceptance criteria, exclusions, and open questions.
  4. `EstimationAgent`: Outputs Low / Likely / High hour breakdowns per engineering phase, scaled by feasibility risk.
  5. `ProposalAgent`: Produces a client-ready proposal with configurable hourly rate, currency, and tax.
- **Approved-Baseline Scope Diff (`scope_diff/comparator.py`)**: Compares Meeting C strictly against the **approved** Meeting A baseline (never an unapproved draft), detecting `added`, `modified`, `removed`, and `potentially_out_of_scope` items.
- **Hard Approval Gate (`409 Conflict`)**: Unapproved proposals cannot be marked sent via `/send`.

---

## 4. Features Deliberately Dropped (and Why)
1. **Live SMTP / Gmail OAuth Integration**: Dropped in favor of SQLite-backed inbox persistence + idempotency keys, saving ~1.5 days of OAuth setup while keeping the review/autonomy pipeline fully testable.
2. **External Managed Vector DB (Pinecone / Qdrant / pgvector)**: Dropped for local SQLite + FTS5 + JSON embeddings so the entire stack runs locally in one command with zero Docker/cloud dependencies.
3. **Fine-Tuning / LoRA on Reviewer Edits**: Dropped because prompt versioning + edit-pattern analysis + regression gating is faster, auditable, and instantly reversible via `/learning/rollback`.
4. **Separate React/Next.js Build Pipeline**: Replaced with lightweight server-served HTML/JS screens (`Screen 1`, `Screen 2`, `Screen 3`, `Portal`) to eliminate frontend build friction during a 4-day build.

---

## 5. Model Routing & Storage Decisions
- **Claude Haiku (`claude-haiku-4-5-20251001`)**: Default for high-volume, low-latency steps (Task 1 RAG synthesis, Task 1 screenshot extraction, Task 2 email classification).
- **Claude Sonnet (`claude-sonnet-4-5-20250929`)**: Default for multi-constraint reasoning (Task 2 complex draft generation, Task 3 long-transcript extraction & scope synthesis).
- **Deterministic Offline Mode (`LLM_PROVIDER=mock`)**: Automatically activates when `ANTHROPIC_API_KEY` is unset so reviewers can test all APIs, HTTP handoffs, and rules with $0 API cost.
- **Storage**: Three isolated SQLite WAL databases (`data/knowledge_brain.db`, `data/inbox_agent.db`, `data/meeting_scope.db`) matching strict service boundaries.

---

## 6. What Breaks & Next Steps
- **What Breaks**:
  1. *Scale limit*: In-process cosine scanning over SQLite `chunks` stays fast under ~10k chunks (~3ms locally), but would degrade past ~100k chunks.
  2. *Cross-page live crawling in offline sandboxes*: Live crawl of `support.brilliantdirectories.com` requires outbound internet access; offline tests rely on the 12-page + 2-delta HTML fixture set.
  3. *Deterministic mode nuance*: Without a live Claude key, novel paraphrased phrasing outside keyword patterns relies on lexical overlap and may classify cautiously as `needs_clarification`.
- **Next Steps**:
  1. Run `python scripts/verify_all.py --live` with an `ANTHROPIC_API_KEY` to populate live Haiku vs. Sonnet cost/latency curves in `EVALS.md`.
  2. Swap `retrieval/store.py` to `pgvector` + Voyage/text embeddings if corpus grows past 10k articles.
  3. Wire Gmail/Zendesk webhooks into Task 2's `POST /emails` endpoint.
