"""Anthropic Claude client for Task 3 agents with retries, cost accounting, and deterministic fallback."""

from __future__ import annotations

import asyncio
import json
import re
import time
from dataclasses import dataclass
from typing import Any
import httpx
from app.config import ScopeSettings, estimate_cost_usd


@dataclass(frozen=True)
class ScopeLLMResponse:
    data: dict[str, Any]
    model_used: str
    cost_usd: float
    latency_ms: int


class ScopeClaudeClient:
    def __init__(self, settings: ScopeSettings) -> None:
        self.settings = settings

    async def ask_json(
        self,
        system_prompt: str,
        user_prompt: str,
        model_override: str | None = None,
        max_tokens: int = 1200,
    ) -> ScopeLLMResponse | None:
        """Call Claude when live key is configured; return None in mock mode so caller uses deterministic rules."""
        if self.settings.llm_provider == "mock" or not self.settings.anthropic_api_key:
            return None

        target_model = model_override or self.settings.primary_model
        t0 = time.perf_counter()
        last_err: Exception | None = None

        async with httpx.AsyncClient(timeout=35.0) as client:
            for attempt in range(1, 4):
                try:
                    resp = await client.post(
                        "https://api.anthropic.com/v1/messages",
                        headers={
                            "x-api-key": self.settings.anthropic_api_key,
                            "anthropic-version": "2023-06-01",
                            "content-type": "application/json",
                        },
                        json={
                            "model": target_model,
                            "max_tokens": max_tokens,
                            "temperature": 0.1,
                            "system": system_prompt,
                            "messages": [{"role": "user", "content": user_prompt}],
                        },
                    )
                    if resp.status_code in {429, 500, 502, 503, 529}:
                        raise RuntimeError(f"Transient HTTP {resp.status_code}")
                    resp.raise_for_status()
                    body = resp.json()
                    text = "".join(
                        b.get("text", "") for b in body.get("content", []) if b.get("type") == "text"
                    )
                    match = re.search(r"\{[\s\S]*\}", text)
                    if not match:
                        raise ValueError("No JSON object in Claude output")
                    parsed = json.loads(match.group(0))
                    usage = body.get("usage", {})
                    in_t = int(usage.get("input_tokens", 0))
                    out_t = int(usage.get("output_tokens", 0))
                    return ScopeLLMResponse(
                        data=parsed,
                        model_used=target_model,
                        cost_usd=estimate_cost_usd(target_model, in_t, out_t),
                        latency_ms=int((time.perf_counter() - t0) * 1000),
                    )
                except Exception as exc:
                    last_err = exc
                    await asyncio.sleep(0.5 * (2 ** (attempt - 1)))

        raise RuntimeError(f"Scope Claude call failed: {last_err}")
