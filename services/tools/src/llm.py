"""LLM proxy: OpenAI-compatible chat completions over an ordered provider chain (primary + fallbacks),
with retries, back-off on rate limits, timeouts and cost accounting. Only M5 holds provider keys."""
import asyncio
import os
import time
from typing import Any

import httpx

from .fetcher import Refused

RETRYABLE = (429, 500, 502, 503, 504)


class _Retryable(Exception):
    pass


class LLMProxy:
    def __init__(self, cfg: dict[str, Any], client: httpx.AsyncClient | None = None):
        self.cfg = cfg["llm"]
        self.client = client or httpx.AsyncClient()
        self.stats: dict[str, float] = {"llm_calls": 0, "llm_errors": 0, "llm_fallbacks": 0, "tokens_in": 0,
                                        "tokens_out": 0, "cost_usd": 0.0}

    def providers(self) -> list[dict[str, Any]]:
        out = []
        for p in self.cfg["providers"]:
            key = os.getenv(p["key_env"])
            if key:
                out.append({**p, "key": key, "model": os.getenv(p.get("model_env", ""), "") or p["default_model"]})
        return out

    async def _one(self, p: dict[str, Any], messages: list[dict[str, str]], max_tokens: int,
                   json_mode: bool) -> dict[str, Any]:
        body: dict[str, Any] = {"model": p["model"], "messages": messages, "temperature": 0,
                                "max_tokens": min(max_tokens, self.cfg["max_tokens"])}
        if json_mode:
            body["response_format"] = {"type": "json_object"}
        if p["model"].startswith(("openai/gpt-oss", "gemini-")):
            body["reasoning_effort"] = "low"  # leave room for the answer inside max_tokens
        delay = 2.0
        retries = int(p.get("retries", 2))
        for attempt in range(retries + 1):
            try:
                r = await self.client.post(f"{p['base_url']}/chat/completions", json=body,
                                           headers={"Authorization": f"Bearer {p['key']}"},
                                           timeout=self.cfg["timeout_s"])
            except httpx.HTTPError as e:
                if attempt == retries:
                    raise _Retryable(f"{p['name']}: {type(e).__name__}") from e
            else:
                if r.status_code == 200:
                    return r.json()
                if r.status_code == 400 and "json_validate_failed" in r.text:
                    raise Refused(422, "model produced invalid JSON")
                if r.status_code not in RETRYABLE:
                    raise Refused(502, f"LLM error {r.status_code} from {p['name']}: {r.text[:200]}")
                if attempt == retries:
                    raise _Retryable(f"{p['name']}: {r.status_code}")
                ra = r.headers.get("retry-after", "")
                delay = max(delay, float(ra)) if ra.replace(".", "").isdigit() else delay
            await asyncio.sleep(min(delay, 30))
            delay *= 2
        raise _Retryable(p["name"])

    async def chat(self, messages: list[dict[str, str]], max_tokens: int, json_mode: bool,
                   model: str | None = None) -> dict[str, Any]:
        chain = self.providers()
        if not chain:
            raise Refused(503, "LLM not configured")
        if model:
            chain[0]["model"] = model
        t0, errors = time.monotonic(), []
        for n, p in enumerate(chain):
            try:
                data = await self._one(p, messages, max_tokens, json_mode)
            except _Retryable as e:
                errors.append(str(e))
                continue
            if n:
                self.stats["llm_fallbacks"] += 1
            u = data.get("usage", {})
            tin, tout = int(u.get("prompt_tokens", 0)), int(u.get("completion_tokens", 0))
            cost = (tin * p["usd_per_mtok_in"] + tout * p["usd_per_mtok_out"]) / 1e6
            self.stats["llm_calls"] += 1
            self.stats["tokens_in"] += tin
            self.stats["tokens_out"] += tout
            self.stats["cost_usd"] = round(self.stats["cost_usd"] + cost, 6)
            return {"content": data["choices"][0]["message"].get("content") or "",
                    "model": f"{p['name']}:{data.get('model', p['model'])}", "provider": p["name"],
                    "fallback": n > 0, "tokens_in": tin, "tokens_out": tout, "cost_usd": round(cost, 6),
                    "latency_ms": round((time.monotonic() - t0) * 1000)}
        self.stats["llm_errors"] += 1
        raise Refused(504 if any("Error" in e for e in errors) else 502, "all LLM providers failed: " + "; ".join(errors))
