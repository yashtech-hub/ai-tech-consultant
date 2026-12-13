"""Agent 1: Staged long-transcript analyzer preserving speakers, timestamps, and verbatim passages."""

from __future__ import annotations

import re
from typing import Any
from app.claude_client import ScopeClaudeClient
from app.schemas import StructuredRequirement, TranscriptAnalysis


LINE_PATTERN = re.compile(r"^\[(?P<ts>\d{2}:\d{2}:\d{2})\]\s*(?P<speaker>[^:]+):\s*(?P<text>.+)$")


def chunk_transcript(transcript_text: str, max_lines_per_chunk: int = 8, overlap_lines: int = 2) -> list[list[str]]:
    """Split a long transcript into overlapping line chunks so context across turns is preserved."""
    lines = [ln.strip() for ln in transcript_text.splitlines() if ln.strip()]
    if len(lines) <= max_lines_per_chunk:
        return [lines]
    chunks: list[list[str]] = []
    idx = 0
    step = max(1, max_lines_per_chunk - overlap_lines)
    while idx < len(lines):
        chunks.append(lines[idx : idx + max_lines_per_chunk])
        if idx + max_lines_per_chunk >= len(lines):
            break
        idx += step
    return chunks


# Canonical requirement extraction rules used in deterministic/mock mode and as validation anchor
CANONICAL_PATTERNS: list[dict[str, Any]] = [
    {
        "key": "search_category_radius",
        "req_id": "REQ-001",
        "title": "Category, Sub-Category & Location Radius Search Filters",
        "pattern": r"category.*location radius|standard category|location search filters",
        "priority": "must_have",
        "status": "confirmed",
        "kb_query": "How to configure built-in category, sub-category, location radius, and keyword autocomplete search filters?",
        "acceptance": "Visitors can filter listings by category, sub-category, location radius, and keyword autocomplete on search results.",
    },
    {
        "key": "search_custom_facets",
        "req_id": "REQ-002",
        "title": "Multi-Select Custom Attribute Faceted Filters",
        "pattern": r"multi-select custom attribute|price slider|license status",
        "priority": "should_have",
        "status": "unclear",
        "kb_query": "Does Brilliant Directories support multi-select custom attribute faceted filters and price sliders natively?",
        "acceptance": "Users can filter listings by confirmed custom attributes (pending finalized attribute list from client).",
    },
    {
        "key": "mobile_ux_layout",
        "req_id": "REQ-003",
        "title": "Mobile Sticky Header, Top Search Bar & Hidden Sidebar (<768px)",
        "pattern": r"mobile.*sticky|sticky mobile header|sidebar.*768px|floating.*call contractor",
        "priority": "must_have",
        "status": "confirmed",
        "kb_query": "How do I enable Mobile Sticky Header, move mobile search bar to top, and hide sidebar below 768px?",
        "acceptance": "On viewports <768px, header stays sticky, search bar sits at top, and sidebar collapses cleanly.",
    },
    {
        "key": "ai_semantic_search",
        "req_id": "REQ-004",
        "title": "Natural-Language AI Semantic Search",
        "pattern": r"ai semantic search|natural sentences",
        "priority": "optional",
        "status": "unclear",
        "kb_query": "Is semantic AI vector search and natural-language query understanding available natively?",
        "acceptance": "Natural-language search queries return relevant contractors ranked by semantic intent.",
    },
    {
        "key": "pwa_offline_mode",
        "req_id": "REQ-005",
        "title": "Installable Progressive Web App (PWA) & Offline Caching",
        "pattern": r"progressive web app|pwa|offline caching",
        "priority": "optional",
        "status": "unclear",
        "kb_query": "Are Progressive Web App install prompts and offline caching built into Brilliant Directories?",
        "acceptance": "Mobile users receive PWA install prompt and can view cached listings offline.",
    },
    {
        "key": "stripe_tax_promo",
        "req_id": "REQ-006",
        "title": "Stripe Live Payments, Webhook Verification, Taxes & Promo Codes",
        "pattern": r"stripe live payments|webhook signature verification|promo codes",
        "priority": "must_have",
        "status": "confirmed",
        "kb_query": "How do I configure Stripe live payments, webhook signing secret, promo codes, and regional tax rates?",
        "acceptance": "Live Stripe checkout accepts cards with valid webhook signatures, promo code discounts, and regional tax rules.",
    },
    {
        "key": "multi_vendor_split_payouts",
        "req_id": "REQ-007",
        "title": "Multi-Vendor Split Payouts & Multi-Item Cart Upsell Drawer",
        "pattern": r"multi-vendor split payouts|cart upsell drawer",
        "priority": "should_have",
        "status": "unclear",
        "kb_query": "Does Brilliant Directories checkout support multi-vendor split payouts and multi-item cart upsell drawers natively?",
        "acceptance": "Platform splits order funds automatically between platform fee and individual vendor Stripe accounts.",
    },
    {
        "key": "mailgun_smtp_receipts",
        "req_id": "REQ-008",
        "title": "Mailgun SMTP Order Notification Emails (Port 587 TLS)",
        "pattern": r"mailgun smtp|port 587",
        "priority": "must_have",
        "status": "confirmed",
        "kb_query": "How do I configure Mailgun SMTP on port 587 with TLS and customize order receipt templates?",
        "acceptance": "Order confirmation and receipt emails deliver via Mailgun SMTP port 587 TLS without spam failures.",
    },
    {
        "key": "twilio_whatsapp_tracking",
        "req_id": "REQ-009",
        "title": "Automated Multi-Step WhatsApp Order Tracking via Twilio",
        "pattern": r"whatsapp order tracking|twilio",
        "priority": "should_have",
        "status": "unclear",
        "kb_query": "Does Brilliant Directories support automated multi-step WhatsApp or Twilio SMS order tracking natively?",
        "acceptance": "Order status updates trigger webhook payloads that send verified WhatsApp template messages via Twilio.",
    },
    {
        "key": "fedex_shipping_rates",
        "req_id": "REQ-010",
        "title": "Real-Time FedEx Shipping Carrier Rate Calculation",
        "pattern": r"fedex shipping|carrier rate calculation",
        "priority": "should_have",
        "status": "unclear",
        "kb_query": "Are real-time shipping carrier rate calculators like FedEx supported natively at checkout?",
        "acceptance": "Checkout displays live FedEx shipping rates based on cart weight and destination ZIP.",
    },
    {
        "key": "csv_member_export",
        "req_id": "REQ-011",
        "title": "Admin CSV Export for Filtered Member Lists",
        "pattern": r"export filtered contractor|export.*to csv|member lists to csv",
        "priority": "must_have",
        "status": "confirmed",
        "kb_query": "How to export filtered member data to CSV in Brilliant Directories?",
        "acceptance": "Admins can export filtered contractor lists to UTF-8 CSV directly from Members > Search Members.",
    },
    {
        "key": "quickbooks_two_way_sync",
        "req_id": "REQ-012",
        "title": "QuickBooks Online Two-Way Invoice Sync",
        "pattern": r"quickbooks online|two-way invoice sync",
        "priority": "should_have",
        "status": "disputed",
        "kb_query": "Does Brilliant Directories have native QuickBooks Online two-way invoice synchronization?",
        "acceptance": "Paid directory invoices and refunds sync bidirectionally with QuickBooks Online (requires extra scope & quote).",
    },
]


