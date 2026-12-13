"""Agent 3: Scope of Work Agent converting feasible requirements into deliverables and exclusions."""

from __future__ import annotations

from app.schemas import DeliverableItem, ScopeOfWork, StructuredRequirement, TranscriptAnalysis


class ScopeAgent:
    """Produces structured SOW with deliverables, explicit exclusions, and testable acceptance criteria."""

    def build_scope(
        self,
        project_name: str,
        analysis: TranscriptAnalysis,
        checked_requirements: list[StructuredRequirement],
    ) -> ScopeOfWork:
        deliverables: list[DeliverableItem] = []
        exclusions: list[str] = []
        acceptance_list: list[str] = []
        assumptions: list[str] = [
            "Client provides admin credentials and staging access before kickoff.",
            "All configuration-only items use native Brilliant Directories settings documented in the Knowledge Brain.",
        ]
        open_questions = list(analysis.open_questions) + list(analysis.contradictions)

        for idx, req in enumerate(checked_requirements, start=1):
            del_id = f"DEL-{idx:03d}"
            # Keep out-of-scope / needs_clarification / disputed items visibly flagged rather than silently committed
            if req.status == "disputed" or req.feasibility == "needs_clarification":
                exclusions.append(
                    f"{req.req_id} ({req.title}) — Excluded from baseline pending clarification/separate quote."
                )
                open_questions.append(
                    f"Clarify {req.req_id} ({req.title}): {req.feasibility_notes}"
                )
                continue

            crit = req.acceptance_criteria or f"Verified in staging against {req.source_passage}"
            deliverables.append(
                DeliverableItem(
                    deliverable_id=del_id,
                    req_ids=[req.req_id],
                    name=req.title,
                    description=f"[{req.feasibility}] {req.description}",
                    acceptance_criteria=crit,
                )
            )
            acceptance_list.append(f"{del_id} ({req.req_id}): {crit}")

            if req.feasibility == "existing_with_limitation":
                assumptions.append(
                    f"{req.req_id}: Relies on platform webhooks/widgets plus agreed external credentials or add-on license."
                )
            elif req.feasibility == "custom_development":
                assumptions.append(
                    f"{req.req_id}: Custom implementation scoped only to stated requirements; ongoing third-party API fees excluded."
                )

        for dec in analysis.decisions:
            if "remov" in dec.lower() or "don't need" in dec.lower():
                exclusions.append(f"Explicitly removed by client: {dec}")

        return ScopeOfWork(
            project_objective=f"Deliver validated improvements for {project_name} based on {analysis.meeting_label}.",
            current_problem=(
                "Client reported friction in existing discovery/checkout/UX workflows and requested a clear "
                "separation between built-in platform configuration and custom engineering."
            ),
            agreed_requirements=checked_requirements,
            proposed_solution=(
                "Configure native Brilliant Directories settings first to minimize cost, then implement targeted "
                "custom extensions only where Knowledge Brain confirmed native product limitations."
            ),
            deliverables=deliverables,
            explicit_exclusions=exclusions or ["Unrequested third-party ERP integrations and custom mobile native apps."],
            assumptions_and_dependencies=list(dict.fromkeys(assumptions)) + analysis.constraints,
            acceptance_criteria=acceptance_list,
            client_responsibilities=[
                "Finalize any unconfirmed custom attribute names and third-party API keys (Stripe/Mailgun/Twilio).",
                "Complete staging UAT sign-off within 3 business days of delivery.",
            ],
            open_questions_and_risks=list(dict.fromkeys(open_questions)),
        )
