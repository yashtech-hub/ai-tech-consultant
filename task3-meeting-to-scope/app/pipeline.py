"""Multi-agent orchestration pipeline for Task 3: Meeting to Scope of Work."""

from __future__ import annotations

import time
import uuid
from typing import Any
from agents.estimation_agent import EstimationAgent
from agents.feasibility_agent import FeasibilityAgent
from agents.proposal_agent import ProposalAgent
from agents.scope_agent import ScopeAgent
from agents.transcript_analyst import TranscriptAnalystAgent
from app.claude_client import ScopeClaudeClient
from app.config import ScopeSettings
from app.db import ScopeDB, utc_now_iso
from app.knowledge_client import KnowledgeClient
from app.schemas import ProcessTranscriptRequest
from scope_diff.comparator import compare_against_approved_baseline


class MeetingScopePipeline:
    """Runs the 5-agent sequence, checks approved baselines for follow-ups, and persists draft versions."""

    def __init__(self, db: ScopeDB, settings: ScopeSettings) -> None:
        self.db = db
        self.settings = settings
        self.claude = ScopeClaudeClient(settings)
        self.kb_client = KnowledgeClient(settings)
        self.analyst = TranscriptAnalystAgent(self.claude)
        self.feasibility = FeasibilityAgent(self.kb_client)
        self.scope_agent = ScopeAgent()
        self.estimator = EstimationAgent(settings)
        self.proposal_agent = ProposalAgent()

    async def process_transcript(self, req: ProcessTranscriptRequest) -> dict[str, Any]:
        t0 = time.perf_counter()
        self.db.ensure_project(req.project_id, req.project_name)

        transcript_id = f"tr-{uuid.uuid4().hex[:8]}"
        with self.db.connect() as conn:
            conn.execute(
                """
                INSERT INTO transcripts (transcript_id, project_id, meeting_label, meeting_date, is_followup, raw_text, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    transcript_id,
                    req.project_id,
                    req.meeting_label,
                    req.meeting_date,
                    1 if req.is_followup else 0,
                    req.transcript_text,
                    utc_now_iso(),
                ),
            )

        # Agent 1: Transcript Analyst (staged chunking)
        analysis, model_used, llm_cost = await self.analyst.analyze(
            transcript_text=req.transcript_text,
            meeting_label=req.meeting_label,
            meeting_date=req.meeting_date,
            model_override=req.model,
        )

        # Agent 2: Product Feasibility (calls Task 1 Knowledge Brain API)
        checked_reqs, kb_cost, kb_unreachable = await self.feasibility.evaluate_requirements(
            analysis.requirements
        )
        analysis_updated = analysis.model_copy(update={"requirements": checked_reqs})

        # Agent 3: Scope of Work
        scope = self.scope_agent.build_scope(
            project_name=req.project_name,
            analysis=analysis_updated,
            checked_requirements=checked_reqs,
        )

        # Agent 4: Task Estimation
        estimation = self.estimator.estimate(scope)

        # Follow-up comparison against APPROVED baseline only
        diff_report = None
        baseline_warning = None
        if req.is_followup:
            baseline = self.db.get_approved_baseline(req.project_id)
            if baseline is None:
                baseline_warning = (
                    "No approved baseline found for this project; approve an earlier version before finalizing change diff."
                )
            else:
                diff_report = compare_against_approved_baseline(
                    baseline=baseline,
                    new_reqs=checked_reqs,
                    new_est=estimation,
                    new_deliverables=[d.model_dump() for d in scope.deliverables],
                    new_meeting_label=req.meeting_label,
                )

        # Agent 5: Client Proposal
        proposal = self.proposal_agent.build_proposal(
            project_name=req.project_name,
            scope=scope,
            estimation=estimation,
            diff=diff_report,
        )

        latency_ms = int((time.perf_counter() - t0) * 1000)
        total_cost = round(llm_cost + kb_cost, 6)

        version_num = self.db.save_version(
            {
                "project_id": req.project_id,
                "transcript_id": transcript_id,
                "meeting_label": req.meeting_label,
                "analysis": analysis_updated.model_dump(),
                "scope": scope.model_dump(),
                "estimation": estimation.model_dump(),
                "proposal": proposal.model_dump(),
                "diff": diff_report.model_dump() if diff_report else None,
                "model_used": model_used,
                "latency_ms": latency_ms,
                "cost_usd": total_cost,
            }
        )

        saved = self.db.get_version(req.project_id, version_num)
        assert saved is not None
        saved["kb_unreachable"] = kb_unreachable
        saved["baseline_warning"] = baseline_warning
        return saved
