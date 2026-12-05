import re

import pytest
from conftest import ROOT
from pydantic import ValidationError

from common.schemas import DIMENSIONS, VerdictRequest, WhatIfRequest
from src.config import load_config
from src.engine import decide, shift_weight, what_if

# The spec's worked example and edge cases (docs/spec/02-verdict-engine.md) are defined against the
# starting thresholds; the live config/verdict.yaml holds the tuned values, so pin the spec values here.
SPEC_THRESHOLDS = {"T_go": 70, "T_no": 50, "floor": 1.5}
SPEC_CONFIG_TEXT = re.sub(r"^thresholds: \{.*\}$", "thresholds: {T_go: 70, T_no: 50, floor: 1.5}",
                          (ROOT / "config" / "verdict.yaml").read_text(), count=1, flags=re.M)
_LIVE = load_config(str(ROOT / "config" / "verdict.yaml"))
CONFIG = type(_LIVE).model_validate({**_LIVE.model_dump(), "thresholds": SPEC_THRESHOLDS})
EXAMPLE = [3.5, 2.0, 3.0, 4.0, 3.5, 4.5]  # in DIMENSIONS order


def request(values=EXAMPLE, confidences=None, challenges=(), goal="portfolio", **gates):
    confidences = confidences or [0.8, 0.6, 0.8, 0.8, 0.8, 0.8]
    inputs = {"n_sources": 5, "n_platforms": 2, "estimated_effort_hours": 100, **gates}
    return VerdictRequest(
        idea_id="idea_1",
        version=1,
        run_id="run_1",
        rubrics_version="r1",
        profile={
            "user_id": "u_1",
            "hours_per_week": 10,
            "weeks_available": 12,
            "team_size": 2,
            "goal": goal,
        },
        scores=[
            {
                "dimension": d,
                "score": v,
                "confidence": c,
                "evidence_ids": [] if v is None else ["card_1#c0"],
                "rubric_version": f"{d}@v1",
                "model": "test",
            }
            for d, v, c in zip(DIMENSIONS, values, confidences)
        ],
        gate_inputs=inputs,
        challenges=list(challenges),
    )


def run(*args, **kwargs):
    return decide(request(*args, **kwargs), CONFIG)


def objection(dimension, accepted=True):
    return {
        "dimension": dimension,
        "claim": "x",
        "accepted": accepted,
        "evidence_ids": ["card_2#c0"],
    }


# --- gates ---
def test_all_gates_pass():
    assert set(run().gates.model_dump().values()) == {"pass"}


@pytest.mark.parametrize("gates", [{"n_sources": 2}, {"n_platforms": 1}])
def test_evidence_gate_fails(gates):
    result = run(**gates)
    assert result.verdict == "INSUFFICIENT_EVIDENCE"
    assert result.gates.evidence == "fail" and result.missing and result.score is None


def test_evidence_gate_boundary_passes():
    assert run(n_sources=3, n_platforms=2).gates.evidence == "pass"


def test_feasibility_gate_boundary_and_failure():
    assert run(estimated_effort_hours=240).gates.feasibility == "pass"
    result = run(estimated_effort_hours=300)
    assert result.verdict == "NO-GO" and result.gates.feasibility == "fail"
    assert "gap 60 hours" in result.reasons[0]
    assert result.what_would_make_go == []


def test_risk_gate_fails_and_names_blocker():
    result = run(risk_blockers=["scrapes private data"])
    assert result.verdict == "NO-GO" and result.gates.risk == "fail"
    assert "scrapes private data" in result.reasons[0]


def test_duplicate_gate_fails_below_three_and_names_product():
    result = run([4.5, 4.0, 2.5, 4.5, 4.0, 4.5], duplicate_product="ExampleApp")
    assert result.verdict == "NO-GO" and result.gates.duplicate == "fail"
    assert "ExampleApp" in result.reasons[0]
    assert [o.dimension for o in result.what_would_make_go] == ["differentiation"]


def test_duplicate_gate_passes_at_three():
    assert run(duplicate_product="ExampleApp").gates.duplicate == "pass"


def test_gate_order_first_failure_decides():
    result = run(n_sources=1, estimated_effort_hours=999, risk_blockers=["x"])
    assert result.verdict == "INSUFFICIENT_EVIDENCE"
    assert result.gates.feasibility == "not_checked" and result.gates.risk == "not_checked"
    assert run(estimated_effort_hours=999, risk_blockers=["x"]).gates.risk == "not_checked"


