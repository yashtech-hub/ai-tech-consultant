# 10-Minute Demo Walkthrough Guide

Start the stack with `python start.py`, then follow this walkthrough (max 10 minutes; first 30s on camera):

1. **0:00 – 0:30 | Introduction (On Camera)**
   - Explain the business problem: SaaS/agency pricing compressed 10x, so bottlenecks moved from coding to product knowledge, inbox replies, and meeting-to-scope turnarounds.
   - Show the Portal (`http://127.0.0.1:8000`) and explain why Support Inbox Copilot and Meeting-to-Scope Builder consume Knowledge Brain over HTTP rather than duplicating RAG code.

2. **0:30 – 3:00 | Knowledge Brain (`http://127.0.0.1:8001`)**
   - Ask a product question answered by article text + screenshot (e.g., *"Where do I upload the website logo and what max width is shown?"*). Point out cited URL + extracted screenshot details.
   - Ask an unsupported question (e.g., *"Does Brilliant Directories support real-time GraphQL POS inventory sync?"*). Show `insufficient_evidence` + human escalation creation.
   - Resolve the escalation as a human expert, re-ask the question, and show the versioned expert answer flowing back into retrieval.
   - Explain daily incremental sitemap diffing (added / updated / removed / failed) and deactivation of removed articles.

3. **3:00 – 5:00 | Support Inbox Copilot (`http://127.0.0.1:8002`)**
   - Select a How-To email, show classification, Task 1 API citation, and structured draft.
   - Edit a draft, submit with a correction reason, and show the feedback record + prompt version tracking.
   - Show a Refund / Complaint email: demonstrate safety guardrail blocking autonomous send even if streak >= 20, and demonstrate the 20-consecutive-unchanged counter resetting on edit.

4. **5:00 – 7:45 | Meeting-to-Scope Builder (`http://127.0.0.1:8003`)**
   - Load Meeting A transcript, run the 5-agent pipeline, inspect extracted requirements with verbatim transcript timestamps, Knowledge Brain feasibility badges (`existing_configuration` vs `custom_development`), low/likely/high hour estimates, and client proposal.
   - Approve Meeting A baseline.
   - Load Meeting C (follow-up), run change comparison against the approved baseline, and highlight Added, Modified, Removed, and Out-of-Scope items + re-estimated hours.

5. **7:45 – 9:00 | Evaluations & Failure Case**
   - Walk through `EVALS.md` metrics (quality, retrieval recall, citation accuracy, latency, cost, safety).
   - Demonstrate a live failure case: stop Task 1 (or trigger a timeout) and show Task 2 displaying `"Knowledge service unavailable"` instead of hallucinating a reply, plus unapproved proposal send rejection (`409`).

6. **9:00 – 10:00 | Limitations & Next Steps**
   - Discuss current limits honestly (e.g. local SQLite vs pgvector at 100k+ chunks, simulated email transport, need for live Anthropic key for live model evals if offline).
