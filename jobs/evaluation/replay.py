"""Replay a stored run with its RECORDED tool results and model replies (no LLM calls, no cost).

Rebuilds the M9 scoring from the M13 trace (search_kb ids -> evidence from the KB, llm_call outputs in order
per agent), sends the same VerdictRequest inputs to M11 and checks that the verdict is reproduced.

Usage: python jobs/evaluation/replay.py eval/runs/<run_id>.json        (file written by run_eval.py)
       python jobs/evaluation/replay.py --run-id <id>                  (fetches state + trace live)
Env: KB_URL, VERDICT_URL, ORCHESTRATOR_URL, AGENTOPS_URL
"""
import argparse
import asyncio
import json
import os
import sys
from collections import defaultdict, deque
from pathlib import Path
from typing import Any

import httpx

sys.path[:0] = ["services", "."]
from agentlib.clients import Ctx  # noqa: E402
from common.schemas import StudentProfile  # noqa: E402
from services.validators.src import scorers  # noqa: E402

KB = os.getenv("KB_URL", "http://kb:8000")
VERDICT = os.getenv("VERDICT_URL", "http://verdict:8000")
ORCH = os.getenv("ORCHESTRATOR_URL", "http://orchestrator:8000")
AGENTOPS = os.getenv("AGENTOPS_URL", "http://agentops:8000")


class ReplayCtx(Ctx):
    """A Ctx whose search and llm return what was recorded, in the same order, per agent."""

    def __init__(self, run_id: str, trace: list[dict[str, Any]], client: httpx.AsyncClient):
        super().__init__(run_id, client)
        self.trace_on = False
        self.searches: dict[str, deque] = defaultdict(deque)
        self.replies: dict[str, deque] = defaultdict(deque)
        for t in sorted(trace, key=lambda t: t["ts"]):
            if t["kind"] == "tool_call" and t.get("tool") == "search_kb" and not t.get("error"):
                self.searches[t["agent"]].append(json.loads(t["output"] or "[]"))
            elif t["kind"] == "llm_call" and not t.get("error"):
                self.replies[t["agent"]].append(t["output"])
        self.cards: dict[str, dict[str, Any]] = {}

    async def search(self, agent: str, query: str, k: int = 8, **filters: Any) -> list[dict[str, Any]]:
        ids = self.searches[agent].popleft() if self.searches[agent] else []
        items = []
        for eid in ids:
            ev = (await self.client.get(f"{KB}/evidence/{eid}")).json()
            cid = ev["card_id"]
            if cid not in self.cards:
                self.cards[cid] = (await self.client.get(f"{KB}/cards/{cid}")).json()
            items.append({**ev, "quote": ev["quote"][:400], "retrieved_at": "replay", "name": self.cards[cid]["name"],
                          "date": self.cards[cid]["published_at"]})
        return items

    async def llm(self, agent: str, system: str, user: str, max_tokens: int = 1500) -> dict[str, Any]:
        if not self.replies[agent]:
            raise ValueError(f"no recorded reply left for {agent}")
        return {"content": self.replies[agent].popleft(), "model": "replay", "tokens_in": 0, "tokens_out": 0,
                "cost_usd": 0.0, "latency_ms": 0}


async def replay(saved: dict[str, Any]) -> dict[str, Any]:
    card = saved["state"]["cards"][0]
    req = card["request"]
    async with httpx.AsyncClient(timeout=60) as c:
        ctx = ReplayCtx(saved["state"]["run_id"], saved["trace"], c)
        out = await scorers.score_all(ctx, card["text"], StudentProfile.model_validate(req["profile"]))
        new_req = {**req, "scores": [s.model_dump(mode="json") for s in out["scores"]],
                   "gate_inputs": out["gate_inputs"]}
        v = (await c.post(f"{VERDICT}/verdict", json=new_req)).raise_for_status().json()
    old = card["verdict"]
    same_scores = [(s["dimension"], s["score"]) for s in sorted(old["scores"], key=lambda s: s["dimension"])] == \
        [(s["dimension"], s["score"]) for s in sorted(v["scores"], key=lambda s: s["dimension"])]
    return {"run_id": saved["state"]["run_id"], "original": {"verdict": old["verdict"], "score": old["score"]},
            "replayed": {"verdict": v["verdict"], "score": v["score"]},
            "reproduced": old["verdict"] == v["verdict"] and old["score"] == v["score"], "same_scores": same_scores}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("file", nargs="?")
    ap.add_argument("--run-id")
    a = ap.parse_args()
    if a.file:
        saved = json.loads(Path(a.file).read_text())
    else:
        with httpx.Client(timeout=30) as c:
            saved = {"state": c.get(f"{ORCH}/runs/{a.run_id}").json(),
                     "trace": c.get(f"{AGENTOPS}/runs/{a.run_id}/trace").json()}
    print(json.dumps(asyncio.run(replay(saved)), indent=2))


if __name__ == "__main__":
    main()
