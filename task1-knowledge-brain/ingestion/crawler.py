"""Polite, resumable async crawler with rate limiting, retries, checkpointing, and failure isolation."""

from __future__ import annotations

import asyncio
import uuid
from datetime import datetime, timezone
from typing import Any
import httpx

from app.config import Settings
from app.db import KnowledgeDB, utc_now_iso
from ingestion.fixtures import (
    BASE_FIXTURES,
    DELTA_FIXTURES_MODIFIED_AND_ADDED,
    FixturePage,
    build_fixture_sitemap_xml,
)
from ingestion.parser import parse_article_html
from ingestion.sitemap import (
    SitemapEntry,
    diff_against_manifest,
    fetch_sitemap_entries,
    parse_sitemap_xml,
)
from multimodal.vision import analyze_image
from retrieval.chunker import chunk_article


class PoliteCrawler:
    """Crawls sitemap entries politely with checkpointing and idempotent DB updates."""

    def __init__(self, db: KnowledgeDB, settings: Settings) -> None:
        self.db = db
        self.settings = settings

    def _load_manifest(self) -> dict[str, dict[str, str]]:
        with self.db.connect() as conn:
            rows = conn.execute("SELECT * FROM crawl_manifest").fetchall()
            return {
                r["url"]: {
                    "lastmod": r["lastmod"],
                    "content_hash": r["content_hash"],
                    "status": r["status"],
                }
                for r in rows
            }

    def _record_manifest(
        self, url: str, lastmod: str, content_hash: str, status: str, attempts: int, error: str = ""
    ) -> None:
        with self.db.connect() as conn:
            conn.execute(
                """
                INSERT INTO crawl_manifest (url, lastmod, content_hash, status, attempts, last_error, last_crawled_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(url) DO UPDATE SET
                    lastmod=excluded.lastmod,
                    content_hash=excluded.content_hash,
                    status=excluded.status,
                    attempts=excluded.attempts,
                    last_error=excluded.last_error,
                    last_crawled_at=excluded.last_crawled_at
                """,
                (url, lastmod, content_hash, status, attempts, error[:500], utc_now_iso()),
            )

    async def _fetch_html_with_retry(
        self, client: httpx.AsyncClient, url: str
    ) -> tuple[str, int]:
        """Fetch HTML with exponential backoff; do not retry permanent 4xx errors."""
        attempts = 0
        last_exc: Exception | None = None
        for attempt in range(1, self.settings.crawl_max_retries + 1):
            attempts = attempt
            try:
                resp = await client.get(url)
                if resp.status_code in {400, 401, 403, 404, 410}:
                    resp.raise_for_status()
                if resp.status_code == 429 or resp.status_code >= 500:
                    raise httpx.HTTPStatusError(
                        f"Transient HTTP {resp.status_code}",
                        request=resp.request,
                        response=resp,
                    )
                resp.raise_for_status()
                return resp.text, attempts
            except httpx.HTTPStatusError as exc:
                last_exc = exc
                if exc.response.status_code in {400, 401, 403, 404, 410}:
                    break
            except (httpx.TimeoutException, httpx.NetworkError) as exc:
                last_exc = exc
            await asyncio.sleep(min(4.0, 0.4 * (2 ** (attempt - 1))))
        assert last_exc is not None
        raise last_exc

    async def run_ingestion(
        self,
        mode: str = "incremental",
        source: str = "fixtures",
        max_pages: int = 25,
        chunk_strategy: str = "heading_aware",
    ) -> dict[str, Any]:
        """Execute an ingestion run and return added/updated/removed/unchanged/failed metrics."""
        job_id = f"job-{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}-{uuid.uuid4().hex[:6]}"
        snapshot_id = f"snap-{uuid.uuid4().hex[:10]}"
        started_at = utc_now_iso()

        # Save snapshot before mutating so rollback is always possible
        self.db.create_snapshot(snapshot_id)

        with self.db.connect() as conn:
            conn.execute(
                """
                INSERT INTO ingestion_jobs (job_id, mode, source, status, snapshot_id, started_at)
                VALUES (?, ?, ?, 'running', ?, ?)
                """,
                (job_id, mode, source, snapshot_id, started_at),
            )

        fixture_map: dict[str, FixturePage] = {}
        if source == "fixtures":
            pages = BASE_FIXTURES[:max_pages]
            fixture_map = {p.url: p for p in pages}
            entries, _ = parse_sitemap_xml(build_fixture_sitemap_xml(pages))
        elif source == "fixtures_delta":
            # Keep first 10 base fixtures, update 1, add 1, and drop the last base fixture to prove deletion!
            kept = BASE_FIXTURES[:10]
            merged = {p.url: p for p in kept}
            for delta in DELTA_FIXTURES_MODIFIED_AND_ADDED:
                merged[delta.url] = delta
            pages = list(merged.values())[:max_pages]
            fixture_map = {p.url: p for p in pages}
            entries, _ = parse_sitemap_xml(build_fixture_sitemap_xml(pages))
        else:
            entries = await fetch_sitemap_entries(self.settings.sitemap_url, max_pages=max_pages)

        manifest = {} if mode == "full" else self._load_manifest()
        diff = diff_against_manifest(entries, manifest)

        to_process: list[tuple[SitemapEntry, bool]] = (
            [(e, True) for e in diff.new_entries] + [(e, False) for e in diff.changed_entries]
        )

        added = 0
        updated = 0
        unchanged = len(diff.unchanged_entries)
        removed = 0
        failed = 0
        errors: list[str] = []

        # Deactivate removed pages when running incremental sync against full sitemap
        for r_url in diff.removed_urls:
            if self.db.deactivate_url(r_url):
                removed += 1

        semaphore = asyncio.Semaphore(max(1, self.settings.crawl_concurrency))
        headers = {"User-Agent": "AI-Tech-Consultant-KnowledgeBrain/1.0 (+polite-crawler)"}

        async with httpx.AsyncClient(timeout=20.0, headers=headers, follow_redirects=True) as client:
            async def process_one(entry: SitemapEntry, is_new: bool) -> None:
                nonlocal added, updated, unchanged, failed
                async with semaphore:
                    try:
                        if source in {"fixtures", "fixtures_delta"}:
                            fp = fixture_map[entry.url]
                            raw_html = fp.html
                            attempts = 1
                            default_cat, default_folder = fp.category, fp.folder
                        else:
                            raw_html, attempts = await self._fetch_html_with_retry(client, entry.url)
                            default_cat, default_folder = "", ""
                            if self.settings.crawl_delay_seconds > 0:
                                await asyncio.sleep(self.settings.crawl_delay_seconds)

                        parsed = parse_article_html(
                            url=entry.url,
                            raw_html=raw_html,
                            lastmod=entry.lastmod,
                            default_category=default_cat,
                            default_folder=default_folder,
                        )

                        prev = manifest.get(entry.url)
                        if (
                            mode == "incremental"
                            and prev is not None
                            and prev.get("content_hash") == parsed.content_hash
                            and prev.get("status") == "completed"
                        ):
                            self._record_manifest(
                                entry.url, entry.lastmod, parsed.content_hash, "completed", attempts
                            )
                            unchanged += 1
                            return

                        # Analyze screenshots
                        image_rows: list[dict[str, Any]] = []
                        image_desc_map: dict[str, dict[str, Any]] = {}
                        for img in parsed.images:
                            v_res = await analyze_image(
                                image=img,
                                article_title=parsed.title,
                                anthropic_api_key=self.settings.anthropic_api_key,
                                model=self.settings.fast_model,
                                llm_provider=self.settings.llm_provider,
                            )
                            img_dict = {
                                "image_id": img.image_id,
                                "url": img.url,
                                "alt_text": img.alt_text,
                                "surrounding_text": img.surrounding_text,
                                "vision_description": v_res.description,
                                "description": v_res.description,
                                "uncertainty_note": v_res.uncertainty_note,
                            }
                            image_rows.append(img_dict)
                            image_desc_map[img.image_id] = img_dict

                        chunks = chunk_article(
                            parsed,
                            image_descriptions=image_desc_map,
                            strategy=chunk_strategy,
                        )
                        article_dict = {
                            "article_id": parsed.article_id,
                            "url": parsed.url,
                            "title": parsed.title,
                            "category": parsed.category,
                            "folder": parsed.folder,
                            "lastmod": parsed.lastmod,
                            "content_hash": parsed.content_hash,
                            "raw_text": parsed.raw_text,
                            "sections": [
                                {"heading": s.heading, "text": s.text} for s in parsed.sections
                            ],
                        }
                        self.db.upsert_article_with_chunks(article_dict, image_rows, chunks)
                        self._record_manifest(
                            entry.url, entry.lastmod, parsed.content_hash, "completed", attempts
                        )
                        if is_new:
                            added += 1
                        else:
                            updated += 1
                    except Exception as exc:
                        failed += 1
                        err_msg = f"{entry.url}: {type(exc).__name__}: {exc}"
                        errors.append(err_msg)
                        self._record_manifest(
                            entry.url, entry.lastmod, "", "failed", self.settings.crawl_max_retries, err_msg
                        )

            await asyncio.gather(*(process_one(e, is_new) for e, is_new in to_process))

        finished_at = utc_now_iso()
        status = "completed" if failed == 0 else "completed_with_errors"
        with self.db.connect() as conn:
            conn.execute(
                """
                UPDATE ingestion_jobs
                SET status=?, added=?, updated=?, removed=?, unchanged=?, failed=?, finished_at=?, details_json=?
                WHERE job_id=?
                """,
                (
                    status,
                    added,
                    updated,
                    removed,
                    unchanged,
                    failed,
                    finished_at,
                    __import__("json").dumps({"errors": errors}),
                    job_id,
                ),
            )

        return {
            "job_id": job_id,
            "status": status,
            "source": source,
            "mode": mode,
            "added": added,
            "updated": updated,
            "removed": removed,
            "unchanged": unchanged,
            "failed": failed,
            "snapshot_id": snapshot_id,
            "errors": errors,
        }
