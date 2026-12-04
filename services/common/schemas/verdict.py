from typing import Literal

from pydantic import Field

from ._base import Schema
from .dimension import DimensionScore

GateResult = Literal["pass", "fail", "not_checked"]
VerdictLabel = Literal["GO", "PIVOT", "NO-GO", "INSUFFICIENT_EVIDENCE"]


class Gates(Schema):
    evidence: GateResult = "not_checked"
    feasibility: GateResult = "not_checked"
    risk: GateResult = "not_checked"
    duplicate: GateResult = "not_checked"


class Thresholds(Schema):
    T_go: float
    T_no: float
    floor: float


class Sensitivity(Schema):
    runs: int
    flipped: int


class WhatIfItem(Schema):
    change: str
    dimension: str | None = None
    from_: float | None = Field(default=None, alias="from")
    to: float | None = None
    new_score: float
    new_verdict: VerdictLabel
    stable: bool | None = None


class Versions(Schema):
    engine: str
    rubrics: str = ""
    profile_weights: str = ""


class Verdict(Schema):
    """2.3 Verdict (M11)."""

    idea_id: str
    version: int = 1
    run_id: str = ""
    verdict: VerdictLabel
    stability: Literal["STABLE", "BORDERLINE"] | None = None
    score: float | None = None
    confidence: float | None = None
    gates: Gates
    weights: dict[str, float]
    thresholds: Thresholds
    scores: list[DimensionScore]
    weakest_dimension: str | None = None
    what_would_make_go: list[WhatIfItem] = []
    sensitivity: Sensitivity | None = None
    versions: Versions
    reasons: list[str] = []
    missing: list[str] = []
    flips: list[str] = []
