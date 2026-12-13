"""Configuration for Task 3: Meeting to Scope of Work."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


def load_dotenv(env_path: Path) -> None:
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
TASK3_DIR = Path(__file__).resolve().parents[1]
load_dotenv(ROOT_DIR / ".env")

MODEL_PRICING_PER_1M: dict[str, tuple[float, float]] = {
    "claude-haiku-4-5-20251001": (1.00, 5.00),
    "claude-sonnet-4-5-20250929": (3.00, 15.00),
    "mock-claude-scope": (0.0, 0.0),
}


@dataclass(frozen=True)
class ScopeSettings:
    host: str
    port: int
    db_path: Path
    kb_api_url: str
    kb_api_key: str
    anthropic_api_key: str
    llm_provider: str
    fast_model: str
    primary_model: str
    hourly_rate: float
    currency: str
    tax_rate: float


def get_settings() -> ScopeSettings:
    api_key = os.getenv("ANTHROPIC_API_KEY", "").strip()
    req_provider = os.getenv("LLM_PROVIDER", "auto").strip().lower()
    provider = "anthropic" if (req_provider == "auto" and api_key) or req_provider == "anthropic" else "mock"

    data_dir = ROOT_DIR / "data"
    data_dir.mkdir(parents=True, exist_ok=True)

    return ScopeSettings(
        host=os.getenv("SCOPE_HOST", "127.0.0.1"),
        port=int(os.getenv("SCOPE_PORT", "8003")),
        db_path=Path(os.getenv("SCOPE_DB_PATH", str(data_dir / "meeting_scope.db"))),
        kb_api_url=os.getenv("KB_API_URL", "http://127.0.0.1:8001").rstrip("/"),
        kb_api_key=os.getenv("KB_API_KEY", ""),
        anthropic_api_key=api_key,
        llm_provider=provider,
        fast_model=os.getenv("CLAUDE_FAST_MODEL", "claude-haiku-4-5-20251001"),
        primary_model=os.getenv("CLAUDE_PRIMARY_MODEL", "claude-sonnet-4-5-20250929"),
        hourly_rate=float(os.getenv("HOURLY_RATE", "100")),
        currency=os.getenv("CURRENCY", "USD"),
        tax_rate=float(os.getenv("TAX_RATE", "0.0")),
    )


def estimate_cost_usd(model: str, input_tokens: int, output_tokens: int) -> float:
    in_p, out_p = MODEL_PRICING_PER_1M.get(model, (3.00, 15.00))
    return round((input_tokens * in_p + output_tokens * out_p) / 1_000_000, 6)
