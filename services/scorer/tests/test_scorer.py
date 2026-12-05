import json

import httpx
import pytest

from agentlib.clients import Ctx
from services.scorer.src import model

ITEMS = [{"evidence_id": "card_aa#c0", "card_id": "card_aa", "quote": "slow export", "source": "hackernews",
          "url": "https://x", "retrieved_at": "t"}]
GOOD = json.dumps({"score": 4, "confidence": 0.8, "evidence_ids": ["card_aa#c0"], "reason": "card_aa#c0"})


def ctx(ft_replies, hosted=GOOD, ft_status=200):
    ft = iter(ft_replies)
    seen = {"ft": 0, "hosted": 0, "fallback_traced": False}

    def h(req):
        p = req.url.path
        if p == "/v1/chat/completions":
            seen["ft"] += 1
            if ft_status != 200:
                return httpx.Response(ft_status)
            return httpx.Response(200, json={"choices": [{"message": {"content": next(ft)}}], "usage": {}})
        if p == "/llm":
            seen["hosted"] += 1
            return httpx.Response(200, json={"content": hosted, "model": "h", "tokens_in": 1, "tokens_out": 1,
                                             "cost_usd": 0.001, "latency_ms": 1})
        if p == "/trace" and "fallback" in req.content.decode():
            seen["fallback_traced"] = True
        return httpx.Response(201, json={})
    return Ctx("r", httpx.AsyncClient(transport=httpx.MockTransport(h))), seen


@pytest.fixture(autouse=True)
def ft_url(monkeypatch):
    monkeypatch.setattr(model, "FT_MODEL_URL", "http://ft")


@pytest.mark.asyncio
async def test_fine_tuned_answer_used():
    c, seen = ctx([GOOD])
    s = await model.score(c, "risk", "risk@v1", "r", "idea", ITEMS)
    assert s.score == 4 and s.model == model.FT_MODEL_NAME and seen["hosted"] == 0


@pytest.mark.asyncio
async def test_invalid_twice_falls_back_to_hosted_and_logs():
    c, seen = ctx(["nope", "still nope"])
    s = await model.score(c, "risk", "risk@v1", "r", "idea", ITEMS)
    assert seen["ft"] == 2 and seen["hosted"] == 1 and s.model.startswith("hosted") and seen["fallback_traced"]


@pytest.mark.asyncio
async def test_ft_down_falls_back_once():
    c, seen = ctx([], ft_status=503)
    s = await model.score(c, "risk", "risk@v1", "r", "idea", ITEMS)
    assert seen["ft"] == 1 and s.score == 4


@pytest.mark.asyncio
async def test_invented_id_means_abstain():
    c, _ = ctx([json.dumps({"score": 5, "confidence": 1, "evidence_ids": ["card_zz#c0"], "reason": "x"})])
    assert (await model.score(c, "risk", "risk@v1", "r", "idea", ITEMS)).score is None


@pytest.mark.asyncio
async def test_fallback_only_mode_without_model(monkeypatch):
    """Until the fine-tuned model exists (FT_MODEL_URL empty) every score comes from the hosted model, logged."""
    monkeypatch.setattr(model, "FT_MODEL_URL", "")
    before = model.STATS["fallbacks"]
    c, seen = ctx([])
    s = await model.score(c, "risk", "risk@v1", "r", "idea", ITEMS)
    assert seen["ft"] == 0 and seen["hosted"] == 1 and seen["fallback_traced"]
    assert s.score == 4 and s.model.startswith("hosted") and model.STATS["fallbacks"] == before + 1
