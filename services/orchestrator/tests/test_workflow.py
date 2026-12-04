"""State-machine tests with fake downstream services (no model, no network)."""
import asyncio
import json

import httpx
import pytest

from common.schemas.run import StartRun
from services.orchestrator.src import workflow
from services.orchestrator.src.workflow import Run

DIMS = ["demand_pain", "competition", "differentiation", "feasibility", "learning", "risk"]
SCORES = [{"dimension": d, "score": 3.5, "confidence": 0.7, "evidence_ids": ["card_aa#c0"], "features": {},
           "reason": f"{d} reason", "rubric_version": f"{d}@v1", "model": "m"} for d in DIMS]
SCORED = {"scores": SCORES, "gate_inputs": {"n_sources": 3, "n_platforms": 2, "estimated_effort_hours": 100,
                                            "risk_blockers": [], "duplicate_product": None},
          "evidence": [{"evidence_id": "card_aa#c0", "card_id": "card_aa", "quote": "q", "source": "hackernews",
                        "url": "https://x", "retrieved_at": "t"}], "usage": {"cost_usd": 0.001, "tokens": 5000}}


def verdict_for(req):
    return {"idea_id": req["idea_id"], "version": req["version"], "run_id": req["run_id"], "verdict": "GO",
            "stability": "STABLE", "score": 72.0, "confidence": 0.7, "gates": {},
            "weights": {d: 1 for d in DIMS}, "thresholds": {"T_go": 70, "T_no": 50, "floor": 1.5},
            "scores": req["scores"], "weakest_dimension": "competition", "sensitivity": {"runs": 14, "flipped": 0},
            "versions": {"engine": "m11@v1", "rubrics": "r1", "profile_weights": "w1"}}


def fake(budget_allowed=True, validators_status=200, calls=None):
    def h(req: httpx.Request) -> httpx.Response:
        p = req.url.path
        body = json.loads(req.content) if req.content else None
        if calls is not None:
            calls.append(p)
        if p == "/score_all":
            return httpx.Response(validators_status, json=SCORED if validators_status == 200 else {})
        if p == "/skeptic":
            return httpx.Response(200, json={"objections": [
                {"dimension": "competition", "claim": "Anki exists", "accepted": True, "evidence_ids": ["card_aa#c0"]},
                {"dimension": "risk", "claim": "made up", "accepted": False, "evidence_ids": []}]})
        if p == "/verdict":
            assert len(body["challenges"]) == 2
            return httpx.Response(200, json=verdict_for(body))
        if p == "/budget/check":
            return httpx.Response(200, json={"allowed": budget_allowed, "needs_approval": not budget_allowed,
                                             "exceeded": [] if budget_allowed else ["cost_usd"]})
        if p == "/generate":
            return httpx.Response(200, json={"ideas": [{"title": "A", "text": "idea a " * 12},
                                                       {"title": "B", "text": "idea b " * 12}],
                                             "dropped": [{"title": "C"}], "rounds": 2, "usage": {"cost_usd": 0.01}})
        return httpx.Response(201, json={})
    return httpx.AsyncClient(transport=httpx.MockTransport(h))


def start(kind="validate", text="A flashcard app where teachers publish shared decks per course for students",
          skills=("python",), run_id="run_1"):
    return StartRun.model_validate({
        "run_id": run_id, "type": kind, "user_id": "u", "rubrics_version": "r1",
        "profile": {"user_id": "u", "skills": list(skills), "hours_per_week": 10, "weeks_available": 12,
                    "team_size": 2, "goal": "portfolio"},
        "idea": {"idea_id": "idea_1", "version": 1, "title": "Decks", "text": text} if kind == "validate" else None})


@pytest.fixture(autouse=True)
def clear_cache():
    workflow.SCORE_CACHE.clear()


@pytest.mark.asyncio
async def test_validate_happy_path_produces_card():
    run = Run(start(), fake())
    await run.run()
    s = run.state
    assert s.status == "completed" and s.cards[0].verdict.verdict == "GO"
    assert s.cards[0].request.gate_inputs.n_sources == 3 and s.cards[0].evidence
    steps = [e["step"] for e in run.events if e["message"].startswith("step ")]
    assert steps == ["INTAKE", "BUDGET", "SCORE", "CHALLENGE", "VERDICT"]
    assert s.spend_usd > 0


@pytest.mark.asyncio
async def test_rerun_reuses_scores():
    calls: list = []
    await Run(start(run_id="a"), fake(calls=calls)).run()
    run = Run(start(run_id="b"), fake(calls=calls))
    await run.run()
    assert calls.count("/score_all") == 1 and run.state.cache_hit


@pytest.mark.asyncio
async def test_short_idea_asks_clarifying_question():
    run = Run(start(text="flashcards"), fake())
    task = asyncio.create_task(run.run())
    await asyncio.sleep(0.05)
    assert run.state.status == "waiting_answer" and run.state.question
    run.answer.set_result("University students revising for exams who cannot share decks with classmates")
    await task
    assert run.state.status == "completed" and "University students" in run.state.cards[0].text


@pytest.mark.asyncio
async def test_over_budget_waits_for_approval_then_continues():
    run = Run(start(), fake(budget_allowed=False))
    task = asyncio.create_task(run.run())
    await asyncio.sleep(0.05)
    assert run.state.status == "waiting_approval" and run.state.approval.action == "validate"
    run.approval.set_result(True)
    await task
    assert run.state.status == "completed"


@pytest.mark.asyncio
async def test_declined_budget_stops_run():
    run = Run(start(), fake(budget_allowed=False))
    task = asyncio.create_task(run.run())
    await asyncio.sleep(0.05)
    run.approval.set_result(False)
    await task
    assert run.state.status == "failed" and "declined" in run.state.error


@pytest.mark.asyncio
async def test_downstream_failure_fails_run_visibly(monkeypatch):
    monkeypatch.setattr(asyncio, "sleep", _nosleep)
    run = Run(start(), fake(validators_status=503))
    await run.run()
    assert run.state.status == "failed" and run.state.error.startswith("SCORE")


@pytest.mark.asyncio
async def test_discover_validates_each_surviving_idea():
    run = Run(start(kind="discover"), fake())
    await run.run()
    assert run.state.status == "completed" and [c.title for c in run.state.cards] == ["A", "B"]


_real_sleep = asyncio.sleep


async def _nosleep(t):
    await _real_sleep(0)
