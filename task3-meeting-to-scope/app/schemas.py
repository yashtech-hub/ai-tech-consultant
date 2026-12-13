"""Pydantic data contracts for Task 3: Meeting to Scope of Work."""

from __future__ import annotations

from typing import Literal
from pydantic import BaseModel, Field


FeasibilityClass = Literal[
    "existing_configuration",
    "existing_with_limitation",
    "custom_development",
    "needs_clarification",
]


class StructuredRequirement(BaseModel):
    req_id: str
    title: str
    description: str
    source_meeting: str
    speaker: str
    timestamp: str
    source_passage: str
    explicit_vs_inferred: Literal["explicit", "inferred"] = "explicit"
    status: Literal["confirmed", "unclear", "disputed"] = "confirmed"
    priority: Literal["must_have", "should_have", "optional"] = "must_have"
    feasibility: FeasibilityClass = "needs_clarification"
    feasibility_notes: str = ""
    kb_citations: list[str] = Field(default_factory=list)
    acceptance_criteria: str = ""
    dependencies: list[str] = Field(default_factory=list)


class TranscriptAnalysis(BaseModel):
    meeting_label: str
    meeting_date: str
    chunk_count: int
    requirements: list[StructuredRequirement]
    decisions: list[str]
    constraints: list[str]
    open_questions: list[str]
    contradictions: list[str] = Field(default_factory=list)


class DeliverableItem(BaseModel):
    deliverable_id: str
    req_ids: list[str]
    name: str
    description: str
    acceptance_criteria: str


class ScopeOfWork(BaseModel):
    project_objective: str
    current_problem: str
    agreed_requirements: list[StructuredRequirement]
    proposed_solution: str
    deliverables: list[DeliverableItem]
    explicit_exclusions: list[str]
    assumptions_and_dependencies: list[str]
    acceptance_criteria: list[str]
    client_responsibilities: list[str]
    open_questions_and_risks: list[str]


class TaskEstimate(BaseModel):
    task_id: str
    deliverable_id: str
    task_name: str
    phase: str
    low_hours: float
    likely_hours: float
    high_hours: float
    reasoning: str
    assumptions: str
    dependencies: list[str] = Field(default_factory=list)
    confidence: Literal["high", "medium", "low"] = "medium"


class EstimationSummary(BaseModel):
    tasks: list[TaskEstimate]
    total_low_hours: float
    total_likely_hours: float
    total_high_hours: float
    hourly_rate: float
    currency: str
    tax_rate: float
    estimated_likely_price: float
    pricing_note: str


class ClientProposal(BaseModel):
    approval_status: Literal["draft_unapproved", "approved"] = "draft_unapproved"
    executive_summary: str
    problem_and_solution: str
    scope_and_deliverables: list[str]
    timeline_and_milestones: list[str]
    effort_and_pricing_assumptions: str
    client_responsibilities: list[str]
    exclusions_and_dependencies: list[str]
    risks_and_open_questions: list[str]
    approval_and_next_steps: str


class ScopeChangeItem(BaseModel):
    change_type: Literal["added", "modified", "removed", "potentially_out_of_scope", "unchanged"]
    req_id: str
    title: str
    summary: str
    delta_likely_hours: float = 0.0
    requires_extra_quote: bool = False


class ScopeDiffReport(BaseModel):
    baseline_version: int
    new_meeting_label: str
    changes: list[ScopeChangeItem]
    delta_low_hours: float
    delta_likely_hours: float
    delta_high_hours: float
    summary: str


class ProcessTranscriptRequest(BaseModel):
    project_id: str = Field(min_length=2, max_length=64)
    project_name: str = Field(default="Client Directory Engagement", max_length=200)
    meeting_label: str = Field(default="Meeting A", max_length=64)
    meeting_date: str = Field(default="2026-12-11")
    transcript_text: str = Field(min_length=30)
    is_followup: bool = False
    model: str | None = None


class ApproveVersionRequest(BaseModel):
    reviewer: str = Field(min_length=2, max_length=100)
    notes: str = Field(default="", max_length=1000)
