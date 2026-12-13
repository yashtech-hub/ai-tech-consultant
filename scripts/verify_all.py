"""Unified test and evaluation runner across Task 1, Task 2, and Task 3."""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]


def run_cmd(cmd: list[str], cwd: Path) -> None:
    print(f"\n>>> Running ({cwd.name}): {' '.join(cmd)}")
    res = subprocess.run(cmd, cwd=str(cwd))
    if res.returncode != 0:
        raise SystemExit(res.returncode)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--live", action="store_true", help="Include live Anthropic model comparison if ANTHROPIC_API_KEY is set")
    args = parser.parse_args()

    # 1. Unit & integration tests
    run_cmd([sys.executable, "tests/test_knowledge_brain.py"], ROOT_DIR / "task1-knowledge-brain")
    run_cmd(["node", "--test", "tests/inbox_agent.test.ts"], ROOT_DIR / "task2-inbox-agent")
    run_cmd([sys.executable, "tests/test_meeting_scope.py"], ROOT_DIR / "task3-meeting-to-scope")

    # 2. Evaluations
    live_flag = ["--live"] if args.live else []
    run_cmd([sys.executable, "evaluation/run_eval.py", "--mode", "hybrid_rerank", *live_flag], ROOT_DIR / "task1-knowledge-brain")
    run_cmd(["node", "evaluation/run_eval.ts", *live_flag], ROOT_DIR / "task2-inbox-agent")
    run_cmd([sys.executable, "evaluation/run_eval.py", *live_flag], ROOT_DIR / "task3-meeting-to-scope")

    print("\nAll unit tests, integration tests, and evaluations completed successfully.")


if __name__ == "__main__":
    main()
