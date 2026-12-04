"""M9 validation agents: POST /score_all runs the four scorers in parallel."""
import uuid
from typing import Any

from fastapi import FastAPI
from pydantic import BaseModel, Field

from agentlib.clients import Ctx
from common.schemas import StudentProfile

from .rubrics import bundle_version
from .scorers import score_all

app = FastAPI(title="validators (M9)")


class ScoreAllRequest(BaseModel):
    idea: str = Field(min_length=10, max_length=3000)
    profile: StudentProfile
    run_id: str | None = None


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/ready")
def ready() -> dict[str, str]:
    return {"status": "ready", "rubrics": bundle_version()}


@app.post("/score_all")
async def do_score_all(req: ScoreAllRequest) -> dict[str, Any]:
    ctx = Ctx(req.run_id or f"run_{uuid.uuid4().hex[:8]}")
    out = await score_all(ctx, req.idea, req.profile)
    out["scores"] = [s.model_dump(mode="json") for s in out["scores"]]
    out["rubrics_version"] = bundle_version()
    return out
