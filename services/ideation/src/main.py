"""M8 idea generator agents."""
import uuid
from typing import Any

from fastapi import FastAPI
from pydantic import BaseModel, Field

from agentlib.clients import Ctx
from common.schemas import StudentProfile

from .agents import debate, skeptic

app = FastAPI(title="ideation (M8)")


class GenerateRequest(BaseModel):
    profile: StudentProfile
    niche: str | None = Field(default=None, max_length=100)
    n: int = Field(default=3, ge=1, le=5)
    run_id: str | None = None


class SkepticRequest(BaseModel):
    profile: StudentProfile
    title: str = ""
    text: str = Field(min_length=10, max_length=3000)
    run_id: str | None = None


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/ready")
def ready() -> dict[str, str]:
    return {"status": "ready"}


@app.post("/generate")
async def generate(req: GenerateRequest) -> dict[str, Any]:
    ctx = Ctx(req.run_id or f"run_{uuid.uuid4().hex[:8]}")
    out = await debate(ctx, req.profile, req.niche, req.n)
    return {**out, "usage": ctx.usage.as_dict()}


@app.post("/skeptic")
async def challenge(req: SkepticRequest) -> dict[str, Any]:
    """Objections to one idea (Validate 'Challenge' step); accepted = backed by evidence per M12."""
    ctx = Ctx(req.run_id or f"run_{uuid.uuid4().hex[:8]}")
    try:
        objs = await skeptic(ctx, req.profile, [{"title": req.title, "text": req.text}])
    except ValueError:
        objs = []
    return {"objections": [{k: v for k, v in o.items() if k != "idea_index"} for o in objs],
            "usage": ctx.usage.as_dict()}
