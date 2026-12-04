"""Shared JSON contracts (docs/spec/03-data-and-api.md). Defined once, used by every service."""

from common.schemas.card import IdeaCard
from common.schemas.evidence import EVIDENCE_ID_PATTERN, EvidenceItem
from common.schemas.profile import Goal, StudentProfile
from common.schemas.run import (
    ApprovalPrompt,
    IdeaInput,
    RunState,
    RunStatus,
    RunType,
    StartRun,
    VerdictCard,
)
from common.schemas.score import DIMENSIONS, Dimension, DimensionScore
from common.schemas.trace import TraceRecord
from common.schemas.verdict import (
    Flip,
    GateInputs,
    Gates,
    Objection,
    Sensitivity,
    Thresholds,
    Verdict,
    VerdictLabel,
    VerdictRequest,
    Versions,
    WhatIfOption,
    WhatIfRequest,
)

__all__ = [
    "ApprovalPrompt",
    "IdeaInput",
    "RunState",
    "RunStatus",
    "RunType",
    "StartRun",
    "VerdictCard",
    "DIMENSIONS",
    "EVIDENCE_ID_PATTERN",
    "Dimension",
    "DimensionScore",
    "EvidenceItem",
    "Flip",
    "GateInputs",
    "Gates",
    "Goal",
    "IdeaCard",
    "Objection",
    "Sensitivity",
    "StudentProfile",
    "Thresholds",
    "TraceRecord",
    "Verdict",
    "VerdictLabel",
    "VerdictRequest",
    "Versions",
    "WhatIfOption",
    "WhatIfRequest",
]
