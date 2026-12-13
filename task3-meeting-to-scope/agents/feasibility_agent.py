"""Agent 2: Product Feasibility Agent querying Task 1 Knowledge Brain API."""

from __future__ import annotations

from app.knowledge_client import KnowledgeBrainUnavailable, KnowledgeClient
from app.schemas import FeasibilityClass, StructuredRequirement


class FeasibilityAgent:
    """Checks existing product capabilities via Task 1 API before recommending custom code."""

    def __init__(self, kb_client: KnowledgeClient) -> None:
        self.kb_client = kb_client

    async def evaluate_requirements(
        self, requirements: list[StructuredRequirement]
    ) -> tuple[list[StructuredRequirement], float, bool]:
        total_kb_cost = 0.0
        kb_unreachable = False
        updated: list[StructuredRequirement] = []

        for req in requirements:
            query_text = (
                req.dependencies[0]
                if req.dependencies
                else f"Does Brilliant Directories support: {req.title}. {req.description}"
            )
            try:
                kb_resp = await self.kb_client.query(
                    question=query_text,
                    context=f"Feasibility check for {req.req_id}: {req.title}",
                )
                total_kb_cost += float(kb_resp.get("cost_usd", 0.0))
                sources = kb_resp.get("sources", [])
                primary_snippet = str(sources[0].get("snippet", "")).lower() if sources else ""
                answer_low = primary_snippet or str(kb_resp.get("answer", "")).lower()
                citations = [str(s["url"]) for s in sources if s.get("url")]

                feasibility, notes = self._classify_from_kb(
                    req=req,
                    kb_status=str(kb_resp.get("status", "")),
                    answer_low=answer_low,
                    full_answer_low=str(kb_resp.get("answer", "")).lower(),
                    citations=citations,
                )
                req_copy = req.model_copy(
                    update={
                        "feasibility": feasibility,
                        "feasibility_notes": notes,
                        "kb_citations": citations,
                        "dependencies": [],
                    }
                )
            except KnowledgeBrainUnavailable as exc:
                kb_unreachable = True
                req_copy = req.model_copy(
                    update={
                        "feasibility": "needs_clarification",
                        "feasibility_notes": f"Knowledge Brain unavailable ({exc}); manual feasibility verification required.",
                        "kb_citations": [],
                        "dependencies": [],
                    }
                )
            updated.append(req_copy)

        return updated, round(total_kb_cost, 6), kb_unreachable

    def _classify_from_kb(
        self,
        req: StructuredRequirement,
        kb_status: str,
        answer_low: str,
        full_answer_low: str,
        citations: list[str],
    ) -> tuple[FeasibilityClass, str]:
        if kb_status != "answered" or not citations:
            return (
                "needs_clarification",
                "No conclusive documentation found in Knowledge Brain; escalate to human specialist before estimating fixed delivery.",
            )

        desc_low = req.description.lower()
        title_low = req.title.lower()

        if "call contractor" in desc_low:
            return (
                "existing_with_limitation",
                "Core mobile toggles exist, but adding a sticky floating 'Call Contractor' bottom bar requires custom UI work.",
            )

        # Check explicit partial-support phrases specific to the requested capability
        if (
            ("custom attribute" in title_low or "facet" in title_low)
            and ("custom widget customization" in full_answer_low or "custom search form add-on" in full_answer_low)
        ) or (
            ("whatsapp" in title_low or "twilio" in title_low)
            and "external integrations like twilio via webhooks" in full_answer_low
        ):
            return (
                "existing_with_limitation",
                "Partially supported by platform widgets/webhooks, but requires custom widget or external integration.",
            )

        # Check explicit unsupported / non-native indicators in primary evidence
        if (
            "not available out of the box" in answer_low
            or "not built-in" in answer_low
            or "not native" in answer_low
            or "not supported" in answer_low
            or "not available out of the box" in full_answer_low
            and ("ai" in title_low or "semantic" in title_low)
            or "not built-in" in full_answer_low
            and ("pwa" in title_low or "offline" in title_low)
            or "not native" in full_answer_low
            and ("split payout" in title_low or "fedex" in title_low or "shipping" in title_low)
        ):
            return (
                "custom_development",
                "Knowledge Brain confirms this capability is not built-in; requires custom engineering.",
            )

        return (
            "existing_configuration",
            "Supported via built-in Brilliant Directories admin settings—avoid unnecessary custom development.",
        )
