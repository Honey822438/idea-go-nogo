import json

import httpx
import pytest

from eval.labelled.confusion import matrix
from jobs.evaluation.replay import ReplayCtx
from jobs.evaluation.run_eval import behaviour


def test_matrix_counts_false_go_separately():
    r = matrix([("GO", "GO"), ("NO-GO", "GO"), ("PIVOT", "GO"), ("GO", "NO-GO"), ("NO-GO", "NO-GO")])
    assert r["n"] == 5 and r["agreement"] == 0.4 and r["false_go"] == 2 and r["false_no_go"] == 1
    assert r["matrix"]["NO-GO"]["GO"] == 1


def test_behaviour_checks():
    state = {"status": "completed", "spend_usd": 0.002, "cards": [{"verdict": {"scores": [
        {"score": 3, "evidence_ids": ["card_a#c0"]}, {"score": None, "evidence_ids": []}]}}]}
    b = behaviour(state, [{"tool": "search_kb"}])
    assert all(b.values())


@pytest.mark.asyncio
async def test_replay_ctx_returns_recorded_results_in_order():
    trace = [{"ts": "1", "kind": "tool_call", "tool": "search_kb", "agent": "risk_scorer",
              "output": json.dumps(["card_a#c0"])},
             {"ts": "2", "kind": "llm_call", "agent": "risk_scorer", "output": "{\"x\": 1}"}]

    def h(req):
        if req.url.path.startswith("/evidence/"):
            return httpx.Response(200, json={"evidence_id": "card_a#c0", "card_id": "card_a", "quote": "q",
                                             "source": "github", "url": "u"})
        return httpx.Response(200, json={"name": "A", "published_at": "2026-01-01"})
    ctx = ReplayCtx("r", trace, httpx.AsyncClient(transport=httpx.MockTransport(h)))
    items = await ctx.search("risk_scorer", "anything")
    assert items[0]["evidence_id"] == "card_a#c0" and items[0]["date"] == "2026-01-01"
    assert (await ctx.llm("risk_scorer", "s", "u"))["content"] == "{\"x\": 1}"
    with pytest.raises(ValueError):
        await ctx.llm("risk_scorer", "s", "u")
