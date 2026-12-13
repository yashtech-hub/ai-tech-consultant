"""SQLite persistence layer for Knowledge Brain (articles, chunks, FTS5, manifest, escalations, snapshots)."""

from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class KnowledgeDB:
    """Thread-safe wrapper around SQLite + FTS5 for Knowledge Brain state."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(str(self.db_path), timeout=15.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA foreign_keys=ON;")
        try:
            with conn:
                yield conn
        finally:
            conn.close()

    def _init_schema(self) -> None:
        with self.connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS articles (
                    article_id TEXT PRIMARY KEY,
                    url TEXT UNIQUE NOT NULL,
                    title TEXT NOT NULL,
                    category TEXT DEFAULT '',
                    folder TEXT DEFAULT '',
                    lastmod TEXT DEFAULT '',
                    content_hash TEXT NOT NULL,
                    raw_text TEXT NOT NULL,
                    sections_json TEXT NOT NULL,
                    is_active INTEGER DEFAULT 1,
                    version INTEGER DEFAULT 1,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS article_images (
                    image_id TEXT PRIMARY KEY,
                    article_id TEXT NOT NULL,
                    url TEXT NOT NULL,
                    alt_text TEXT DEFAULT '',
                    surrounding_text TEXT DEFAULT '',
                    vision_description TEXT DEFAULT '',
                    uncertainty_note TEXT,
                    is_active INTEGER DEFAULT 1,
                    updated_at TEXT NOT NULL,
                    FOREIGN KEY (article_id) REFERENCES articles(article_id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS chunks (
                    chunk_id TEXT PRIMARY KEY,
                    article_id TEXT NOT NULL,
                    url TEXT NOT NULL,
                    title TEXT NOT NULL,
                    heading TEXT DEFAULT '',
                    chunk_index INTEGER NOT NULL,
                    content TEXT NOT NULL,
                    image_refs_json TEXT NOT NULL,
                    embedding_json TEXT NOT NULL,
                    chunk_strategy TEXT NOT NULL,
                    is_active INTEGER DEFAULT 1,
                    updated_at TEXT NOT NULL,
                    FOREIGN KEY (article_id) REFERENCES articles(article_id) ON DELETE CASCADE
                );

                CREATE VIRTUAL TABLE IF NOT EXISTS chunks_fts USING fts5(
                    chunk_id UNINDEXED,
                    title,
                    heading,
                    content
                );

                CREATE TABLE IF NOT EXISTS crawl_manifest (
                    url TEXT PRIMARY KEY,
                    lastmod TEXT DEFAULT '',
                    content_hash TEXT DEFAULT '',
                    status TEXT NOT NULL,
                    attempts INTEGER DEFAULT 0,
                    last_error TEXT DEFAULT '',
                    last_crawled_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS ingestion_jobs (
                    job_id TEXT PRIMARY KEY,
                    mode TEXT NOT NULL,
                    source TEXT NOT NULL,
                    status TEXT NOT NULL,
                    added INTEGER DEFAULT 0,
                    updated INTEGER DEFAULT 0,
                    removed INTEGER DEFAULT 0,
                    unchanged INTEGER DEFAULT 0,
                    failed INTEGER DEFAULT 0,
                    snapshot_id TEXT,
                    started_at TEXT NOT NULL,
                    finished_at TEXT,
                    details_json TEXT DEFAULT '{}'
                );

                CREATE TABLE IF NOT EXISTS kb_snapshots (
                    snapshot_id TEXT PRIMARY KEY,
                    created_at TEXT NOT NULL,
                    article_state_json TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS escalations (
                    escalation_id TEXT PRIMARY KEY,
                    question TEXT NOT NULL,
                    caller TEXT NOT NULL,
                    reason TEXT NOT NULL,
                    retrieved_context TEXT DEFAULT '',
                    status TEXT NOT NULL DEFAULT 'open',
                    created_at TEXT NOT NULL,
                    resolved_at TEXT,
                    resolution_json TEXT
                );

                CREATE TABLE IF NOT EXISTS kb_overrides (
                    override_id TEXT PRIMARY KEY,
                    escalation_id TEXT,
                    question TEXT NOT NULL,
                    answer TEXT NOT NULL,
                    supporting_url TEXT DEFAULT '',
                    approved_by TEXT NOT NULL,
                    scope_note TEXT DEFAULT '',
                    version INTEGER DEFAULT 1,
                    expires_at TEXT NOT NULL,
                    is_active INTEGER DEFAULT 1,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS eval_candidates (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    question TEXT NOT NULL,
                    escalation_id TEXT,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS query_audit_log (
                    request_id TEXT PRIMARY KEY,
                    caller TEXT NOT NULL,
                    question TEXT NOT NULL,
                    status TEXT NOT NULL,
                    model_used TEXT NOT NULL,
                    latency_ms INTEGER NOT NULL,
                    cost_usd REAL NOT NULL,
                    created_at TEXT NOT NULL
                );
                """
            )

    def create_snapshot(self, snapshot_id: str) -> str:
        """Persist current active articles/chunks state before mutation for rollback."""
        with self.connect() as conn:
            articles = [dict(r) for r in conn.execute("SELECT * FROM articles").fetchall()]
            images = [dict(r) for r in conn.execute("SELECT * FROM article_images").fetchall()]
            chunks = [dict(r) for r in conn.execute("SELECT * FROM chunks").fetchall()]
            manifest = [dict(r) for r in conn.execute("SELECT * FROM crawl_manifest").fetchall()]
            payload = {
                "articles": articles,
                "images": images,
                "chunks": chunks,
                "manifest": manifest,
            }
            conn.execute(
                "INSERT OR REPLACE INTO kb_snapshots (snapshot_id, created_at, article_state_json) VALUES (?, ?, ?)",
                (snapshot_id, utc_now_iso(), json.dumps(payload)),
            )
        return snapshot_id

    def restore_snapshot(self, snapshot_id: str) -> bool:
        """Roll back articles, images, chunks, FTS index, and manifest to a snapshot."""
        with self.connect() as conn:
            row = conn.execute(
                "SELECT article_state_json FROM kb_snapshots WHERE snapshot_id = ?",
                (snapshot_id,),
            ).fetchone()
            if not row:
                return False
            state = json.loads(row["article_state_json"])
            conn.execute("DELETE FROM chunks")
            conn.execute("DELETE FROM chunks_fts")
            conn.execute("DELETE FROM article_images")
            conn.execute("DELETE FROM articles")
            conn.execute("DELETE FROM crawl_manifest")

            for a in state["articles"]:
                conn.execute(
                    """
                    INSERT INTO articles
                    (article_id, url, title, category, folder, lastmod, content_hash, raw_text, sections_json, is_active, version, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        a["article_id"], a["url"], a["title"], a["category"], a["folder"],
                        a["lastmod"], a["content_hash"], a["raw_text"], a["sections_json"],
                        a["is_active"], a["version"], a["updated_at"],
                    ),
                )
            for img in state["images"]:
                conn.execute(
                    """
                    INSERT INTO article_images
                    (image_id, article_id, url, alt_text, surrounding_text, vision_description, uncertainty_note, is_active, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        img["image_id"], img["article_id"], img["url"], img["alt_text"],
                        img["surrounding_text"], img["vision_description"], img["uncertainty_note"],
                        img["is_active"], img["updated_at"],
                    ),
                )
            for c in state["chunks"]:
                conn.execute(
                    """
                    INSERT INTO chunks
                    (chunk_id, article_id, url, title, heading, chunk_index, content, image_refs_json, embedding_json, chunk_strategy, is_active, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        c["chunk_id"], c["article_id"], c["url"], c["title"], c["heading"],
                        c["chunk_index"], c["content"], c["image_refs_json"], c["embedding_json"],
                        c["chunk_strategy"], c["is_active"], c["updated_at"],
                    ),
                )
                if c["is_active"]:
                    conn.execute(
                        "INSERT INTO chunks_fts (chunk_id, title, heading, content) VALUES (?, ?, ?, ?)",
                        (c["chunk_id"], c["title"], c["heading"], c["content"]),
                    )
            for m in state["manifest"]:
                conn.execute(
                    """
                    INSERT INTO crawl_manifest
                    (url, lastmod, content_hash, status, attempts, last_error, last_crawled_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        m["url"], m["lastmod"], m["content_hash"], m["status"],
                        m["attempts"], m["last_error"], m["last_crawled_at"],
                    ),
                )
        return True

    def upsert_article_with_chunks(
        self,
        article: dict[str, Any],
        images: list[dict[str, Any]],
        chunks: list[dict[str, Any]],
    ) -> None:
        """Atomically replace an article's active record, images, chunks, and FTS entries."""
        now = utc_now_iso()
        with self.connect() as conn:
            existing = conn.execute(
                "SELECT version FROM articles WHERE article_id = ?",
                (article["article_id"],),
            ).fetchone()
            version = (existing["version"] + 1) if existing else 1

            conn.execute(
                """
                INSERT INTO articles
                (article_id, url, title, category, folder, lastmod, content_hash, raw_text, sections_json, is_active, version, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?)
                ON CONFLICT(article_id) DO UPDATE SET
                    url=excluded.url,
                    title=excluded.title,
                    category=excluded.category,
                    folder=excluded.folder,
                    lastmod=excluded.lastmod,
                    content_hash=excluded.content_hash,
                    raw_text=excluded.raw_text,
                    sections_json=excluded.sections_json,
                    is_active=1,
                    version=excluded.version,
                    updated_at=excluded.updated_at
                """,
                (
                    article["article_id"],
                    article["url"],
                    article["title"],
                    article.get("category", ""),
                    article.get("folder", ""),
                    article.get("lastmod", ""),
                    article["content_hash"],
                    article["raw_text"],
                    json.dumps(article["sections"]),
                    version,
                    now,
                ),
            )

            # Remove old chunks and FTS rows for idempotency
            old_chunk_ids = [
                r["chunk_id"]
                for r in conn.execute(
                    "SELECT chunk_id FROM chunks WHERE article_id = ?",
                    (article["article_id"],),
                ).fetchall()
            ]
            for cid in old_chunk_ids:
                conn.execute("DELETE FROM chunks_fts WHERE chunk_id = ?", (cid,))
            conn.execute("DELETE FROM chunks WHERE article_id = ?", (article["article_id"],))
            conn.execute("DELETE FROM article_images WHERE article_id = ?", (article["article_id"],))

            for img in images:
                conn.execute(
                    """
                    INSERT INTO article_images
                    (image_id, article_id, url, alt_text, surrounding_text, vision_description, uncertainty_note, is_active, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, 1, ?)
                    """,
                    (
                        img["image_id"],
                        article["article_id"],
                        img["url"],
                        img.get("alt_text", ""),
                        img.get("surrounding_text", ""),
                        img.get("vision_description", ""),
                        img.get("uncertainty_note"),
                        now,
                    ),
                )

            for ch in chunks:
                conn.execute(
                    """
                    INSERT INTO chunks
                    (chunk_id, article_id, url, title, heading, chunk_index, content, image_refs_json, embedding_json, chunk_strategy, is_active, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?)
                    """,
                    (
                        ch["chunk_id"],
                        article["article_id"],
                        ch["url"],
                        ch["title"],
                        ch.get("heading", ""),
                        ch["chunk_index"],
                        ch["content"],
                        json.dumps(ch.get("image_refs", [])),
                        json.dumps(ch["embedding"]),
                        ch["chunk_strategy"],
                        now,
                    ),
                )
                conn.execute(
                    "INSERT INTO chunks_fts (chunk_id, title, heading, content) VALUES (?, ?, ?, ?)",
                    (ch["chunk_id"], ch["title"], ch.get("heading", ""), ch["content"]),
                )

    def deactivate_url(self, url: str) -> bool:
        """Deactivate a removed article and purge its FTS index entries."""
        now = utc_now_iso()
        with self.connect() as conn:
            row = conn.execute("SELECT article_id FROM articles WHERE url = ? AND is_active = 1", (url,)).fetchone()
            if not row:
                return False
            article_id = row["article_id"]
            conn.execute("UPDATE articles SET is_active = 0, updated_at = ? WHERE article_id = ?", (now, article_id))
            conn.execute("UPDATE article_images SET is_active = 0, updated_at = ? WHERE article_id = ?", (now, article_id))
            chunk_ids = [
                r["chunk_id"]
                for r in conn.execute("SELECT chunk_id FROM chunks WHERE article_id = ?", (article_id,)).fetchall()
            ]
            for cid in chunk_ids:
                conn.execute("DELETE FROM chunks_fts WHERE chunk_id = ?", (cid,))
            conn.execute("UPDATE chunks SET is_active = 0, updated_at = ? WHERE article_id = ?", (now, article_id))
            conn.execute(
                """
                INSERT INTO crawl_manifest (url, lastmod, content_hash, status, attempts, last_error, last_crawled_at)
                VALUES (?, '', '', 'removed', 0, '', ?)
                ON CONFLICT(url) DO UPDATE SET status='removed', last_crawled_at=excluded.last_crawled_at
                """,
                (url, now),
            )
        return True

    def get_stats(self) -> dict[str, Any]:
        with self.connect() as conn:
            active_articles = conn.execute("SELECT COUNT(*) FROM articles WHERE is_active = 1").fetchone()[0]
            active_chunks = conn.execute("SELECT COUNT(*) FROM chunks WHERE is_active = 1").fetchone()[0]
            active_images = conn.execute("SELECT COUNT(*) FROM article_images WHERE is_active = 1").fetchone()[0]
            open_escalations = conn.execute("SELECT COUNT(*) FROM escalations WHERE status = 'open'").fetchone()[0]
            last_job = conn.execute(
                "SELECT finished_at FROM ingestion_jobs ORDER BY started_at DESC LIMIT 1"
            ).fetchone()
            return {
                "active_articles": active_articles,
                "active_chunks": active_chunks,
                "active_images": active_images,
                "open_escalations": open_escalations,
                "last_sync_at": last_job["finished_at"] if last_job else None,
            }
