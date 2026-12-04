"""M5 tool layer: the single controlled exit to the internet."""
from typing import Any

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from .fetcher import Fetcher, Refused, load_config


class FetchRequest(BaseModel):
    url: str = Field(max_length=2000)
    params: dict[str, Any] = {}
    run_id: str | None = None


app = FastAPI(title="tools (M5)")
fetcher = Fetcher(load_config())


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/ready")
def ready() -> dict[str, str]:
    return {"status": "ready", "domains": ",".join(fetcher.cfg["domains"])}


@app.post("/fetch")
async def fetch(req: FetchRequest) -> dict[str, Any]:
    try:
        return await fetcher.fetch(req.url, req.params)
    except Refused as e:
        raise HTTPException(e.status, e.reason) from e


@app.get("/metrics")
def metrics() -> dict[str, int]:
    return fetcher.stats
