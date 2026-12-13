"""End-to-end integration tests for Task 3 calling a live Task 1 Knowledge Brain instance."""

from __future__ import annotations

import os
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
import httpx
from starlette.testclient import TestClient

TASK3_DIR = Path(__file__).resolve().parents[1]
TASK1_DIR = TASK3_DIR.parent / "task1-knowledge-brain"
if str(TASK3_DIR) not in sys.path:
    sys.path.insert(0, str(TASK3_DIR))

from app.config import ScopeSettings
from app.server import create_app


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


class TestTask3MeetingToScope(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.tmp = tempfile.TemporaryDirectory()
        cls.kb_port = _free_port()
        env = os.environ.copy()
        env["KB_PORT"] = str(cls.kb_port)
        env["KB_DB_PATH"] = str(Path(cls.tmp.name) / "kb_test.db")
        env["LLM_PROVIDER"] = "mock"
        env["KB_API_KEY"] = ""
        cls.kb_proc = subprocess.Popen(
            [sys.executable, str(TASK1_DIR / "app" / "main.py")],
            cwd=str(TASK1_DIR),
            env=env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        for _ in range(60):
            try:
                r = httpx.get(f"http://127.0.0.1:{cls.kb_port}/health", timeout=1.0)
                if r.status_code == 200 and r.json().get("active_articles", 0) > 0:
                    return
            except Exception:
                pass
            time.sleep(0.2)
        cls.kb_proc.terminate()
        raise RuntimeError("Task 1 Knowledge Brain failed to start")

    @classmethod
    def tearDownClass(cls) -> None:
        cls.kb_proc.terminate()
        cls.kb_proc.wait(timeout=5)
        try:
            cls.tmp.cleanup()
        except OSError:
            pass

    def test_three_transcripts_feasibility_diff_and_human_approval_gate(self) -> None:
        cfg = ScopeSettings(
            host="127.0.0.1",
            port=8003,
            db_path=Path(self.tmp.name) / "scope_test.db",
            kb_api_url=f"http://127.0.0.1:{self.kb_port}",
            kb_api_key="",
            anthropic_api_key="",
            llm_provider="mock",
            fast_model="claude-haiku-4-5-20251001",
            primary_model="claude-sonnet-4-5-20250929",
            hourly_rate=100.0,
            currency="USD",
            tax_rate=0.0,
        )
        app = create_app(cfg)
        tr_dir = TASK3_DIR / "transcripts"
        text_a = (tr_dir / "meeting_a_website_search.txt").read_text(encoding="utf-8")
        text_b = (tr_dir / "meeting_b_ecommerce_checkout.txt").read_text(encoding="utf-8")
        text_c = (tr_dir / "meeting_c_followup_scope_change.txt").read_text(encoding="utf-8")

        with TestClient(app) as client:
            # Process Meeting A
            r_a = client.post(
                "/projects/process",
                json={
                    "project_id": "proj-1",
                    "project_name": "Trades Search",
                    "meeting_label": "Meeting A",
                    "transcript_text": text_a,
                    "is_followup": False,
                },
            )
            self.assertEqual(r_a.status_code, 201)
            va = r_a.json()
            self.assertGreaterEqual(va["analysis"]["chunk_count"], 2)
            reqs_a = {r["req_id"]: r for r in va["analysis"]["requirements"]}
            self.assertEqual(reqs_a["REQ-001"]["feasibility"], "existing_configuration")
            self.assertEqual(reqs_a["REQ-004"]["feasibility"], "custom_development")

            # Must block sending unapproved proposal
            r_send_blocked = client.post(f"/projects/proj-1/versions/{va['version']}/send")
            self.assertEqual(r_send_blocked.status_code, 409)

            # Approve baseline
            r_app = client.post(
                f"/projects/proj-1/versions/{va['version']}/approve",
                json={"reviewer": "architect", "notes": "Approved baseline"},
            )
            self.assertEqual(r_app.status_code, 200)
            self.assertEqual(r_app.json()["status"], "approved")

            # Process Meeting B independently
            r_b = client.post(
                "/projects/process",
                json={
                    "project_id": "proj-2",
                    "project_name": "Artisan Checkout",
                    "meeting_label": "Meeting B",
                    "transcript_text": text_b,
                    "is_followup": False,
                },
            )
            self.assertEqual(r_b.status_code, 201)
            reqs_b = {r["req_id"]: r for r in r_b.json()["analysis"]["requirements"]}
            self.assertEqual(reqs_b["REQ-006"]["feasibility"], "existing_configuration")
            self.assertEqual(reqs_b["REQ-007"]["feasibility"], "custom_development")

            # Process Meeting C follow-up against approved Meeting A baseline
            r_c = client.post(
                "/projects/process",
                json={
                    "project_id": "proj-1",
                    "project_name": "Trades Search",
                    "meeting_label": "Meeting C",
                    "transcript_text": text_c,
                    "is_followup": True,
                },
            )
            self.assertEqual(r_c.status_code, 201)
            vc = r_c.json()
            diff_map = {c["req_id"]: c["change_type"] for c in vc["diff"]["changes"]}
            self.assertEqual(diff_map["REQ-005"], "removed")
            self.assertEqual(diff_map["REQ-003"], "modified")
            self.assertEqual(diff_map["REQ-011"], "added")
            self.assertEqual(diff_map["REQ-012"], "potentially_out_of_scope")


if __name__ == "__main__":
    unittest.main()
