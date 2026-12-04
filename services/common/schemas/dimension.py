from typing import Any, Literal

from pydantic import Field, model_validator

from ._base import Schema
from .evidence import EVIDENCE_ID_PATTERN

Dimension = Literal["demand_pain", "competition", "differentiation", "feasibility", "risk", "learning"]
DIMENSIONS: tuple[str, ...] = (
    "demand_pain", "competition", "differentiation", "feasibility", "risk", "learning",
)


class DimensionScore(Schema):
    """Dimension score (M9 using M10). score=None means the scorer abstained."""

    dimension: Dimension
    score: float | None = Field(default=None, ge=0, le=5)
    confidence: float = Field(default=0.0, ge=0, le=1)
    evidence_ids: list[str] = []
    features: dict[str, Any] = {}
    reason: str = ""
    rubric_version: str = ""
    model: str = ""

    @model_validator(mode="after")
    def _evidence_required(self) -> "DimensionScore":
        import re

        for eid in self.evidence_ids:
            if not re.match(EVIDENCE_ID_PATTERN, eid):
                raise ValueError(f"bad evidence id: {eid}")
        # Rule 2: a score without evidence is not allowed — abstain instead.
        if self.score is not None and not self.evidence_ids:
            raise ValueError("a score must cite evidence_ids; set score=None to abstain")
        return self

    @property
    def abstained(self) -> bool:
        return self.score is None
