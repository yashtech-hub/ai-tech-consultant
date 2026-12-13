"""CLI entrypoint for Task 1: Knowledge Brain."""

from __future__ import annotations

import sys
from pathlib import Path
import uvicorn

TASK1_DIR = Path(__file__).resolve().parents[1]
if str(TASK1_DIR) not in sys.path:
    sys.path.insert(0, str(TASK1_DIR))

from app.config import get_settings
from app.server import create_app


def main() -> None:
    cfg = get_settings()
    app = create_app(cfg, auto_seed=True)
    uvicorn.run(app, host=cfg.host, port=cfg.port, log_level="info")


if __name__ == "__main__":
    main()
