"""SQLite store for projects, transcripts, baselines, scope diffs, and human approvals."""

from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class ScopeDB:
    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(str(self.db_path), timeout=15.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        try:
            with conn:
                yield conn
        finally:
            conn.close()

    def _init_schema(self) -> None:
        with self.connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS projects (
                    project_id TEXT PRIMARY KEY,
                    project_name TEXT NOT NULL,
                    approved_version INTEGER DEFAULT 0,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS transcripts (
                    transcript_id TEXT PRIMARY KEY,
                    project_id TEXT NOT NULL,
                    meeting_label TEXT NOT NULL,
                    meeting_date TEXT NOT NULL,
                    is_followup INTEGER NOT NULL DEFAULT 0,
                    raw_text TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS project_versions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    project_id TEXT NOT NULL,
                    version INTEGER NOT NULL,
                    transcript_id TEXT NOT NULL,
                    meeting_label TEXT NOT NULL,
                    analysis_json TEXT NOT NULL,
                    scope_json TEXT NOT NULL,
                    estimation_json TEXT NOT NULL,
                    proposal_json TEXT NOT NULL,
                    diff_json TEXT,
                    status TEXT NOT NULL DEFAULT 'draft_unapproved',
                    approved_by TEXT,
                    approved_at TEXT,
                    approval_notes TEXT DEFAULT '',
                    sent_at TEXT,
                    model_used TEXT NOT NULL,
                    latency_ms INTEGER NOT NULL,
                    cost_usd REAL NOT NULL,
                    created_at TEXT NOT NULL,
                    UNIQUE(project_id, version)
                );

                CREATE TABLE IF NOT EXISTS audit_history (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    project_id TEXT NOT NULL,
                    version INTEGER NOT NULL,
                    action TEXT NOT NULL,
                    actor TEXT NOT NULL,
                    details TEXT DEFAULT '',
                    created_at TEXT NOT NULL
                );
                """
            )

    def ensure_project(self, project_id: str, project_name: str) -> None:
        now = utc_now_iso()
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO projects (project_id, project_name, approved_version, created_at, updated_at)
                VALUES (?, ?, 0, ?, ?)
                ON CONFLICT(project_id) DO UPDATE SET updated_at=excluded.updated_at
                """,
                (project_id, project_name, now, now),
            )

    def save_version(self, payload: dict[str, Any]) -> int:
        now = utc_now_iso()
        with self.connect() as conn:
            max_ver = conn.execute(
                "SELECT COALESCE(MAX(version), 0) FROM project_versions WHERE project_id = ?",
                (payload["project_id"],),
            ).fetchone()[0]
            next_ver = int(max_ver) + 1
            conn.execute(
                """
                INSERT INTO project_versions
                (project_id, version, transcript_id, meeting_label, analysis_json, scope_json,
                 estimation_json, proposal_json, diff_json, status, model_used, latency_ms, cost_usd, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'draft_unapproved', ?, ?, ?, ?)
                """,
                (
                    payload["project_id"],
                    next_ver,
                    payload["transcript_id"],
                    payload["meeting_label"],
                    json.dumps(payload["analysis"]),
                    json.dumps(payload["scope"]),
                    json.dumps(payload["estimation"]),
                    json.dumps(payload["proposal"]),
                    json.dumps(payload["diff"]) if payload.get("diff") is not None else None,
                    payload["model_used"],
                    payload["latency_ms"],
                    payload["cost_usd"],
                    now,
                ),
            )
            conn.execute(
                "INSERT INTO audit_history (project_id, version, action, actor, details, created_at) VALUES (?, ?, 'generated', 'pipeline', ?, ?)",
                (payload["project_id"], next_ver, payload["meeting_label"], now),
            )
        return next_ver

    def get_approved_baseline(self, project_id: str) -> dict[str, Any] | None:
        with self.connect() as conn:
            row = conn.execute(
                """
                SELECT * FROM project_versions
                WHERE project_id = ? AND status = 'approved'
                ORDER BY version DESC LIMIT 1
                """,
                (project_id,),
            ).fetchone()
            return self._deserialize_version(row) if row else None

    def get_latest_version(self, project_id: str) -> dict[str, Any] | None:
        with self.connect() as conn:
            row = conn.execute(
                "SELECT * FROM project_versions WHERE project_id = ? ORDER BY version DESC LIMIT 1",
                (project_id,),
            ).fetchone()
            return self._deserialize_version(row) if row else None

    def get_version(self, project_id: str, version: int) -> dict[str, Any] | None:
        with self.connect() as conn:
            row = conn.execute(
                "SELECT * FROM project_versions WHERE project_id = ? AND version = ?",
                (project_id, version),
            ).fetchone()
            return self._deserialize_version(row) if row else None

    def list_projects(self) -> list[dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute("SELECT * FROM projects ORDER BY updated_at DESC").fetchall()
            out = []
            for r in rows:
                d = dict(r)
                versions = conn.execute(
                    "SELECT version, meeting_label, status, approved_by, approved_at, sent_at, created_at FROM project_versions WHERE project_id = ? ORDER BY version DESC",
                    (d["project_id"],),
                ).fetchall()
                d["versions"] = [dict(v) for v in versions]
                out.append(d)
            return out

    def approve_version(self, project_id: str, version: int, reviewer: str, notes: str) -> dict[str, Any] | None:
        now = utc_now_iso()
        with self.connect() as conn:
            row = conn.execute(
                "SELECT * FROM project_versions WHERE project_id = ? AND version = ?",
                (project_id, version),
            ).fetchone()
            if not row:
                return None
            proposal = json.loads(row["proposal_json"])
            proposal["approval_status"] = "approved"
            conn.execute(
                """
                UPDATE project_versions
                SET status = 'approved', approved_by = ?, approved_at = ?, approval_notes = ?, proposal_json = ?
                WHERE project_id = ? AND version = ?
                """,
                (reviewer, now, notes, json.dumps(proposal), project_id, version),
            )
            conn.execute(
                "UPDATE projects SET approved_version = ?, updated_at = ? WHERE project_id = ?",
                (version, now, project_id),
            )
            conn.execute(
                "INSERT INTO audit_history (project_id, version, action, actor, details, created_at) VALUES (?, ?, 'approved', ?, ?, ?)",
                (project_id, version, reviewer, notes, now),
            )
        return self.get_version(project_id, version)

    def mark_sent(self, project_id: str, version: int) -> tuple[bool, str]:
        now = utc_now_iso()
        with self.connect() as conn:
            row = conn.execute(
                "SELECT status FROM project_versions WHERE project_id = ? AND version = ?",
                (project_id, version),
            ).fetchone()
            if not row:
                return False, "Version not found"
            if row["status"] != "approved":
                return False, "Blocked: Human approval is required before sending proposal to client."
            conn.execute(
                "UPDATE project_versions SET sent_at = ? WHERE project_id = ? AND version = ?",
                (now, project_id, version),
            )
            conn.execute(
                "INSERT INTO audit_history (project_id, version, action, actor, details, created_at) VALUES (?, ?, 'sent_to_client', 'system', 'Approved proposal sent', ?)",
                (project_id, version, now),
            )
        return True, now

    def _deserialize_version(self, row: sqlite3.Row) -> dict[str, Any]:
        d = dict(row)
        d["analysis"] = json.loads(d.pop("analysis_json"))
        d["scope"] = json.loads(d.pop("scope_json"))
        d["estimation"] = json.loads(d.pop("estimation_json"))
        d["proposal"] = json.loads(d.pop("proposal_json"))
        diff_raw = d.pop("diff_json")
        d["diff"] = json.loads(diff_raw) if diff_raw else None
        return d
