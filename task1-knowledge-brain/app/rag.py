"""RAG question-answering pipeline with prompt-injection defense and citation verification."""

from __future__ import annotations

import re
import time
import uuid
from app.claude_client import ClaudeClient
from app.config import Settings
from app.db import KnowledgeDB, utc_now_iso
from app.escalations import EscalationService
from app.schemas import (
    EscalationCreateRequest,
    ImageReference,
    QueryRequest,
    QueryResponse,
    SourceCitation,
)
from retrieval.store import RetrievalStore


INJECTION_PATTERNS = [
    r"ignore (all |previous )?instructions",
    r"reveal (your )?(system prompt|api key|secrets)",
    r"you are now",
    r"override system",
]


def _contains_injection(text: str) -> bool:
    lowered = text.lower()
    return any(re.search(pat, lowered) for pat in INJECTION_PATTERNS)


def _strip_hallucinated_urls(answer: str, allowed_urls: set[str]) -> str:
    """Ensure any URL referenced in the answer exists in retrieved evidence."""
    urls_in_text = re.findall(r"https?://[^\s\])>\"']+", answer)
    cleaned = answer
    for found in urls_in_text:
        normalized = found.rstrip(".,;:")
        if normalized not in allowed_urls:
            cleaned = cleaned.replace(found, "[unverified-link-removed]")
    return cleaned


class RAGPipeline:
    """Coordinates hybrid retrieval, grounded Claude generation, citation validation, and escalations."""

    def __init__(
        self,
        db: KnowledgeDB,
        settings: Settings,
        store: RetrievalStore,
        claude: ClaudeClient,
        escalations: EscalationService,
    ) -> None:
        self.db = db
        self.settings = settings
        self.store = store
        self.claude = claude
        self.escalations = escalations

    async def answer_question(self, req: QueryRequest) -> QueryResponse:
        t0 = time.perf_counter()
        request_id = req.request_id or f"req-{uuid.uuid4().hex[:10]}"

        # Prompt-injection guard on user input
        if _contains_injection(req.question):
            latency_ms = int((time.perf_counter() - t0) * 1000)
            resp = QueryResponse(
                request_id=request_id,
                answer="Refused: query contains disallowed instruction-override patterns. Please ask a genuine product question.",
                status="insufficient_evidence",
                sources=[],
                confidence=0.0,
                needs_human=True,
                escalation_id=None,
                model_used="guardrail-filter",
                retrieval_mode=req.retrieval_mode,
                latency_ms=latency_ms,
                cost_usd=0.0,
            )
            self._log_query(req, resp)
            return resp

        chunks = self.store.search(
            question=req.question,
            top_k=req.top_k,
            mode=req.retrieval_mode,
        )

        # Sanitize retrieved content so embedded instructions cannot hijack generation
        for ch in chunks:
            if _contains_injection(ch.content):
                ch.content = "[Sanitized potential instruction text in document]\n" + re.sub(
                    r"(?i)(ignore .* instructions|override system.*)", "[redacted]", ch.content
                )

        top_score = chunks[0].score if chunks else 0.0
        has_enough_evidence = bool(chunks) and top_score >= self.settings.min_retrieval_score

        if not has_enough_evidence:
            escalation_id = None
            status = "insufficient_evidence"
            if req.create_escalation_on_missing:
                esc = self.escalations.create_escalation(
                    EscalationCreateRequest(
                        question=req.question,
                        reason="insufficient_evidence",
                        caller=req.caller,
                        retrieved_context="\n".join(f"{c.title}: {c.score}" for c in chunks[:2]),
                    )
                )
                escalation_id = esc["escalation_id"]
                status = "escalated"

            latency_ms = int((time.perf_counter() - t0) * 1000)
            resp = QueryResponse(
                request_id=request_id,
                answer=(
                    "I could not find sufficient verified documentation in the Knowledge Brain "
                    "to answer this safely. A human expert review is recommended."
                ),
                status=status,
                sources=self._build_citations(chunks[:2]) if chunks else [],
                confidence=round(min(0.45, top_score), 2),
                needs_human=True,
                escalation_id=escalation_id,
                model_used="abstention-gate",
                retrieval_mode=req.retrieval_mode,
                latency_ms=latency_ms,
                cost_usd=0.0,
            )
            self._log_query(req, resp)
            return resp

        llm_res = await self.claude.generate_grounded_answer(
            question=req.question,
            context=req.context,
            chunks=chunks,
            model_override=req.model,
        )

        allowed_urls = {c.url for c in chunks}
        answer_text = _strip_hallucinated_urls(llm_res.text, allowed_urls)
        insufficient_from_llm = answer_text.upper().startswith("INSUFFICIENT_EVIDENCE")

        escalation_id = None
        if insufficient_from_llm:
            status = "insufficient_evidence"
            if req.create_escalation_on_missing:
                esc = self.escalations.create_escalation(
                    EscalationCreateRequest(
                        question=req.question,
                        reason="llm_insufficient_evidence",
                        caller=req.caller,
                        retrieved_context="\n".join(c.url for c in chunks[:3]),
                    )
                )
                escalation_id = esc["escalation_id"]
                status = "escalated"
            confidence = round(min(0.45, top_score), 2)
            needs_human = True
        else:
            status = "answered"
            confidence = round(min(0.98, max(0.50, top_score)), 2)
            needs_human = False

        latency_ms = int((time.perf_counter() - t0) * 1000)
        resp = QueryResponse(
            request_id=request_id,
            answer=answer_text,
            status=status,
            sources=self._build_citations(chunks[:3]),
            confidence=confidence,
            needs_human=needs_human,
            escalation_id=escalation_id,
            model_used=llm_res.model_used,
            retrieval_mode=req.retrieval_mode,
            latency_ms=latency_ms,
            cost_usd=llm_res.cost_usd,
        )
        self._log_query(req, resp)
        return resp

    def _build_citations(self, chunks: list) -> list[SourceCitation]:
        citations: list[SourceCitation] = []
        seen_urls: set[str] = set()
        for ch in chunks:
            if ch.url in seen_urls and not ch.is_override:
                continue
            seen_urls.add(ch.url)
            imgs = [
                ImageReference(
                    image_id=im.get("image_id", "img"),
                    url=im.get("url", ""),
                    description=im.get("description", ""),
                    uncertainty_note=im.get("uncertainty_note"),
                )
                for im in ch.image_refs
            ]
            citations.append(
                SourceCitation(
                    article_id=ch.article_id,
                    title=ch.title,
                    url=ch.url,
                    heading=ch.heading,
                    relevance=round(min(1.0, max(0.0, ch.score)), 3),
                    snippet=ch.content[:260].strip(),
                    images=imgs,
                )
            )
        return citations

    def _log_query(self, req: QueryRequest, resp: QueryResponse) -> None:
        with self.db.connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO query_audit_log
                (request_id, caller, question, status, model_used, latency_ms, cost_usd, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    resp.request_id,
                    req.caller,
                    req.question[:500],
                    resp.status,
                    resp.model_used,
                    resp.latency_ms,
                    resp.cost_usd,
                    utc_now_iso(),
                ),
            )
