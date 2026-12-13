"""Agent 5: Proposal and Review Agent synthesizing consistent client-ready proposals."""

from __future__ import annotations

from app.schemas import ClientProposal, EstimationSummary, ScopeDiffReport, ScopeOfWork


class ProposalAgent:
    """Combines Scope of Work, Feasibility findings, and Estimates into a draft client proposal."""

    def build_proposal(
        self,
        project_name: str,
        scope: ScopeOfWork,
        estimation: EstimationSummary,
        diff: ScopeDiffReport | None = None,
    ) -> ClientProposal:
        deliverable_lines = [
            f"{d.deliverable_id} — {d.name}: {d.description} | Acceptance: {d.acceptance_criteria}"
            for d in scope.deliverables
        ]

        diff_note = (
            f" Follow-up revision compared against approved baseline v{diff.baseline_version}: {diff.summary}"
            if diff
            else ""
        )

        milestones = [
            "Milestone 1 (Days 1-2): Confirm open questions, staging credentials, and native Brilliant Directories configuration.",
            "Milestone 2 (Days 3-7): Implement scoped widget/webhook extensions and custom deliverables.",
            "Milestone 3 (Days 8-10): Staging QA, client UAT sign-off, and production deployment.",
        ]

        return ClientProposal(
            approval_status="draft_unapproved",
            executive_summary=(
                f"Proposal for {project_name}. By checking existing product capabilities in our Knowledge Brain first, "
                f"we maximize built-in settings and reserve custom engineering strictly for verified platform gaps.{diff_note}"
            ),
            problem_and_solution=f"{scope.current_problem} {scope.proposed_solution}",
            scope_and_deliverables=deliverable_lines,
            timeline_and_milestones=milestones,
            effort_and_pricing_assumptions=(
                f"Estimated Effort: {estimation.total_low_hours}h (low) / {estimation.total_likely_hours}h (likely) / "
                f"{estimation.total_high_hours}h (high). Indicative Likely Total: {estimation.currency} "
                f"{estimation.estimated_likely_price:,.2f}. {estimation.pricing_note}"
            ),
            client_responsibilities=scope.client_responsibilities,
            exclusions_and_dependencies=scope.explicit_exclusions + scope.assumptions_and_dependencies,
            risks_and_open_questions=scope.open_questions_and_risks,
            approval_and_next_steps=(
                "INTERNAL GATE: This proposal cannot be transmitted to the client until a human reviewer "
                "approves the scope, exclusions, and estimates."
            ),
        )
