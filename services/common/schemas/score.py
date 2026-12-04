from typing import Literal, get_args

from pydantic import BaseModel, Field, model_validator

from common.schemas.evidence import EvidenceId

Dimension = Literal[
    "demand_pain", "competition", "differentiation", "feasibility", "risk", "learning"
]
DIMENSIONS: tuple[Dimension, ...] = get_args(Dimension)


class DimensionScore(BaseModel):
    dimension: Dimension
    score: float | None = Field(ge=0, le=5)  # None means the scorer abstained
    confidence: float = Field(ge=0, le=1)
    evidence_ids: list[EvidenceId] = Field(default_factory=list)
    features: dict[str, float] = Field(default_factory=dict)
    reason: str = ""
    rubric_version: str
    model: str

    @model_validator(mode="after")
    def score_needs_evidence(self) -> "DimensionScore":
        if self.score is not None and not self.evidence_ids:
            raise ValueError("a score needs at least one evidence id; otherwise abstain")
        return self
