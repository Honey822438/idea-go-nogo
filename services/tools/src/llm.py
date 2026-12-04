"""LLM proxy: OpenAI-compatible chat completions with retries, timeouts and cost accounting."""
import asyncio
import os
import time
from typing import Any

import httpx

from .fetcher import Refused


class LLMProxy:
    def __init__(self, cfg: dict[str, Any], client: httpx.AsyncClient | None = None):
        self.cfg = cfg["llm"]
        self.provider = os.getenv("LLM_PROVIDER", "groq")
        self.client = client or httpx.AsyncClient()
        self.stats = {"llm_calls": 0, "llm_errors": 0, "tokens_in": 0, "tokens_out": 0, "cost_usd": 0.0}

    async def chat(self, messages: list[dict[str, str]], max_tokens: int, json_mode: bool,
                   model: str | None = None) -> dict[str, Any]:
        key = os.getenv("LLM_API_KEY")
        p = self.cfg["providers"].get(self.provider)
        if not key or not p:
            raise Refused(503, "LLM not configured")
        body: dict[str, Any] = {"model": model or os.getenv("LLM_MODEL", "openai/gpt-oss-120b"),
                                "messages": messages, "temperature": 0,
                                "max_tokens": min(max_tokens, self.cfg["max_tokens"])}
        if json_mode:
            body["response_format"] = {"type": "json_object"}
        if body["model"].startswith("openai/gpt-oss"):
            body["reasoning_effort"] = "low"  # leave room for the answer inside max_tokens
        t0, delay = time.monotonic(), 2.0
        for attempt in range(6):
            try:
                r = await self.client.post(f"{p['base_url']}/chat/completions", json=body,
                                           headers={"Authorization": f"Bearer {key}"},
                                           timeout=self.cfg["timeout_s"])
            except httpx.HTTPError as e:
                if attempt == 5:
                    self.stats["llm_errors"] += 1
                    raise Refused(504, f"LLM upstream error: {type(e).__name__}") from e
            else:
                if r.status_code == 200:
                    break
                if r.status_code == 400 and "json_validate_failed" in r.text:
                    self.stats["llm_errors"] += 1
                    raise Refused(422, "model produced invalid JSON")
                if r.status_code not in (429, 500, 502, 503) or attempt == 5:
                    self.stats["llm_errors"] += 1
                    raise Refused(502, f"LLM error {r.status_code}: {r.text[:200]}")
                ra = r.headers.get("retry-after")
                delay = max(delay, float(ra)) if ra and ra.replace(".", "").isdigit() else delay
            await asyncio.sleep(min(delay, 30))  # free tiers: per-minute token caps
            delay *= 2
        data = r.json()
        u = data.get("usage", {})
        tin, tout = int(u.get("prompt_tokens", 0)), int(u.get("completion_tokens", 0))
        cost = (tin * p["usd_per_mtok_in"] + tout * p["usd_per_mtok_out"]) / 1e6
        self.stats["llm_calls"] += 1
        self.stats["tokens_in"] += tin
        self.stats["tokens_out"] += tout
        self.stats["cost_usd"] = round(self.stats["cost_usd"] + cost, 6)
        return {"content": data["choices"][0]["message"]["content"], "model": data.get("model", body["model"]),
                "tokens_in": tin, "tokens_out": tout, "cost_usd": round(cost, 6),
                "latency_ms": round((time.monotonic() - t0) * 1000)}
