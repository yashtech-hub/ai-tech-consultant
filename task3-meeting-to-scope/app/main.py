"""CLI entrypoint for Task 3: Meeting to Scope of Work."""

from __future__ import annotations

import sys
from pathlib import Path
import uvicorn

TASK3_DIR = Path(__file__).resolve().parents[1]
if str(TASK3_DIR) not in sys.path:
    sys.path.insert(0, str(TASK3_DIR))

from app.config import get_settings
from app.server import create_app


def main() -> None:
    cfg = get_settings()
    app = create_app(cfg)
    uvicorn.run(app, host=cfg.host, port=cfg.port, log_level="info")


if __name__ == "__main__":
    main()
