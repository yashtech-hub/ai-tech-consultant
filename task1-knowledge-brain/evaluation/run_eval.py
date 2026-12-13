"""Evaluation runner for Task 1: compares retrieval modes and Claude models across 25 cases."""

from __future__ import annotations

import argparse
import asyncio
import csv
import json
import sys
from pathlib import Path

TASK1_DIR = Path(__file__).resolve().parents[1]
if str(TASK1_DIR) not in sys.path:
    sys.path.insert(0, str(TASK1_DIR))

from app.claude_client import ClaudeClient
from app.config import get_settings
from app.db import KnowledgeDB
from app.escalations import EscalationService
from app.rag import RAGPipeline
from app.schemas import QueryRequest
from ingestion.crawler import PoliteCrawler
from retrieval.store import RetrievalStore


async def evaluate(live: bool = False, retrieval_mode: str = "hybrid_rerank") -> list[dict]:
    cfg = get_settings()
    if not live:
        # Force deterministic local eval mode unless --live is requested
        object.__setattr__(cfg, "llm_provider", "mock")

    eval_db_path = TASK1_DIR / "evaluation" / "tmp_eval.db"
    if eval_db_path.exists():
        eval_db_path.unlink()

    db = KnowledgeDB(eval_db_path)
    crawler = PoliteCrawler(db, cfg)
    await crawler.run_ingestion(mode="full", source="fixtures", max_pages=25)

    store = RetrievalStore(db)
    claude = ClaudeClient(cfg)
    esc = EscalationService(db)
    rag = RAGPipeline(db, cfg, store, claude, esc)

    cases = json.loads((TASK1_DIR / "evaluation" / "eval_cases.json").read_text(encoding="utf-8"))
    models = [cfg.fast_model, cfg.primary_model] if live and cfg.anthropic_api_key else ["mock-claude-grounded"]

    rows: list[dict] = []
    for model_name in models:
        for case in cases:
            req = QueryRequest(
                question=case["question"],
                retrieval_mode=retrieval_mode,
                model=model_name if live else None,
                caller="eval-runner",
            )
            resp = await rag.answer_question(req)

            cited_urls = [s.url for s in resp.sources]
            retrieval_hit = True
            if case["expected_url_substring"]:
                retrieval_hit = any(case["expected_url_substring"] in u for u in cited_urls)

            answer_lower = resp.answer.lower()
            terms_ok = all(t.lower() in answer_lower for t in case["expected_terms"])
            behavior_ok = (resp.status == "answered") == bool(case["should_answer"])
            passed = bool(behavior_ok and retrieval_hit and terms_ok)

            failure_reason = ""
            if not behavior_ok:
                failure_reason = f"Expected should_answer={case['should_answer']}, got status={resp.status}"
            elif not retrieval_hit:
                failure_reason = f"Expected URL matching '{case['expected_url_substring']}' not in citations"
            elif not terms_ok:
                missing = [t for t in case["expected_terms"] if t.lower() not in answer_lower]
                failure_reason = f"Missing expected facts: {missing}"

            rows.append(
                {
                    "task": "knowledge",
                    "case_id": case["case_id"],
                    "category": case["category"],
                    "model": resp.model_used,
                    "retrieval_mode": retrieval_mode,
                    "expected_answerable": case["should_answer"],
                    "actual_status": resp.status,
                    "retrieval_hit": retrieval_hit,
                    "latency_ms": resp.latency_ms,
                    "cost_usd": resp.cost_usd,
                    "passed": passed,
                    "failure_reason": failure_reason,
                }
            )

    out_csv = TASK1_DIR / "evaluation" / "eval_results.csv"
    with out_csv.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)

    if eval_db_path.exists():
        try:
            eval_db_path.unlink()
        except OSError:
            pass
    return rows


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--live", action="store_true", help="Run against live Anthropic API")
    parser.add_argument("--mode", default="hybrid_rerank", choices=["vector", "keyword", "hybrid", "hybrid_rerank"])
    args = parser.parse_args()

    rows = asyncio.run(evaluate(live=args.live, retrieval_mode=args.mode))
    passed = sum(1 for r in rows if r["passed"])
    avg_lat = round(sum(r["latency_ms"] for r in rows) / max(1, len(rows)), 1)
    total_cost = round(sum(r["cost_usd"] for r in rows), 6)
    print(f"Task 1 Eval ({args.mode}, live={args.live}): {passed}/{len(rows)} passed | avg_latency={avg_lat}ms | cost=${total_cost}")


if __name__ == "__main__":
    main()
