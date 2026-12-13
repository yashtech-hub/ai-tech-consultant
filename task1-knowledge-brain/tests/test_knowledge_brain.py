"""Unit and integration tests for Task 1: Knowledge Brain."""

from __future__ import annotations

import asyncio
import sys
import tempfile
import unittest
from pathlib import Path
from starlette.testclient import TestClient

TASK1_DIR = Path(__file__).resolve().parents[1]
if str(TASK1_DIR) not in sys.path:
    sys.path.insert(0, str(TASK1_DIR))

from app.config import Settings
from app.db import KnowledgeDB
from app.server import create_app
from ingestion.fixtures import BASE_FIXTURES, build_fixture_sitemap_xml
from ingestion.parser import parse_article_html
from ingestion.sitemap import SitemapEntry, diff_against_manifest, parse_sitemap_xml
from retrieval.chunker import chunk_article


class TestTask1KnowledgeBrain(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp.name) / "test_kb.db"
        self.settings = Settings(
            host="127.0.0.1",
            port=8001,
            db_path=self.db_path,
            anthropic_api_key="",
            llm_provider="mock",
            fast_model="claude-haiku-4-5-20251001",
            primary_model="claude-sonnet-4-5-20250929",
            kb_api_key="test-secret",
            sitemap_url="https://support.brilliantdirectories.com/support/sitemap.xml",
            crawl_concurrency=2,
            crawl_delay_seconds=0.0,
            crawl_max_retries=2,
            min_retrieval_score=0.22,
        )

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_sitemap_parse_dedup_and_diff(self) -> None:
        xml = build_fixture_sitemap_xml(BASE_FIXTURES[:3])
        # Inject duplicate URL to verify deduplication
        xml = xml.replace(
            "</urlset>",
            f"  <url><loc>{BASE_FIXTURES[0].url}</loc><lastmod>{BASE_FIXTURES[0].lastmod}</lastmod></url>\n</urlset>",
        )
        entries, children = parse_sitemap_xml(xml)
        self.assertEqual(len(entries), 3)
        self.assertEqual(children, [])

        manifest = {
            BASE_FIXTURES[0].url: {"lastmod": BASE_FIXTURES[0].lastmod, "status": "completed"},
            BASE_FIXTURES[1].url: {"lastmod": "2020-01-01", "status": "completed"},
            "https://support.brilliantdirectories.com/deleted-article": {"lastmod": "2026-01-01", "status": "completed"},
        }
        diff = diff_against_manifest(entries, manifest)
        self.assertEqual(len(diff.unchanged_entries), 1)
        self.assertEqual(len(diff.changed_entries), 1)
        self.assertEqual(len(diff.new_entries), 1)
        self.assertEqual(diff.removed_urls, ["https://support.brilliantdirectories.com/deleted-article"])

    def test_html_parser_strips_noise_and_preserves_tables_and_images(self) -> None:
        fp = BASE_FIXTURES[0]
        parsed = parse_article_html(fp.url, fp.html, fp.lastmod, fp.category, fp.folder)
        self.assertNotIn("Pricing", parsed.raw_text)  # nav stripped
        self.assertNotIn("Copyright", parsed.raw_text)  # footer stripped
        self.assertIn("280 px", parsed.raw_text)
        self.assertEqual(len(parsed.images), 1)
        self.assertIn("Uploading the Main Logo", parsed.images[0].surrounding_text)

        chunks = chunk_article(parsed, {}, strategy="heading_aware")
        self.assertGreaterEqual(len(chunks), 3)

    def test_api_query_screenshot_escalation_delta_and_rollback(self) -> None:
        app = create_app(self.settings, auto_seed=True)
        with TestClient(app) as client:
            health = client.get("/health").json()
            self.assertEqual(health["status"], "ok")
            self.assertEqual(health["active_articles"], len(BASE_FIXTURES))

            # 1. Grounded query hitting screenshot details
            q_logo = client.post(
                "/query",
                json={"question": "What is the Max Logo Width shown in Design Settings General tab?"},
            )
            self.assertEqual(q_logo.status_code, 200)
            data = q_logo.json()
            self.assertEqual(data["status"], "answered")
            self.assertIn("280", data["answer"])
            self.assertTrue(len(data["sources"][0]["images"]) >= 1)

            # 2. Unsupported query -> escalates cleanly
            q_unk = client.post(
                "/query",
                json={
                    "question": "Does Brilliant Directories have SAP S/4HANA warehouse barcode sync?",
                    "create_escalation_on_missing": True,
                },
            )
            self.assertEqual(q_unk.status_code, 200)
            unk = q_unk.json()
            self.assertEqual(unk["status"], "escalated")
            self.assertTrue(unk["needs_human"])
            esc_id = unk["escalation_id"]
            self.assertIsNotNone(esc_id)

            # 3. Resolve escalation -> flows back into retrieval
            res = client.post(
                f"/escalations/{esc_id}/resolve",
                json={
                    "answer": "SAP S/4HANA warehouse barcode sync is not native; use REST API v2 middleware.",
                    "approved_by": "lead-architect",
                    "scope_note": "SAP ERP integration",
                },
            )
            self.assertEqual(res.status_code, 200)
            q_after = client.post(
                "/query",
                json={"question": "Does Brilliant Directories have SAP S/4HANA warehouse barcode sync?"},
            ).json()
            self.assertEqual(q_after["status"], "answered")
            self.assertIn("REST API v2 middleware", q_after["answer"])

            # 4. Incremental delta sync updates logo article (280 -> 320), adds CSV export, removes last article
            delta = client.post(
                "/ingestion/run",
                json={"mode": "incremental", "source": "fixtures_delta", "max_pages": 25},
            ).json()
            self.assertGreaterEqual(delta["added"], 1)
            self.assertGreaterEqual(delta["updated"], 1)
            self.assertGreaterEqual(delta["removed"], 1)
            snap_id = delta["snapshot_id"]

            # Verify removed article no longer appears
            q_removed = client.post(
                "/query",
                json={"question": "What does Legacy Search Compatibility Toggle do?"},
            ).json()
            self.assertNotIn("12000010001-legacy-filter-note", [s["url"] for s in q_removed["sources"]])

            # Verify rollback restores pre-delta snapshot
            rb = client.post("/ingestion/rollback", json={"snapshot_id": snap_id})
            self.assertEqual(rb.status_code, 200)
            self.assertEqual(rb.json()["active_articles"], len(BASE_FIXTURES))


if __name__ == "__main__":
    unittest.main()
