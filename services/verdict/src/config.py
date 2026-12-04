import os
from pathlib import Path

import yaml
from pydantic import BaseModel, Field, model_validator

from common.schemas import DIMENSIONS, Dimension, Goal, Thresholds


class GateConfig(BaseModel):
    min_sources: int
    min_platforms: int
    duplicate_min_differentiation: float


class ConfidenceConfig(BaseModel):
    mean_weight: float
    source_weight: float
    full_sources: int = Field(gt=0)
    cutoff: float


class ChallengeConfig(BaseModel):
    score_penalty: float
    max_score_penalty: float
    confidence_penalty: float


class SensitivityConfig(BaseModel):
    weight_change: float = Field(gt=0, lt=1)
    score_change: float = Field(gt=0)


class WhatIfConfig(BaseModel):
    step: float = Field(gt=0)


class EngineConfig(BaseModel):
    engine_version: str
    weights_version: str
    weights: dict[Goal, dict[Dimension, float]]
    thresholds: Thresholds
    gates: GateConfig
    confidence: ConfidenceConfig
    challenge: ChallengeConfig
    sensitivity: SensitivityConfig
    what_if: WhatIfConfig

    @model_validator(mode="after")
    def rules_are_consistent(self) -> "EngineConfig":
        for goal, weights in self.weights.items():
            if set(weights) != set(DIMENSIONS) or abs(sum(weights.values()) - 100) > 1e-9:
                raise ValueError(f"weights for {goal} must cover six dimensions and sum to 100")
        if self.thresholds.T_no > self.thresholds.T_go:
            raise ValueError("T_no must not exceed T_go")
        return self


def load_config(path: str | None = None) -> EngineConfig:
    location = Path(path or os.environ.get("VERDICT_CONFIG_PATH") or "config/verdict.yaml")
    return EngineConfig.model_validate(yaml.safe_load(location.read_text(encoding="utf-8")))