# --- thresholds, floor, confidence ---
@pytest.mark.parametrize(
    "value,score,verdict",
    [(3.4995, 69.99, "PIVOT"), (3.5, 70.0, "GO"), (2.4995, 49.99, "NO-GO"), (2.5, 50.0, "PIVOT")],
)
def test_threshold_edges(value, score, verdict):
    result = run([value] * 6)
    assert result.score == score and result.verdict == verdict


@pytest.mark.parametrize("low,verdict", [(1.5, "GO"), (1.49, "PIVOT")])
def test_floor_edge(low, verdict):
    result = run([5, low, 5, 5, 5, 5])
    assert result.verdict == verdict and result.weakest_dimension == "competition"


def test_learning_below_floor_does_not_block_go():
    assert run([5, 5, 5, 5, 5, 0.5]).verdict == "GO"


@pytest.mark.parametrize("total,verdict", [(0.49, "INSUFFICIENT_EVIDENCE"), (0.5, "GO")])
def test_confidence_edge(total, verdict):
    each = (total - 0.3) / 0.7
    assert run([4] * 6, confidences=[each] * 6).verdict == verdict


def test_abstained_scorer_gives_insufficient_evidence():
    result = run([None, 2.0, 3.0, 4.0, 3.5, 4.5])
    assert result.verdict == "INSUFFICIENT_EVIDENCE"
    assert result.missing == ["no evidence-backed score for demand_pain"]


def test_score_without_evidence_is_rejected():
    data = request().model_dump()
    data["scores"][0]["evidence_ids"] = []
    with pytest.raises(ValidationError):
        VerdictRequest.model_validate(data)


# --- challenge ---
@pytest.mark.parametrize("count,score,confidence", [(1, 3.5, 0.7), (3, 3.0, 0.5)])
def test_challenge_penalties(count, score, confidence):
    result = run(challenges=[objection("feasibility")] * count)
    feasibility = next(s for s in result.scores if s.dimension == "feasibility")
    assert feasibility.score == score and feasibility.confidence == pytest.approx(confidence)


def test_rejected_objection_is_ignored():
    assert run(challenges=[objection("feasibility", accepted=False)]).score == 70.5


# --- worked example, sensitivity, what-if ---
def test_worked_example_is_borderline_go():
    result = run()
    assert (result.score, result.verdict, result.stability) == (70.5, "GO", "BORDERLINE")
    assert result.weakest_dimension == "competition"
    assert result.sensitivity.runs == 14 and result.sensitivity.flipped >= 1
    flip = next(f for f in result.flips if f.change == "feasibility weight -20%")
    assert flip.new_verdict == "PIVOT" and flip.new_score == 69.87


def test_strong_idea_is_stable():
    result = run([4.8] * 6)
    assert result.stability == "STABLE" and result.sensitivity.flipped == 0
    assert result.what_would_make_go == []


def test_worked_example_what_if_competition():
    options = run().what_would_make_go
    option = next(o for o in options if o.dimension == "competition")
    assert (option.from_score, option.to_score, option.new_score) == (2.0, 3.0, 73.5)
    assert option.stable
    increases = [o.to_score - o.from_score for o in options]
    assert increases == sorted(increases)


def test_applying_what_if_creates_stable_version_two():
    result = what_if(WhatIfRequest(base=request(), changes={"competition": 3.0}), CONFIG)
    assert (result.version, result.score) == (2, 73.5)
    assert (result.verdict, result.stability) == ("GO", "STABLE")


@pytest.mark.parametrize("goal", ["startup", "portfolio", "course_project"])
def test_weights_always_sum_to_100(goal):
    weights = CONFIG.weights[goal]
    assert sum(weights.values()) == 100
    for dimension in DIMENSIONS:
        for factor in (0.8, 1.2):
            assert sum(shift_weight(weights, dimension, factor).values()) == pytest.approx(100)


def test_deterministic_and_independent_of_score_order():
    first = request()
    shuffled = first.model_copy(update={"scores": list(reversed(first.scores))})
    assert decide(first, CONFIG).model_dump_json() == decide(first, CONFIG).model_dump_json()
    assert decide(shuffled, CONFIG).model_dump_json() == decide(first, CONFIG).model_dump_json()
