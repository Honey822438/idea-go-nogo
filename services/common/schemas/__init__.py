"""Shared Pydantic v2 schemas, defined once (docs/spec/03-data-and-api.md)."""
from .card import IdeaCard
from .profile import StudentProfile
from .evidence import EvidenceItem
from .dimension import DIMENSIONS, Dimension, DimensionScore
from .verdict import Verdict, WhatIfItem
from .trace import TraceRecord

__all__ = [
    "IdeaCard", "StudentProfile", "EvidenceItem", "DIMENSIONS", "Dimension",
    "DimensionScore", "Verdict", "WhatIfItem", "TraceRecord",
]
