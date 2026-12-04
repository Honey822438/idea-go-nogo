import pytest
from pydantic import ValidationError

from services.common.schemas import (
    DimensionScore, EvidenceItem, IdeaCard, StudentProfile, TraceRecord, Verdict,
)

SPEC_VERDICT = {
    "idea_id": "idea_5", "version": 2, "run_id": "run_90", "verdict": "GO",
    "stability": "STABLE", "score": 70.5, "confidence": 0.74,
    "gates": {"evidence": "pass", "feasibility": "pass", "risk": "pass", "duplicate": "pass"},
    "weights": {"demand_pain": 15, "competition": 15, "differentiation": 15,
                "feasibility": 25, "risk": 10, "learning": 20},
    "thresholds": {"T_go": 70, "T_no": 50, "floor": 1.5},
    "scores": [], "weakest_dimension": "competition",
    "what_would_make_go": [{"change": "Narrow to X segment", "new_score": 73.5, "new_verdict": "GO"}],
    "sensitivity": {"runs": 14, "flipped": 3},
    "versions": {"engine": "m11@v1", "rubrics": "r5", "profile_weights": "w2"},
}


def test_spec_examples_parse():
    IdeaCard(id="card_8f21", name="ExampleApp", summary="x", niche_tags=["devtools"],
             source="hackernews", url="https://x", published_at="2026-03-02",
             fetched_at="2026-11-10", text="t", funding_usd=1500000)
    p = StudentProfile(user_id="u_12", skills=["python"], hours_per_week=10,
                       weeks_available=12, team_size=2, goal="portfolio")
    assert p.available_hours == 240
    EvidenceItem(evidence_id="card_8f21#c2", card_id="card_8f21", quote="Export is slow",
                 source="hackernews", url="https://x", retrieved_at="2026-11-10")
    TraceRecord(run_id="run_90", step_id=12, parent_step=9, agent="competition_scorer",
                kind="tool_call", tool="search_kb", ts="2026-11-10T00:00:00Z")
    v = Verdict.model_validate(SPEC_VERDICT)
    assert v.verdict == "GO"


def test_score_without_evidence_rejected():
    with pytest.raises(ValidationError):
        DimensionScore(dimension="risk", score=3, confidence=0.5)


def test_abstain_is_allowed():
    assert DimensionScore(dimension="risk", score=None, reason="no evidence").abstained


def test_bad_values_rejected():
    with pytest.raises(ValidationError):
        DimensionScore(dimension="risk", score=6, evidence_ids=["card_a#c0"])
    with pytest.raises(ValidationError):
        DimensionScore(dimension="risk", score=3, evidence_ids=["not-an-id"])
    with pytest.raises(ValidationError):
        StudentProfile(user_id="u", hours_per_week=10, weeks_available=1, team_size=0, goal="startup")


def test_spec_dimension_score_parses():
    d = DimensionScore.model_validate({
        "dimension": "demand_pain", "score": 3.5, "confidence": 0.7,
        "evidence_ids": ["card_8f21#c2", "card_77a1#c0"],
        "features": {"n_sources": 4, "trend_growth": 0.31},
        "reason": "cites ids", "rubric_version": "demand_pain@v3", "model": "scorer-lora@v2"})
    assert not d.abstained


def test_bad_card_and_evidence_ids_rejected():
    with pytest.raises(ValidationError):
        IdeaCard(id="8f21", name="x", summary="x", source="hn", url="u", fetched_at="2026-11-10", text="t")
    with pytest.raises(ValidationError):
        EvidenceItem(evidence_id="card_8f21", card_id="card_8f21", quote="q", source="hn",
                     url="u", retrieved_at="x")
