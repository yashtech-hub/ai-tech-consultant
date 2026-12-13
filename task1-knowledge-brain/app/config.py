"""Configuration for Task 1: Knowledge Brain."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


def load_dotenv(env_path: Path) -> None:
    """Load simple KEY=VALUE pairs from a .env file without overriding set env vars."""
    if not env_path.exists():
        return
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


ROOT_DIR = Path(__file__).resolve().parents[2]
TASK1_DIR = Path(__file__).resolve().parents[1]
load_dotenv(ROOT_DIR / ".env")

# USD per 1M tokens (input, output)
MODEL_PRICING_PER_1M: dict[str, tuple[float, float]] = {
    "claude-haiku-4-5-20251001": (1.00, 5.00),
    "claude-sonnet-4-5-20250929": (3.00, 15.00),
    "claude-3-5-haiku-20241022": (0.80, 4.00),
    "claude-3-7-sonnet-20250219": (3.00, 15.00),
    "mock-claude-grounded": (0.0, 0.0),
}


@dataclass(frozen=True)
class Settings:
    host: str
    port: int
    db_path: Path
    anthropic_api_key: str
    llm_provider: str
    fast_model: str
    primary_model: str
    kb_api_key: str
    sitemap_url: str
    crawl_concurrency: int
    crawl_delay_seconds: float
    crawl_max_retries: int
    min_retrieval_score: float


def get_settings() -> Settings:
    """Build settings from environment variables."""
    api_key = os.getenv("ANTHROPIC_API_KEY", "").strip()
    requested_provider = os.getenv("LLM_PROVIDER", "auto").strip().lower()
    if requested_provider == "auto":
        provider = "anthropic" if api_key else "mock"
    else:
        provider = requested_provider

    data_dir = ROOT_DIR / "data"
    data_dir.mkdir(parents=True, exist_ok=True)

    return Settings(
        host=os.getenv("KB_HOST", "127.0.0.1"),
        port=int(os.getenv("KB_PORT", "8001")),
        db_path=Path(os.getenv("KB_DB_PATH", str(data_dir / "knowledge_brain.db"))),
        anthropic_api_key=api_key,
        llm_provider=provider,
        fast_model=os.getenv("CLAUDE_FAST_MODEL", "claude-haiku-4-5-20251001"),
        primary_model=os.getenv("CLAUDE_PRIMARY_MODEL", "claude-sonnet-4-5-20250929"),
        kb_api_key=os.getenv("KB_API_KEY", ""),
        sitemap_url=os.getenv(
            "SITEMAP_URL", "https://support.brilliantdirectories.com/support/sitemap.xml"
        ),
        crawl_concurrency=int(os.getenv("CRAWL_CONCURRENCY", "2")),
        crawl_delay_seconds=float(os.getenv("CRAWL_DELAY_SECONDS", "0.6")),
        crawl_max_retries=int(os.getenv("CRAWL_MAX_RETRIES", "3")),
        min_retrieval_score=float(os.getenv("KB_MIN_RETRIEVAL_SCORE", "0.22")),
    )


def estimate_cost_usd(model: str, input_tokens: int, output_tokens: int) -> float:
    """Compute exact estimated USD cost from token counts."""
    in_price, out_price = MODEL_PRICING_PER_1M.get(model, (3.00, 15.00))
    return round((input_tokens * in_price + output_tokens * out_price) / 1_000_000, 6)
