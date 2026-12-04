import json

import httpx
import pytest

from agentlib.clients import Ctx
from common.schemas import StudentProfile
from services.ideation.src import agents

P = StudentProfile(user_id="u", skills=["python"], hours_per_week=10, weeks_available=12, team_size=1,
                   goal="portfolio", interests=["education"])
ITEMS = [{"evidence_id": f"card_{c}#c0", "card_id": f"card_{c}", "quote": q, "source": "hackernews",
          "url": "https://x", "retrieved_at": "t", "name": c} for c, q in
         [("aa", "Export of flashcards is slow"), ("bb", "Anki already does shared decks for free")]]


def ctx_with(llm_replies, critic=lambda claims: [True] * len(claims)):
    replies = iter(llm_replies)
    calls = {"llm": 0}

    def h(req):
        p = req.url.path
        if p == "/search":
            return httpx.Response(200, json={"items": ITEMS})
        if p == "/gaps":
            return httpx.Response(503)
        if p == "/check":
            claims = json.loads(req.content)["claims"]
            return httpx.Response(200, json={"results": [{"claim": c["claim"], "supported": s, "why": ""}
                                                         for c, s in zip(claims, critic(claims))]})
        if p == "/llm":
            calls["llm"] += 1
            return httpx.Response(200, json={"content": next(replies), "model": "m", "tokens_in": 1,
                                             "tokens_out": 1, "cost_usd": 0, "latency_ms": 1})
        return httpx.Response(201, json={})
    return Ctx("r", httpx.AsyncClient(transport=httpx.MockTransport(h))), calls


IDEA = {"title": "DeckShare", "text": "Fast flashcard export for students", "gap_evidence_ids": ["card_aa#c0"]}
NOCITE = {"title": "Vague", "text": "Something", "gap_evidence_ids": ["card_zz#c9"]}


@pytest.mark.asyncio
async def test_ideas_without_real_gap_evidence_are_dropped():
    ctx, _ = ctx_with([json.dumps({"ideas": [IDEA, NOCITE]})])
    ideas = await agents.ideator(ctx, P, ITEMS, 2)
    assert [i["title"] for i in ideas] == ["DeckShare"]


@pytest.mark.asyncio
async def test_fatal_supported_objection_drops_idea_and_debate_is_bounded():
    fatal = {"objections": [{"idea_index": 0, "dimension": "competition", "claim": "Anki does this free",
                             "evidence_ids": ["card_bb#c0"], "fatal": True}]}
    replies = [json.dumps({"ideas": [IDEA]}), json.dumps(fatal)] * 5
    ctx, calls = ctx_with(replies)
    out = await agents.debate(ctx, P, None, 1)
    assert out["ideas"] == [] and len(out["dropped"]) == 3 and out["rounds"] == 3 and calls["llm"] == 6


@pytest.mark.asyncio
async def test_unsupported_objection_does_not_drop():
    fatal = {"objections": [{"idea_index": 0, "dimension": "competition", "claim": "made up",
                             "evidence_ids": ["card_bb#c0"], "fatal": True}]}
    ctx, _ = ctx_with([json.dumps({"ideas": [IDEA]}), json.dumps(fatal)], critic=lambda c: [False] * len(c))
    out = await agents.debate(ctx, P, None, 1)
    assert [i["title"] for i in out["ideas"]] == ["DeckShare"] and out["rounds"] == 1
    assert out["ideas"][0]["objections"][0]["accepted"] is False
