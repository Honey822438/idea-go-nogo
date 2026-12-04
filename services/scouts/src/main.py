"""M4 scouts: on-demand API. Scheduled runs use `python -m src.runner` in a CronJob."""
import uuid
from typing import Any

import httpx
from fastapi import FastAPI
from pydantic import BaseModel, Field

from .runner import TOOLS_URL, run
from .sources import SOURCES

app = FastAPI(title="scouts (M4)")


class ScoutRequest(BaseModel):
    sources: list[str] = Field(default_factory=lambda: list(SOURCES))
    limit: int = Field(default=50, ge=1, le=1000)
    run_id: str | None = None


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/ready")
async def ready() -> dict[str, str]:
    async with httpx.AsyncClient() as c:
        await c.get(f"{TOOLS_URL}/health", timeout=3)
    return {"status": "ready"}


@app.post("/scout")
async def scout(req: ScoutRequest) -> dict[str, Any]:
    cards, report = await run(req.sources, req.limit, req.run_id or f"scout_{uuid.uuid4().hex[:8]}")
    return {"report": report, "cards": [c.model_dump(mode="json") for c in cards]}
