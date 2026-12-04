"""Deterministic Verdict Engine (M11). No LLM, no network, no randomness."""

from dataclasses import dataclass, replace

from common.schemas import (
    DIMENSIONS,
    Dimension,
    DimensionScore,
    Flip,
    GateInputs,
    Gates,
    Objection,
    Sensitivity,
    Verdict,
    VerdictLabel,
    VerdictRequest,
    Versions,
    WhatIfOption,
    WhatIfRequest,
)
from src.config import EngineConfig

Values = dict[Dimension, float]
PRECISION = 6  # removes float noise before comparing with thresholds


@dataclass(frozen=True)
class Case:
    """Everything one evaluation depends on, so it can be re-run with small changes."""

    raw: Values  # used by the gates
    penalised: Values  # used for scoring
    confidences: Values
    weights: Values
    gate_inputs: GateInputs
    available_hours: float


@dataclass(frozen=True)
class Outcome:
    verdict: VerdictLabel
    gates: Gates
    score: float | None
    confidence: float | None
    reasons: list[str]
    missing: list[str]


def check_gates(case: Case, config: EngineConfig) -> tuple[Gates, Outcome | None]:
    """Gates run in a fixed order; the first failure decides the verdict."""
    inputs, rules, gates = case.gate_inputs, config.gates, Gates()

    def stop(verdict: VerdictLabel, reason: str, missing: list[str] | None = None) -> Outcome:
        return Outcome(verdict, gates, None, None, [reason], missing or [])

    missing = []
    if inputs.n_sources < rules.min_sources:
        missing.append(f"independent sources: found {inputs.n_sources}, need {rules.min_sources}")
    if inputs.n_platforms < rules.min_platforms:
        missing.append(f"platforms: found {inputs.n_platforms}, need {rules.min_platforms}")
    if missing:
        gates.evidence = "fail"
        return gates, stop("INSUFFICIENT_EVIDENCE", "Not enough evidence to judge", missing)
    gates.evidence = "pass"

    if inputs.estimated_effort_hours > case.available_hours:
        gates.feasibility = "fail"
        gap = inputs.estimated_effort_hours - case.available_hours
        return gates, stop(
            "NO-GO",
            f"Needs about {inputs.estimated_effort_hours:g} hours but "
            f"{case.available_hours:g} are available (gap {gap:g} hours)",
        )
    gates.feasibility = "pass"

    if inputs.risk_blockers:
        gates.risk = "fail"
        return gates, stop("NO-GO", "Risk blocker: " + "; ".join(inputs.risk_blockers))
    gates.risk = "pass"

    differentiation = case.raw.get("differentiation")
    if inputs.duplicate_product and (
        differentiation is None or differentiation < rules.duplicate_min_differentiation
    ):
        gates.duplicate = "fail"
        return gates, stop("NO-GO", f"Existing product: {inputs.duplicate_product}")
    gates.duplicate = "pass"
    return gates, None


def weighted_score(values: Values, weights: Values) -> float:
    return round(sum(weights[d] * values[d] for d in DIMENSIONS) / 5, PRECISION)


def overall_confidence(confidences: Values, n_sources: int, config: EngineConfig) -> float:
    rules = config.confidence
    mean = sum(confidences[d] for d in DIMENSIONS) / len(DIMENSIONS)
    coverage = min(1.0, n_sources / rules.full_sources)
    return round(rules.mean_weight * mean + rules.source_weight * coverage, PRECISION)


def floor_breaches(values: Values, config: EngineConfig) -> list[Dimension]:
    return [d for d in DIMENSIONS if d != "learning" and values[d] < config.thresholds.floor]


def weakest(values: Values, weights: Values, config: EngineConfig) -> Dimension:
    """Lowest floor breach if any, else lowest score; ties go to the heavier weight."""
    candidates = floor_breaches(values, config) or list(DIMENSIONS)
    return min(candidates, key=lambda d: (values[d], -weights[d]))


def evaluate(case: Case, config: EngineConfig) -> Outcome:
    gates, stopped = check_gates(case, config)
    if stopped:
        return stopped

    abstained = [d for d in DIMENSIONS if d not in case.penalised]
    if abstained:
        return Outcome(
            "INSUFFICIENT_EVIDENCE",
            gates,
            None,
            None,
            ["At least one scorer abstained"],
            [f"no evidence-backed score for {d}" for d in abstained],
        )

    score = weighted_score(case.penalised, case.weights)
    confidence = overall_confidence(case.confidences, case.gate_inputs.n_sources, config)
    if confidence < config.confidence.cutoff:
        return Outcome(
            "INSUFFICIENT_EVIDENCE",
            gates,
            score,
            confidence,
            ["Overall confidence is too low"],
            [f"confidence {confidence:.2f} is below {config.confidence.cutoff:g}"],
        )

    limits = config.thresholds
    breaches = floor_breaches(case.penalised, config)
    verdict: VerdictLabel
    if score < limits.T_no:
        verdict, reason = "NO-GO", f"Score {score:.2f} is below {limits.T_no:g}"
    elif score < limits.T_go:
        verdict, reason = "PIVOT", f"Score {score:.2f} is below {limits.T_go:g}"
    elif breaches:
        verdict, reason = "PIVOT", f"Below the floor of {limits.floor:g}: {', '.join(breaches)}"
    else:
        verdict, reason = "GO", f"Score {score:.2f} meets {limits.T_go:g} with no floor breach"
    return Outcome(verdict, gates, score, confidence, [reason], [])


def shift_weight(weights: Values, target: Dimension, factor: float) -> Values:
    """Scale one weight and share the difference over the others in proportion."""
    changed = weights[target] * factor
    rest = 100 - weights[target]
    if rest == 0:
        return dict(weights)
    scale = (100 - changed) / rest
    return {d: changed if d == target else w * scale for d, w in weights.items()}


