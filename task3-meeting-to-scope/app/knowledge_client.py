"""HTTP client calling Task 1 Knowledge Brain API (no duplicated RAG logic)."""

from __future__ import annotations

import asyncio
from typing import Any
import httpx
from app.config import ScopeSettings


class KnowledgeBrainUnavailable(RuntimeError):
    pass


class KnowledgeClient:
    def __init__(self, settings: ScopeSettings, timeout_s: float = 8.0) -> None:
        self.base_url = settings.kb_api_url
        self.api_key = settings.kb_api_key
        self.timeout_s = timeout_s

    def _headers(self) -> dict[str, str]:
        h = {"Content-Type": "application/json"}
        if self.api_key:
            h["X-API-Key"] = self.api_key
        return h

    async def health(self) -> dict[str, Any]:
        try:
            async with httpx.AsyncClient(timeout=3.0) as client:
                r = await client.get(f"{self.base_url}/health")
                if r.status_code == 200:
                    data = r.json()
                    return {"ok": True, **data}
                return {"ok": False, "status": f"HTTP {r.status_code}"}
        except Exception as exc:
            return {"ok": False, "status": type(exc).__name__}

    async def query(self, question: str, context: str = "") -> dict[str, Any]:
        last_err: Exception | None = None
        async with httpx.AsyncClient(timeout=self.timeout_s) as client:
            for attempt in range(1, 3):
                try:
                    resp = await client.post(
                        f"{self.base_url}/query",
                        headers=self._headers(),
                        json={
                            "question": question,
                            "context": context,
                            "top_k": 4,
                            "create_escalation_on_missing": False,
                            "caller": "meeting-scope-agent",
                        },
                    )
                    if resp.status_code >= 500:
                        raise KnowledgeBrainUnavailable(f"KB HTTP {resp.status_code}")
                    resp.raise_for_status()
                    return resp.json()
                except Exception as exc:
                    last_err = exc
                    await asyncio.sleep(0.25 * attempt)
        raise KnowledgeBrainUnavailable(f"Knowledge Brain unreachable: {last_err}")
