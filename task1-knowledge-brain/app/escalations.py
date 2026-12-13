"""Human escalation workflow and versioned expert knowledge overrides."""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any
from app.db import KnowledgeDB, utc_now_iso
from app.schemas import EscalationCreateRequest, EscalationResolveRequest


class EscalationService:
    """Manages unanswered question escalations and versioned expert resolutions."""

    def __init__(self, db: KnowledgeDB) -> None:
        self.db = db

    def create_escalation(self, req: EscalationCreateRequest) -> dict[str, Any]:
        esc_id = f"esc-{uuid.uuid4().hex[:8]}"
        now = utc_now_iso()
        with self.db.connect() as conn:
            conn.execute(
                """
                INSERT INTO escalations (escalation_id, question, caller, reason, retrieved_context, status, created_at)
                VALUES (?, ?, ?, ?, ?, 'open', ?)
                """,
                (esc_id, req.question, req.caller, req.reason, req.retrieved_context, now),
            )
            conn.execute(
                "INSERT INTO eval_candidates (question, escalation_id, created_at) VALUES (?, ?, ?)",
                (req.question, esc_id, now),
            )
        return {
            "escalation_id": esc_id,
            "question": req.question,
            "caller": req.caller,
            "reason": req.reason,
            "status": "open",
            "created_at": now,
        }

    def list_escalations(self, status: str | None = None) -> list[dict[str, Any]]:
        with self.db.connect() as conn:
            if status:
                rows = conn.execute(
                    "SELECT * FROM escalations WHERE status = ? ORDER BY created_at DESC", (status,)
                ).fetchall()
            else:
                rows = conn.execute("SELECT * FROM escalations ORDER BY created_at DESC").fetchall()
            result = []
            for r in rows:
                d = dict(r)
                d["resolution"] = json.loads(d["resolution_json"]) if d["resolution_json"] else None
                result.append(d)
            return result

    def resolve_escalation(self, escalation_id: str, req: EscalationResolveRequest) -> dict[str, Any] | None:
        now_dt = datetime.now(timezone.utc)
        now_iso = now_dt.isoformat()
        expires_at = (now_dt + timedelta(days=req.expires_in_days)).isoformat()

        with self.db.connect() as conn:
            esc = conn.execute(
                "SELECT * FROM escalations WHERE escalation_id = ?", (escalation_id,)
            ).fetchone()
            if not esc:
                return None

            existing_versions = conn.execute(
                "SELECT MAX(version) FROM kb_overrides WHERE escalation_id = ?", (escalation_id,)
            ).fetchone()[0]
            next_version = (existing_versions or 0) + 1
            override_id = f"ovr-{uuid.uuid4().hex[:8]}"

            resolution_payload = {
                "override_id": override_id,
                "version": next_version,
                "answer": req.answer,
                "supporting_url": req.supporting_url,
                "approved_by": req.approved_by,
                "scope_note": req.scope_note,
                "expires_at": expires_at,
            }

            conn.execute(
                """
                UPDATE escalations
                SET status = 'resolved', resolved_at = ?, resolution_json = ?
                WHERE escalation_id = ?
                """,
                (now_iso, json.dumps(resolution_payload), escalation_id),
            )

            # Deactivate older versions of this escalation override before inserting new version
            conn.execute(
                "UPDATE kb_overrides SET is_active = 0 WHERE escalation_id = ?",
                (escalation_id,),
            )
            conn.execute(
                """
                INSERT INTO kb_overrides
                (override_id, escalation_id, question, answer, supporting_url, approved_by, scope_note, version, expires_at, is_active, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?)
                """,
                (
                    override_id,
                    escalation_id,
                    esc["question"],
                    req.answer,
                    req.supporting_url,
                    req.approved_by,
                    req.scope_note,
                    next_version,
                    expires_at,
                    now_iso,
                ),
            )

        return {
            "escalation_id": escalation_id,
            "status": "resolved",
            "override_id": override_id,
            "version": next_version,
            "expires_at": expires_at,
        }
