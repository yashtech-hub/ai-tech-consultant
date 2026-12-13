"""Follow-up scope comparison against the approved project baseline."""

from __future__ import annotations

from app.schemas import (
    EstimationSummary,
    ScopeChangeItem,
    ScopeDiffReport,
    StructuredRequirement,
)


def _hours_by_req(reqs: list[StructuredRequirement], est: EstimationSummary, deliverables: list[dict]) -> dict[str, float]:
    deliv_to_req: dict[str, str] = {}
    for d in deliverables:
        for rid in d.get("req_ids", []):
            deliv_to_req[d["deliverable_id"]] = rid
    totals: dict[str, float] = {r.req_id: 0.0 for r in reqs}
    for task in est.tasks:
        rid = deliv_to_req.get(task.deliverable_id)
        if rid:
            totals[rid] = round(totals.get(rid, 0.0) + task.likely_hours, 1)
    return totals


def compare_against_approved_baseline(
    baseline: dict,
    new_reqs: list[StructuredRequirement],
    new_est: EstimationSummary,
    new_deliverables: list[dict],
    new_meeting_label: str,
) -> ScopeDiffReport:
    """Compare follow-up meeting requirements against the latest APPROVED baseline version."""
    base_reqs = [StructuredRequirement.model_validate(r) for r in baseline["scope"]["agreed_requirements"]]
    base_est = EstimationSummary.model_validate(baseline["estimation"])
    base_deliverables = baseline["scope"]["deliverables"]

    base_map = {r.req_id: r for r in base_reqs}
    new_map = {r.req_id: r for r in new_reqs}

    base_hours = _hours_by_req(base_reqs, base_est, base_deliverables)
    new_hours = _hours_by_req(new_reqs, new_est, new_deliverables)

    changes: list[ScopeChangeItem] = []

    # Check items present in baseline
    for rid, breq in base_map.items():
        if rid not in new_map:
            changes.append(
                ScopeChangeItem(
                    change_type="removed",
                    req_id=rid,
                    title=breq.title,
                    summary=f"Removed in {new_meeting_label} (previously {base_hours.get(rid, 0.0)}h likely).",
                    delta_likely_hours=-base_hours.get(rid, 0.0),
                    requires_extra_quote=False,
                )
            )
        else:
            nreq = new_map[rid]
            if nreq.description.strip() != breq.description.strip():
                delta_h = round(new_hours.get(rid, 0.0) - base_hours.get(rid, 0.0), 1)
                changes.append(
                    ScopeChangeItem(
                        change_type="modified",
                        req_id=rid,
                        title=nreq.title,
                        summary=f"Modified requirement: {nreq.description}",
                        delta_likely_hours=delta_h,
                        requires_extra_quote=delta_h > 0,
                    )
                )
            else:
                changes.append(
                    ScopeChangeItem(
                        change_type="unchanged",
                        req_id=rid,
                        title=nreq.title,
                        summary="Unchanged from approved baseline.",
                        delta_likely_hours=0.0,
                        requires_extra_quote=False,
                    )
                )

    # Check newly introduced items
    for rid, nreq in new_map.items():
        if rid in base_map:
            continue
        is_oos = (
            nreq.status == "disputed"
            or nreq.feasibility == "needs_clarification"
            or nreq.feasibility == "custom_development"
        )
        changes.append(
            ScopeChangeItem(
                change_type="potentially_out_of_scope" if is_oos else "added",
                req_id=rid,
                title=nreq.title,
                summary=(
                    f"Out-of-scope addition ({nreq.feasibility}): requires separate quote & clarification."
                    if is_oos
                    else f"Added in {new_meeting_label} ({nreq.feasibility})."
                ),
                delta_likely_hours=new_hours.get(rid, 0.0),
                requires_extra_quote=True,
            )
        )

    delta_low = round(new_est.total_low_hours - base_est.total_low_hours, 1)
    delta_likely = round(new_est.total_likely_hours - base_est.total_likely_hours, 1)
    delta_high = round(new_est.total_high_hours - base_est.total_high_hours, 1)

    added_c = sum(1 for c in changes if c.change_type == "added")
    mod_c = sum(1 for c in changes if c.change_type == "modified")
    rem_c = sum(1 for c in changes if c.change_type == "removed")
    oos_c = sum(1 for c in changes if c.change_type == "potentially_out_of_scope")

    summary = (
        f"{added_c} added, {mod_c} modified, {rem_c} removed, {oos_c} potentially out-of-scope "
        f"(net likely hours delta: {delta_likely:+.1f}h)."
    )

    return ScopeDiffReport(
        baseline_version=int(baseline["version"]),
        new_meeting_label=new_meeting_label,
        changes=changes,
        delta_low_hours=delta_low,
        delta_likely_hours=delta_likely,
        delta_high_hours=delta_high,
        summary=summary,
    )