def with_score(case: Case, dimension: Dimension, value: float) -> Case:
    return replace(
        case,
        raw={**case.raw, dimension: value},
        penalised={**case.penalised, dimension: value},
    )


def sensitivity(case: Case, base: Outcome, config: EngineConfig) -> tuple[Sensitivity, list[Flip]]:
    if len(case.penalised) < len(DIMENSIONS):
        return Sensitivity(runs=0, flipped=0), []

    variants: list[tuple[str, Case]] = []
    change = config.sensitivity.weight_change
    for dimension in DIMENSIONS:
        for sign in (1, -1):
            label = f"{dimension} weight {sign * change:+.0%}"
            weights = shift_weight(case.weights, dimension, 1 + sign * change)
            variants.append((label, replace(case, weights=weights)))

    least = min(DIMENSIONS, key=lambda d: case.confidences[d])
    for sign in (1, -1):
        delta = sign * config.sensitivity.score_change
        value = min(5.0, max(0.0, case.penalised[least] + delta))
        variants.append((f"{least} score {delta:+g}", with_score(case, least, value)))

    flips = []
    for label, variant in variants:
        outcome = evaluate(variant, config)
        if outcome.verdict != base.verdict:
            score = None if outcome.score is None else round(outcome.score, 2)
            flips.append(Flip(change=label, new_verdict=outcome.verdict, new_score=score))
    return Sensitivity(runs=len(variants), flipped=len(flips)), flips


def what_would_make_go(
    case: Case, base: Outcome, borderline: bool, config: EngineConfig
) -> list[WhatIfOption]:
    """Smallest single-dimension increase per dimension, smallest first.

    A non-GO idea needs a change that reaches GO. A borderline GO needs one that
    reaches a stable GO.
    """
    if base.verdict == "GO" and not borderline:
        return []
    need_stable = base.verdict == "GO"
    options: list[WhatIfOption] = []
    for dimension in DIMENSIONS:
        if dimension not in case.penalised:
            continue
        start = case.penalised[dimension]
        value = start
        while value < 5:
            value = min(5.0, value + config.what_if.step)
            variant = with_score(case, dimension, value)
            outcome = evaluate(variant, config)
            if outcome.verdict != "GO" or outcome.score is None:
                continue
            stable = sensitivity(variant, outcome, config)[0].flipped == 0
            if need_stable and not stable:
                continue
            options.append(
                WhatIfOption(
                    change=f"Raise {dimension} from {start:g} to {value:g}",
                    dimension=dimension,
                    from_score=start,
                    to_score=value,
                    new_score=round(outcome.score, 2),
                    new_verdict=outcome.verdict,
                    stable=stable,
                )
            )
            break
    return sorted(options, key=lambda o: (o.to_score - o.from_score, -case.weights[o.dimension]))


def apply_challenges(
    scores: list[DimensionScore], challenges: list[Objection], config: EngineConfig
) -> list[DimensionScore]:
    rules = config.challenge
    adjusted = []
    for item in scores:
        count = sum(1 for c in challenges if c.accepted and c.dimension == item.dimension)
        if not count or item.score is None:
            adjusted.append(item)
            continue
        penalty = min(rules.max_score_penalty, count * rules.score_penalty)
        confidence = max(0.0, item.confidence - count * rules.confidence_penalty)
        adjusted.append(
            item.model_copy(
                update={
                    "score": max(0.0, item.score - penalty),
                    "confidence": round(confidence, PRECISION),
                }
            )
        )
    return adjusted


def decide(request: VerdictRequest, config: EngineConfig) -> Verdict:
    original = sorted(request.scores, key=lambda s: DIMENSIONS.index(s.dimension))
    adjusted = apply_challenges(original, request.challenges, config)
    weights = config.weights[request.profile.goal]
    case = Case(
        raw={s.dimension: s.score for s in original if s.score is not None},
        penalised={s.dimension: s.score for s in adjusted if s.score is not None},
        confidences={s.dimension: s.confidence for s in adjusted},
        weights=weights,
        gate_inputs=request.gate_inputs,
        available_hours=request.profile.available_hours,
    )
    outcome = evaluate(case, config)
    report, flips = sensitivity(case, outcome, config)
    complete = len(case.penalised) == len(DIMENSIONS)
    return Verdict(
        idea_id=request.idea_id,
        version=request.version,
        run_id=request.run_id,
        verdict=outcome.verdict,
        stability="BORDERLINE" if flips else "STABLE",
        score=None if outcome.score is None else round(outcome.score, 2),
        confidence=None if outcome.confidence is None else round(outcome.confidence, 4),
        gates=outcome.gates,
        weights=weights,
        thresholds=config.thresholds,
        scores=adjusted,
        weakest_dimension=weakest(case.penalised, weights, config) if complete else None,
        reasons=outcome.reasons,
        missing=outcome.missing,
        flips=flips,
        what_would_make_go=what_would_make_go(case, outcome, bool(flips), config),
        sensitivity=report,
        versions=Versions(
            engine=config.engine_version,
            rubrics=request.rubrics_version,
            profile_weights=config.weights_version,
        ),
    )


def what_if(request: WhatIfRequest, config: EngineConfig) -> Verdict:
    """Verdict for the next idea version with the given scores replaced."""
    base = request.base
    scores = [
        s.model_copy(update={"score": request.changes[s.dimension]})
        if s.dimension in request.changes
        else s
        for s in base.scores
    ]
    return decide(base.model_copy(update={"scores": scores, "version": base.version + 1}), config)
