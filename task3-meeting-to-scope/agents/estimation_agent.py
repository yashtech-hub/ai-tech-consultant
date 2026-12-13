"""Agent 4: Estimation Agent generating low/likely/high engineering task hour breakdowns."""

from __future__ import annotations

from app.config import ScopeSettings
from app.schemas import EstimationSummary, ScopeOfWork, TaskEstimate


# (low, likely, high) task templates keyed by feasibility classification
PHASE_HOURS_BY_FEASIBILITY: dict[str, list[tuple[str, str, float, float, float, str]]] = {
    "existing_configuration": [
        ("Requirements & Setting Verification", "Design", 0.5, 1.0, 1.5, "Confirm native admin setting names and current theme version."),
        ("Admin Configuration & Styling", "Backend/Config", 1.0, 2.0, 3.0, "Apply documented Brilliant Directories admin settings without custom code."),
        ("QA & Cross-Device Acceptance Test", "Testing", 0.5, 1.0, 2.0, "Verify behavior on desktop and mobile viewports in staging."),
    ],
    "existing_with_limitation": [
        ("Requirements Clarification & API Design", "Design", 1.5, 2.5, 4.0, "Finalize custom attributes/external webhook payload schema."),
        ("Widget / Webhook Backend Integration", "Backend", 3.0, 5.0, 8.0, "Implement custom search form / external webhook consumer with retries."),
        ("Frontend UI Wiring", "Frontend", 2.0, 3.5, 6.0, "Update results template and interactive filter controls."),
        ("Automated & UAT Testing", "Testing", 1.5, 2.5, 4.0, "Test edge cases, error handling, and staging acceptance criteria."),
    ],
    "custom_development": [
        ("Architecture & Technical Spike", "Design", 2.0, 4.0, 6.0, "Design custom service/extension because Knowledge Brain confirms feature is non-native."),
        ("Backend Service / Custom Logic", "Backend", 6.0, 10.0, 16.0, "Build custom backend endpoints, indexing, or payout logic."),
        ("Frontend Components & Error States", "Frontend", 4.0, 7.0, 11.0, "Build custom UI components, responsive layout, and failure states."),
        ("Integration, E2E Testing & Deployment", "Testing/Deploy", 3.0, 5.0, 8.0, "Automated test suite, staging verification, and production rollout."),
    ],
}


class EstimationAgent:
    """Produces transparent low/likely/high estimates grounded in feasibility findings."""

    def __init__(self, settings: ScopeSettings) -> None:
        self.settings = settings

    def estimate(self, scope: ScopeOfWork) -> EstimationSummary:
        req_map = {r.req_id: r for r in scope.agreed_requirements}
        tasks: list[TaskEstimate] = []
        t_idx = 1

        for deliv in scope.deliverables:
            req = req_map.get(deliv.req_ids[0]) if deliv.req_ids else None
            feasibility = req.feasibility if req else "custom_development"
            # Modified mobile UX with custom sticky bottom bar has higher UI effort than config-only
            if req and "call contractor" in req.description.lower():
                feasibility = "existing_with_limitation"

            template = PHASE_HOURS_BY_FEASIBILITY.get(
                feasibility, PHASE_HOURS_BY_FEASIBILITY["custom_development"]
            )
            confidence = (
                "high"
                if feasibility == "existing_configuration"
                else ("medium" if feasibility == "existing_with_limitation" else "low")
            )
            for name, phase, low, likely, high, reasoning in template:
                tasks.append(
                    TaskEstimate(
                        task_id=f"TSK-{t_idx:03d}",
                        deliverable_id=deliv.deliverable_id,
                        task_name=f"{deliv.name}: {name}",
                        phase=phase,
                        low_hours=low,
                        likely_hours=likely,
                        high_hours=high,
                        reasoning=reasoning,
                        assumptions=f"Derived from feasibility={feasibility}; assumes timely client staging feedback.",
                        dependencies=req.kb_citations[:1] if req else [],
                        confidence=confidence,
                    )
                )
                t_idx += 1

        total_low = round(sum(t.low_hours for t in tasks), 1)
        total_likely = round(sum(t.likely_hours for t in tasks), 1)
        total_high = round(sum(t.high_hours for t in tasks), 1)
        subtotal = total_likely * self.settings.hourly_rate
        total_price = round(subtotal * (1.0 + self.settings.tax_rate), 2)

        return EstimationSummary(
            tasks=tasks,
            total_low_hours=total_low,
            total_likely_hours=total_likely,
            total_high_hours=total_high,
            hourly_rate=self.settings.hourly_rate,
            currency=self.settings.currency,
            tax_rate=self.settings.tax_rate,
            estimated_likely_price=total_price,
            pricing_note=(
                f"Indicative estimate only (not a binding quote): {total_likely} likely hours "
                f"(range {total_low}-{total_high}h) x {self.settings.currency} {self.settings.hourly_rate:.2f}/hr "
                f"+ {self.settings.tax_rate * 100:.1f}% tax. Requires human approval."
            ),
        )