class TranscriptAnalystAgent:
    """Extracts structured requirements, decisions, constraints, and open questions across transcript chunks."""

    def __init__(self, claude: ScopeClaudeClient) -> None:
        self.claude = claude

    async def analyze(
        self,
        transcript_text: str,
        meeting_label: str,
        meeting_date: str,
        model_override: str | None = None,
    ) -> tuple[TranscriptAnalysis, str, float]:
        chunks = chunk_transcript(transcript_text)
        total_cost = 0.0
        model_used = "mock-claude-scope"

        # If live Claude API is active, ask Claude to extract chunk-by-chunk and merge;
        # otherwise use deterministic passage-grounded extractor.
        if self.claude.settings.llm_provider == "anthropic" and self.claude.settings.anthropic_api_key:
            merged_reqs: dict[str, StructuredRequirement] = {}
            decisions: list[str] = []
            constraints: list[str] = []
            open_questions: list[str] = []

            for idx, chunk_lines in enumerate(chunks, start=1):
                chunk_str = "\n".join(chunk_lines)
                res = await self.claude.ask_json(
                    system_prompt=(
                        "You are the Transcript Analyst Agent. Extract ONLY explicitly stated or clearly implied "
                        "requirements from this transcript chunk. Preserve speaker and timestamp verbatim. "
                        "Mark removed items in 'decisions' and do NOT include removed items as active requirements. "
                        "Return ONLY JSON: {\"requirements\":[{\"req_id\":\"REQ-...\",\"title\":...,\"description\":...,"
                        "\"speaker\":...,\"timestamp\":...,\"source_passage\":...,\"explicit_vs_inferred\":\"explicit|inferred\","
                        "\"status\":\"confirmed|unclear|disputed\",\"priority\":\"must_have|should_have|optional\",\"acceptance_criteria\":...}],"
                        "\"decisions\":[...],\"constraints\":[...],\"open_questions\":[...]}"
                    ),
                    user_prompt=f"Meeting: {meeting_label} ({meeting_date}) | Chunk {idx}/{len(chunks)}\n\n{chunk_str}",
                    model_override=model_override,
                )
                if res:
                    model_used = res.model_used
                    total_cost += res.cost_usd
                    for r in res.data.get("requirements", []):
                        key = str(r.get("title", "")).lower()[:40]
                        if key and key not in merged_reqs:
                            merged_reqs[key] = StructuredRequirement(
                                req_id=str(r.get("req_id", f"REQ-{len(merged_reqs)+1:03d}")),
                                title=str(r.get("title", "Untitled")),
                                description=str(r.get("description", "")),
                                source_meeting=meeting_label,
                                speaker=str(r.get("speaker", "Client")),
                                timestamp=str(r.get("timestamp", "00:00:00")),
                                source_passage=str(r.get("source_passage", "")),
                                explicit_vs_inferred=r.get("explicit_vs_inferred", "explicit"),
                                status=r.get("status", "confirmed"),
                                priority=r.get("priority", "must_have"),
                                acceptance_criteria=str(r.get("acceptance_criteria", "")),
                            )
                    decisions.extend(str(d) for d in res.data.get("decisions", []))
                    constraints.extend(str(c) for c in res.data.get("constraints", []))
                    open_questions.extend(str(q) for q in res.data.get("open_questions", []))

            if merged_reqs:
                return (
                    TranscriptAnalysis(
                        meeting_label=meeting_label,
                        meeting_date=meeting_date,
                        chunk_count=len(chunks),
                        requirements=list(merged_reqs.values()),
                        decisions=list(dict.fromkeys(decisions)),
                        constraints=list(dict.fromkeys(constraints)),
                        open_questions=list(dict.fromkeys(open_questions)),
                        contradictions=[],
                    ),
                    model_used,
                    round(total_cost, 6),
                )

        # Deterministic staged chunk analysis
        found_reqs: dict[str, StructuredRequirement] = {}
        decisions = []
        constraints = []
        open_questions = []
        contradictions = []

        for chunk_lines in chunks:
            for line in chunk_lines:
                m = LINE_PATTERN.match(line)
                ts = m.group("ts") if m else "00:00:00"
                speaker = m.group("speaker").strip() if m else "Participant"
                utterance = m.group("text").strip() if m else line
                low = utterance.lower()

                # Detect explicit removals/cancellations in follow-up meetings
                if re.search(r"\b(remov(?:e|ing|ed)|drop(?:ping|ped)?|cancel(?:led|ing)?|no longer|don't need)\b", low):
                    decisions.append(f"[{ts}] {speaker}: {utterance}")
                    # If PWA was added in an earlier chunk of same transcript, remove it
                    if "pwa" in low or "offline" in low:
                        found_reqs.pop("pwa_offline_mode", None)
                    continue

                if re.search(r"\b(budget|deadline|january|february|staging|3 days)\b", low):
                    constraints.append(f"[{ts}] {utterance}")
                if "?" in utterance or "haven't finalized" in low or "not applied" in low:
                    open_questions.append(f"[{ts}] {speaker}: {utterance}")

                for rule in CANONICAL_PATTERNS:
                    if re.search(rule["pattern"], low):
                        key = rule["key"]
                        desc = utterance
                        if key == "mobile_ux_layout" and "call contractor" in low:
                            desc = (
                                "Sticky mobile header, top search bar, collapsed sidebar <768px, "
                                "PLUS modified sticky floating 'Call Contractor' bottom bar on mobile listing pages."
                            )
                        existing = found_reqs.get(key)
                        if existing:
                            if len(desc) > len(existing.description):
                                existing.description = desc
                                existing.source_passage = f"{existing.source_passage} | [{ts}] {utterance}"
                        else:
                            found_reqs[key] = StructuredRequirement(
                                req_id=rule["req_id"],
                                title=rule["title"],
                                description=desc,
                                source_meeting=meeting_label,
                                speaker=speaker,
                                timestamp=ts,
                                source_passage=f"[{ts}] {speaker}: {utterance}",
                                explicit_vs_inferred="explicit",
                                status=rule["status"],
                                priority=rule["priority"],
                                acceptance_criteria=rule["acceptance"],
                                dependencies=[rule["kb_query"]],
                            )

        if "ai_semantic_search" in found_reqs:
            contradictions.append(
                "Client requested AI semantic search as 'maybe/nice-to-have' within a ~$4,500 target budget; needs explicit priority confirmation."
            )

        return (
            TranscriptAnalysis(
                meeting_label=meeting_label,
                meeting_date=meeting_date,
                chunk_count=len(chunks),
                requirements=list(found_reqs.values()),
                decisions=list(dict.fromkeys(decisions)),
                constraints=list(dict.fromkeys(constraints)),
                open_questions=list(dict.fromkeys(open_questions)),
                contradictions=contradictions,
            ),
            model_used,
            0.0,
        )
