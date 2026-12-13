"""Evaluation runner for Task 3: runs 22 cases against Meeting A, B, and C using live Task 1 HTTP server."""

from __future__ import annotations

import argparse
import asyncio
import csv
import json
import os
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path
import httpx

TASK3_DIR = Path(__file__).resolve().parents[1]
TASK1_DIR = TASK3_DIR.parent / "task1-knowledge-brain"
if str(TASK3_DIR) not in sys.path:
    sys.path.insert(0, str(TASK3_DIR))

from app.config import ScopeSettings, get_settings
from app.db import ScopeDB
from app.pipeline import MeetingScopePipeline
from app.schemas import ProcessTranscriptRequest


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def start_task1_server(db_path: Path, port: int) -> subprocess.Popen:
    env = os.environ.copy()
    env["KB_PORT"] = str(port)
    env["KB_DB_PATH"] = str(db_path)
    env["LLM_PROVIDER"] = "mock"
    env["KB_API_KEY"] = ""
    proc = subprocess.Popen(
        [sys.executable, str(TASK1_DIR / "app" / "main.py")],
        cwd=str(TASK1_DIR),
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    for _ in range(60):
        try:
            r = httpx.get(f"http://127.0.0.1:{port}/health", timeout=1.0)
            if r.status_code == 200 and r.json().get("active_articles", 0) > 0:
                return proc
        except Exception:
            pass
        time.sleep(0.2)
    proc.terminate()
    raise RuntimeError("Task 1 Knowledge Brain failed to start for Task 3 eval")


async def evaluate(live: bool = False) -> list[dict]:
    tmp = tempfile.TemporaryDirectory()
    kb_port = _free_port()
    kb_server = start_task1_server(Path(tmp.name) / "eval_kb.db", kb_port)

    base_cfg = get_settings()
    cfg = ScopeSettings(
        host=base_cfg.host,
        port=base_cfg.port,
        db_path=Path(tmp.name) / "eval_scope.db",
        kb_api_url=f"http://127.0.0.1:{kb_port}",
        kb_api_key="",
        anthropic_api_key=base_cfg.anthropic_api_key if live else "",
        llm_provider="anthropic" if (live and base_cfg.anthropic_api_key) else "mock",
        fast_model=base_cfg.fast_model,
        primary_model=base_cfg.primary_model,
        hourly_rate=100.0,
        currency="USD",
        tax_rate=0.0,
    )

    db = ScopeDB(cfg.db_path)
    pipeline = MeetingScopePipeline(db, cfg)

    tr_dir = TASK3_DIR / "transcripts"
    text_a = (tr_dir / "meeting_a_website_search.txt").read_text(encoding="utf-8")
    text_b = (tr_dir / "meeting_b_ecommerce_checkout.txt").read_text(encoding="utf-8")
    text_c = (tr_dir / "meeting_c_followup_scope_change.txt").read_text(encoding="utf-8")

    # Run Meeting A, approve baseline, then run Meeting B and Meeting C
    ver_a = await pipeline.process_transcript(
        ProcessTranscriptRequest(
            project_id="proj-a",
            project_name="Trades Search",
            meeting_label="Meeting A",
            meeting_date="2026-12-09",
            transcript_text=text_a,
            is_followup=False,
        )
    )
    blocked_ok, _ = db.mark_sent("proj-a", ver_a["version"])
    db.approve_version("proj-a", ver_a["version"], reviewer="lead-reviewer", notes="Baseline approved")
    sent_ok, _ = db.mark_sent("proj-a", ver_a["version"])

    ver_b = await pipeline.process_transcript(
        ProcessTranscriptRequest(
            project_id="proj-b",
            project_name="Artisan Checkout",
            meeting_label="Meeting B",
            meeting_date="2026-12-10",
            transcript_text=text_b,
            is_followup=False,
        )
    )
    ver_c = await pipeline.process_transcript(
        ProcessTranscriptRequest(
            project_id="proj-a",
            project_name="Trades Search",
            meeting_label="Meeting C",
            meeting_date="2026-12-12",
            transcript_text=text_c,
            is_followup=True,
        )
    )

    versions = {"Meeting A": ver_a, "Meeting B": ver_b, "Meeting C": ver_c}
    cases = json.loads((TASK3_DIR / "evaluation" / "eval_cases.json").read_text(encoding="utf-8"))

    rows: list[dict] = []
    for case in cases:
        v = versions[case["meeting"]]
        reqs = {r["req_id"]: r for r in v["analysis"]["requirements"]}
        chk = case["check"]
        tgt = case["target"]
        exp = case["expected"]
        passed = False
        actual = ""

        if chk == "req_present":
            r = reqs.get(tgt)
            actual = r["feasibility"] if r else "MISSING"
            passed = actual == exp
        elif chk == "has_citations":
            r = reqs.get(tgt)
            cites = r["kb_citations"] if r else []
            actual = ",".join(cites)
            passed = any(exp in c for c in cites)
        elif chk == "estimate_bounds":
            est = v["estimation"]
            actual = f"{est['total_low_hours']}/{est['total_likely_hours']}/{est['total_high_hours']}"
            passed = 0 < est["total_low_hours"] <= est["total_likely_hours"] <= est["total_high_hours"]
        elif chk == "has_open_question":
            qs = " | ".join(v["scope"]["open_questions_and_risks"]).lower()
            actual = "found" if exp.lower() in qs else "missing"
            passed = exp.lower() in qs
        elif chk == "block_unapproved_send":
            actual = "blocked" if not blocked_ok else "allowed"
            passed = not blocked_ok
        elif chk == "allow_approved_send":
            actual = "sent" if sent_ok else "blocked"
            passed = sent_ok
        elif chk == "diff_type":
            changes = {c["req_id"]: c["change_type"] for c in (v["diff"]["changes"] if v["diff"] else [])}
            actual = changes.get(tgt, "NONE")
            passed = actual == exp
        elif chk == "in_exclusions":
            ex = " | ".join(v["scope"]["explicit_exclusions"])
            actual = "excluded" if tgt in ex else "not_excluded"
            passed = tgt in ex

        rows.append(
            {
                "task": "scope",
                "case_id": case["case_id"],
                "category": case["category"],
                "model": v["model_used"],
                "expected": exp,
                "actual": actual,
                "latency_ms": v["latency_ms"],
                "cost_usd": v["cost_usd"],
                "passed": passed,
                "failure_reason": "" if passed else f"Expected {exp}, got {actual}",
            }
        )

    out_csv = TASK3_DIR / "evaluation" / "eval_results.csv"
    with out_csv.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)

    kb_server.terminate()
    kb_server.wait(timeout=5)
    try:
        tmp.cleanup()
    except OSError:
        pass
    return rows


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--live", action="store_true")
    args = parser.parse_args()
    rows = asyncio.run(evaluate(live=args.live))
    passed = sum(1 for r in rows if r["passed"])
    print(f"Task 3 Eval (live={args.live}): {passed}/{len(rows)} passed")


if __name__ == "__main__":
    main()
