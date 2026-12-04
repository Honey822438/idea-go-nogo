"""HTTP calls to internal services."""

from collections.abc import Iterator
from typing import Any

import httpx
from fastapi import HTTPException

from src.settings import Settings


class Upstream:
    def __init__(self, settings: Settings, transport: httpx.BaseTransport | None = None) -> None:
        self.settings = settings
        self.client = httpx.Client(timeout=20, transport=transport)

    def _call(self, name: str, method: str, url: str, body: Any = None) -> dict[str, Any]:
        try:
            response = self.client.request(method, url, json=body)
            response.raise_for_status()
            return dict(response.json())
        except (httpx.HTTPError, ValueError) as error:
            raise HTTPException(503, f"{name} is not available") from error

    def orchestrator(self, method: str, path: str, body: Any = None) -> dict[str, Any]:
        url = self.settings.orchestrator_url + path
        return self._call("orchestrator", method, url, body)

    def verdict(self, method: str, path: str, body: Any = None) -> dict[str, Any]:
        return self._call("verdict engine", method, self.settings.verdict_url + path, body)

    def critic(self, path: str, body: Any) -> dict[str, Any]:
        return self._call("critic", "POST", self.settings.critic_url + path, body)

    def events(self, run_id: str) -> Iterator[bytes]:
        url = f"{self.settings.orchestrator_url}/runs/{run_id}/events"
        try:
            with self.client.stream("GET", url, timeout=None) as response:
                response.raise_for_status()
                yield from response.iter_bytes()
        except httpx.HTTPError:
            yield b'event: error\ndata: {"message": "progress stream unavailable"}\n\n'
