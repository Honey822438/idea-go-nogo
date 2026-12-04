"""Allow-list, per-domain rate limit, robots.txt, cache, sanitiser."""
import asyncio
import os
import time
from pathlib import Path
from typing import Any
from urllib.parse import urlparse
from urllib.robotparser import RobotFileParser

import httpx
import yaml

from .sanitise import sanitise

CONFIG_PATH = os.getenv("TOOLS_CONFIG_PATH", "config/tools.yaml")


class Refused(Exception):
    def __init__(self, status: int, reason: str):
        super().__init__(reason)
        self.status, self.reason = status, reason


def load_config(path: str = CONFIG_PATH) -> dict[str, Any]:
    return yaml.safe_load(Path(path).read_text())


class Fetcher:
    def __init__(self, config: dict[str, Any], client: httpx.AsyncClient | None = None):
        self.cfg = config
        self.client = client or httpx.AsyncClient(follow_redirects=False)
        self.cache: dict[str, tuple[float, dict[str, Any]]] = {}
        self.last_call: dict[str, float] = {}
        self.locks: dict[str, asyncio.Lock] = {}
        self.robots: dict[str, RobotFileParser] = {}
        self.stats = {"requests": 0, "cache_hits": 0, "refused": 0, "injections_removed": 0, "errors": 0}

    def _domain(self, url: str) -> tuple[str, dict[str, Any]]:
        p = urlparse(url)
        if p.scheme != "https" or not p.hostname:
            raise Refused(400, "only https URLs are allowed")
        rule = self.cfg["domains"].get(p.hostname)
        if rule is None:
            raise Refused(403, f"domain not in allow-list: {p.hostname}")
        return p.hostname, rule or {}

    async def _robots_ok(self, host: str, url: str) -> bool:
        if host not in self.robots:
            rp = RobotFileParser()
            try:
                r = await self.client.get(f"https://{host}/robots.txt",
                                          headers={"User-Agent": self.cfg["user_agent"]}, timeout=10)
                rp.parse(r.text.splitlines() if r.status_code == 200 else [])
            except httpx.HTTPError:
                rp.parse([])
            self.robots[host] = rp
        return self.robots[host].can_fetch(self.cfg["user_agent"], url)

    async def _wait_turn(self, host: str, interval: float) -> None:
        lock = self.locks.setdefault(host, asyncio.Lock())
        async with lock:
            wait = self.last_call.get(host, 0) + interval - time.monotonic()
            if wait > 0:
                await asyncio.sleep(wait)
            self.last_call[host] = time.monotonic()

    async def fetch(self, url: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        try:
            host, rule = self._domain(url)
        except Refused:
            self.stats["refused"] += 1
            raise
        key = str(httpx.URL(url, params=params or {}))
        hit = self.cache.get(key)
        if hit and hit[0] > time.time():
            self.stats["cache_hits"] += 1
            return {**hit[1], "cached": True}
        if rule.get("robots", True) and not await self._robots_ok(host, key):
            self.stats["refused"] += 1
            raise Refused(403, "disallowed by robots.txt")
        headers = {"User-Agent": self.cfg["user_agent"], "Accept": "application/json"}
        token = os.getenv(rule["auth_env"]) if rule.get("auth_env") else None
        if token:
            headers["Authorization"] = f"Bearer {token}"
        await self._wait_turn(host, float(rule.get("min_interval_s", 1.0)))
        self.stats["requests"] += 1
        delay = 1.0
        for attempt in range(3):  # bounded retries with back-off
            try:
                r = await self.client.get(key, headers=headers, timeout=self.cfg.get("timeout_s", 15))
            except httpx.HTTPError as e:
                if attempt == 2:
                    self.stats["errors"] += 1
                    raise Refused(504, f"upstream error: {type(e).__name__}") from e
            else:
                if r.status_code not in (429, 500, 502, 503) or attempt == 2:
                    break
            await asyncio.sleep(delay)
            delay *= 2
        if len(r.content) > self.cfg.get("max_bytes", 2_000_000):
            raise Refused(413, "response too large")
        try:
            body: Any = r.json()
        except ValueError:
            body = r.text
        body, n = sanitise(body)
        self.stats["injections_removed"] += n
        out = {"url": key, "status": r.status_code, "body": body, "injections_removed": n, "cached": False}
        if r.status_code == 200:
            self.cache[key] = (time.time() + self.cfg.get("cache_ttl_s", 3600), out)
        return out
