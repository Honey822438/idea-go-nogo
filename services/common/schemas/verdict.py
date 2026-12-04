from typing import Literal

from pydantic import BaseModel, Field, model_validator

from common.schemas.evidence import EvidenceId
from common.schemas.profile import StudentProfile
from common.schemas.score import DIMENSIONS, Dimension, DimensionScore

VerdictLabel = Literal["GO", "PIVOT", "NO-GO", "INSUFFICIENT_EVIDENCE"]
Stability = Literal["STABLE", "BORDERLINE"]
GateResult = Literal["pass", "fail", "not_checked"]


class GateInputs(BaseModel):
    n_sources: int = Field(ge=0)
    n_platforms: int = Field(ge=0)
    estimated_effort_hours: float = Field(ge=0)
    risk_blockers: list[str] = Field(default_factory=list)
    duplicate_product: str | None = None


class Objection(BaseModel):
    dimension: Dimension
    claim: str
    accepted: bool
    evidence_ids: list[EvidenceId] = Field(default_factory=list)

    @model_validator(mode="after")
    def accepted_needs_evidence(self) -> "Objection":
        if self.accepted and not self.evidence_ids:
            raise ValueError("an accepted objection must cite evidence")
        return self


class VerdictRequest(BaseModel):
    idea_id: str
    version: int = Field(ge=1)
    run_id: str
    profile: StudentProfile
    scores: list[DimensionScore]
    gate_inputs: GateInputs
    challenges: list[Objection] = Field(default_factory=list)
    rubrics_version: str

    @model_validator(mode="after")
    def six_dimensions(self) -> "VerdictRequest":
        if sorted(s.dimension for s in self.scores) != sorted(DIMENSIONS):
            raise ValueError("scores must contain each of the six dimensions exactly once")
        return self


class WhatIfRequest(BaseModel):
    base: VerdictRequest
    changes: dict[Dimension, float]

    @model_validator(mode="after")
    def valid_changes(self) -> "WhatIfRequest":
        scored = {s.dimension for s in self.base.scores if s.score is not None}
        for dimension, value in self.changes.items():
            if not 0 <= value <= 5:
                raise ValueError("changed scores must be between 0 and 5")
            if dimension not in scored:
                raise ValueError(f"cannot change {dimension}: the scorer abstained")
        return self


class Gates(BaseModel):
    evidence: GateResult = "not_checked"
    feasibility: GateResult = "not_checked"
    risk: GateResult = "not_checked"
    duplicate: GateResult = "not_checked"


class Thresholds(BaseModel):
    T_go: float
    T_no: float
    floor: float


class Flip(BaseModel):
    change: str
    new_verdict: VerdictLabel
    new_score: float | None


class WhatIfOption(BaseModel):
    change: str
    dimension: Dimension
    from_score: float
    to_score: float
    new_score: float
    new_verdict: VerdictLabel
    stable: bool


class Sensitivity(BaseModel):
    runs: int
    flipped: int


class Versions(BaseModel):
    engine: str
    rubrics: str
    profile_weights: str


class Verdict(BaseModel):
    idea_id: str
    version: int
    run_id: str
    verdict: VerdictLabel
    stability: Stability
    score: float | None  # None when a gate or a missing score stops scoring
    confidence: float | None
    gates: Gates
    weights: dict[Dimension, float]
    thresholds: Thresholds
    scores: list[DimensionScore]  # after accepted challenge penalties
    weakest_dimension: Dimension | None = None
    reasons: list[str] = Field(default_factory=list)
    missing: list[str] = Field(default_factory=list)
    flips: list[Flip] = Field(default_factory=list)
    what_would_make_go: list[WhatIfOption] = Field(default_factory=list)
    sensitivity: Sensitivity
    versions: Versions
