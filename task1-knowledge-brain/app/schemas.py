"""Pydantic schemas for the Knowledge Brain API."""

from __future__ import annotations

from typing import Literal
from pydantic import BaseModel, Field


class ImageReference(BaseModel):
    image_id: str
    url: str
    description: str
    uncertainty_note: str | None = None


class SourceCitation(BaseModel):
    article_id: str
    title: str
    url: str
    heading: str = ""
    relevance: float = Field(ge=0.0, le=1.0)
    snippet: str = ""
    images: list[ImageReference] = Field(default_factory=list)


class QueryRequest(BaseModel):
    question: str = Field(min_length=2, max_length=2000)
    context: str = Field(default="", max_length=3000)
    top_k: int = Field(default=5, ge=1, le=15)
    model: str | None = None
    retrieval_mode: Literal["vector", "keyword", "hybrid", "hybrid_rerank"] = "hybrid_rerank"
    create_escalation_on_missing: bool = False
    caller: str = Field(default="api-client", max_length=64)
    request_id: str | None = None


class QueryResponse(BaseModel):
    request_id: str
    answer: str
    status: Literal["answered", "insufficient_evidence", "escalated"]
    sources: list[SourceCitation]
    confidence: float = Field(ge=0.0, le=1.0)
    needs_human: bool
    escalation_id: str | None = None
    model_used: str
    retrieval_mode: str
    latency_ms: int
    cost_usd: float


class IngestionRunRequest(BaseModel):
    mode: Literal["incremental", "full"] = "incremental"
    source: Literal["fixtures", "sitemap", "fixtures_delta"] = "fixtures"
    max_pages: int = Field(default=25, ge=1, le=500)
    chunk_strategy: Literal["heading_aware", "fixed_size"] = "heading_aware"


class IngestionJobResult(BaseModel):
    job_id: str
    status: str
    source: str
    mode: str
    added: int
    updated: int
    removed: int
    unchanged: int
    failed: int
    snapshot_id: str | None = None
    errors: list[str] = Field(default_factory=list)


class EscalationCreateRequest(BaseModel):
    question: str = Field(min_length=2, max_length=2000)
    reason: str = Field(default="insufficient_evidence", max_length=200)
    caller: str = Field(default="api-client", max_length=64)
    retrieved_context: str = Field(default="", max_length=4000)


class EscalationResolveRequest(BaseModel):
    answer: str = Field(min_length=5, max_length=4000)
    supporting_url: str = Field(default="", max_length=500)
    approved_by: str = Field(default="human-expert", max_length=100)
    scope_note: str = Field(default="General product guidance", max_length=500)
    expires_in_days: int = Field(default=90, ge=1, le=3650)


class RollbackRequest(BaseModel):
    snapshot_id: str
