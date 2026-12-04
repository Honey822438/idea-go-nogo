"""Contract between the gateway (M1) and the orchestrator (M3)."""

from typing import Literal

from pydantic import BaseModel, Field

from common.schemas.evidence import EvidenceItem
from common.schemas.profile import StudentProfile
from common.schemas.verdict import Verdict, VerdictRequest

RunType = Literal["discover", "validate"]
RunStatus = Literal[
    "queued", "running", "waiting_answer", "waiting_approval", "completed", "failed"
]


class IdeaInput(BaseModel):
    idea_id: str
    version: int = Field(ge=1)
    title: str
    text: str


class StartRun(BaseModel):
    run_id: str
    type: RunType
    user_id: str
    profile: StudentProfile
    idea: IdeaInput | None = None  # validate
    niche: str | None = None  # discover
    rubrics_version: str


class ApprovalPrompt(BaseModel):
    action: str
    message: str
    estimated_cost_usd: float = Field(ge=0)


class VerdictCard(BaseModel):
    title: str
    text: str
    reason: str
    request: VerdictRequest  # what M11 was given, kept for what-if and challenge
    verdict: Verdict
    evidence: list[EvidenceItem] = Field(default_factory=list)


class RunState(BaseModel):
    run_id: str
    status: RunStatus
    question: str | None = None
    approval: ApprovalPrompt | None = None
    cards: list[VerdictCard] = Field(default_factory=list)
    spend_usd: float = Field(default=0, ge=0)
    error: str | None = None
    cache_hit: bool = False
