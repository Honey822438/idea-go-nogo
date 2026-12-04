"""M5 tool layer: the single controlled exit to the internet."""
import logging
from typing import Any

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from .fetcher import Fetcher, Refused, load_config
from .llm import LLMProxy


class FetchRequest(BaseModel):
    url: str = Field(max_length=2000)
    params: dict[str, Any] = {}
    run_id: str | None = None


app = FastAPI(title="tools (M5)")
_cfg = load_config()
fetcher = Fetcher(_cfg)
llm = LLMProxy(_cfg)


class Message(BaseModel):
    role: str = Field(pattern="^(system|user|assistant)$")
    content: str = Field(max_length=60000)


class LLMRequest(BaseModel):
    messages: list[Message] = Field(min_length=1)
    max_tokens: int = Field(default=600, ge=1, le=4000)
    json_mode: bool = True
    model: str | None = None
    run_id: str | None = None
    agent: str | None = None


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


@app.post("/llm")
async def chat(req: LLMRequest) -> dict[str, Any]:
    try:
        return await llm.chat([m.model_dump() for m in req.messages], req.max_tokens, req.json_mode, req.model)
    except Refused as e:
        logging.getLogger("uvicorn.error").warning("llm refused agent=%s: %s", req.agent, e.reason)
        raise HTTPException(e.status, e.reason) from e


@app.get("/metrics")
def metrics() -> dict[str, float]:
    return {**fetcher.stats, **llm.stats}
