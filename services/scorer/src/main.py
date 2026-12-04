"""M10 scoring model service: POST /score (rubric, idea, evidence) -> DimensionScore."""
import os
import uuid
from typing import Any

import httpx
from fastapi import FastAPI
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, Field

from agentlib.clients import Ctx
from common.schemas import Dimension, EvidenceItem

from . import model

app = FastAPI(title="scorer (M10)")


class ScoreRequest(BaseModel):
    dimension: Dimension
    rubric_version: str
    rubric_text: str = Field(max_length=6000)
    idea: str = Field(min_length=5, max_length=3000)
    evidence: list[EvidenceItem] = Field(default_factory=list, max_length=20)
    profile: str = ""
    run_id: str | None = None


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/ready")
async def ready() -> dict[str, Any]:
    ft = "not configured"
    if model.FT_MODEL_URL:
        try:
            async with httpx.AsyncClient() as c:
                ft = "up" if (await c.get(f"{model.FT_MODEL_URL}/health", timeout=3)).status_code == 200 else "down"
        except httpx.HTTPError:
            ft = "down"
    return {"status": "ready", "fine_tuned": ft, "fallback": "hosted via M5"}


@app.post("/score")
async def do_score(req: ScoreRequest) -> dict[str, Any]:
    ctx = Ctx(req.run_id or f"run_{uuid.uuid4().hex[:8]}")
    s = await model.score(ctx, req.dimension, req.rubric_version, req.rubric_text, req.idea,
                          [e.model_dump() for e in req.evidence], req.profile + "\n" if req.profile else "")
    return s.model_dump(mode="json")


@app.get("/metrics", response_class=PlainTextResponse)
def metrics() -> str:
    return "".join(f"scorer_{k} {v}\n" for k, v in model.STATS.items()) + \
        f'scorer_info{{model="{os.getenv("FT_MODEL_NAME", "scorer-lora@v1")}"}} 1\n'
