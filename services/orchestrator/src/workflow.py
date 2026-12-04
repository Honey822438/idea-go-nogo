"""M3: Validate and Discover as explicit, testable state machines.

Validate: INTAKE -> (CLARIFY) -> BUDGET -> SCORE -> CHALLENGE -> VERDICT -> DONE
Discover: BUDGET -> IDEATE (M8 debate, <=3 rounds) -> for each surviving idea: SCORE -> CHALLENGE -> VERDICT -> DONE
Every transition emits an event (SSE) and a trace record. Calls have timeouts and one retry on 5xx.
"""
import asyncio
import hashlib
import json
import os
from collections.abc import Awaitable, Callable
from typing import Any

import httpx

from agentlib.clients import Ctx
from common.schemas.run import ApprovalPrompt, RunState, StartRun, VerdictCard
from common.schemas.verdict import Objection, Verdict, VerdictRequest

VALIDATORS_URL = os.getenv("VALIDATORS_URL", "http://validators:8000")
IDEATION_URL = os.getenv("IDEATION_URL", "http://ideation:8000")
VERDICT_URL = os.getenv("VERDICT_URL", "http://verdict:8000")
AGENTOPS_URL = os.getenv("AGENTOPS_URL", "http://agentops:8000")
EST_VALIDATE_USD = float(os.getenv("EST_VALIDATE_USD", "0.002"))
EST_VALIDATE_TOKENS = int(os.getenv("EST_VALIDATE_TOKENS", "7000"))
DISCOVER_MAX_IDEAS = int(os.getenv("DISCOVER_MAX_IDEAS", "3"))
STEP_TIMEOUT_S = float(os.getenv("STEP_TIMEOUT_S", "300"))
MIN_IDEA_CHARS = 60

# Re-run only what changed: scores are cached by idea text + profile + rubric version.
SCORE_CACHE: dict[str, dict[str, Any]] = {}


class NeedsInput(Exception):
    pass


class Run:
    def __init__(self, req: StartRun, client: httpx.AsyncClient | None = None):
        self.req = req
        self.state = RunState(run_id=req.run_id, status="queued")
        self.events: list[dict[str, Any]] = []
        self.changed = asyncio.Condition()
        self.answer: asyncio.Future[str] | None = None
        self.approval: asyncio.Future[bool] | None = None
        self.ctx = Ctx(req.run_id, client)
        self.step = "INTAKE"

    async def emit(self, agent: str, kind: str, message: str, status: str | None = None, **extra: Any) -> None:
        if status:
            self.state.status = status  # type: ignore[assignment]
        self.state.spend_usd = round(self.ctx.usage.cost_usd, 6)
        ev = {"agent": agent, "kind": kind, "message": message, "cost_usd": self.state.spend_usd,
              "status": self.state.status, "step": self.step, **extra}
        async with self.changed:
            self.events.append(ev)
            self.changed.notify_all()

    async def goto(self, step: str) -> None:
        self.step = step
        await self.ctx.trace("orchestrator", "decision", input="transition", output=step)
        await self.emit("orchestrator", "decision", f"step {step}", status="running")

    async def call(self, method: str, url: str, body: Any = None, timeout: float = STEP_TIMEOUT_S) -> Any:
        for attempt in range(2):
            try:
                r = await self.ctx.client.request(method, url, json=body, timeout=timeout)
                if r.status_code < 500 or attempt == 1:
                    r.raise_for_status()
                    return r.json()
            except httpx.TransportError:
                if attempt == 1:
                    raise
            await asyncio.sleep(1)
        raise RuntimeError("unreachable")

    # ---- user interaction -------------------------------------------------------------------------
    async def ask(self, question: str) -> str:
        self.answer = asyncio.get_running_loop().create_future()
        self.state.question = question
        await self.emit("orchestrator", "decision", question, status="waiting_answer")
        ans = await self.answer
        self.state.question = None
        await self.emit("orchestrator", "decision", "answer received", status="running")
        return ans

    async def budget_gate(self, est_tokens: int, est_usd: float, action: str) -> None:
        """Ask M13 whether the next step fits the run budget; over budget -> stop and ask the user."""
        usage = {"tokens": self.ctx.usage.tokens + est_tokens, "pages": 0, "steps": self.ctx.usage.steps,
                 "cost_usd": round(self.ctx.usage.cost_usd + est_usd, 6)}
        try:
            st = await self.call("POST", f"{AGENTOPS_URL}/budget/check", {"run_id": self.req.run_id, "usage": usage},
                                 timeout=5)
        except (httpx.HTTPError, RuntimeError):
            await self.ctx.trace("orchestrator", "decision", tool="budget_check", error="agentops unreachable")
            return
        if st.get("allowed", True):
            return
        self.approval = asyncio.get_running_loop().create_future()
        self.state.approval = ApprovalPrompt(action=action, estimated_cost_usd=est_usd, message=(
            f"This step goes over the run budget ({', '.join(st.get('exceeded', []))}). Continue?"))
        await self.emit("orchestrator", "decision", self.state.approval.message, status="waiting_approval")
        ok = await self.approval
        self.state.approval = None
        if not ok:
            raise PermissionError("user declined the over-budget step")
        await self.call("POST", f"{AGENTOPS_URL}/budget/approve", {"run_id": self.req.run_id}, timeout=5)
        await self.emit("orchestrator", "decision", "approved", status="running")

    # ---- steps --------------------------------------------------------------------------------
    async def score(self, text: str) -> dict[str, Any]:
        key = hashlib.sha256(json.dumps([text, self.req.profile.model_dump(mode="json"),
                                         self.req.rubrics_version]).encode()).hexdigest()
        if key in SCORE_CACHE:
            await self.emit("validators", "tool_call", "scores reused (idea, profile and rubrics unchanged)",
                            cache_hit=True)
            self.state.cache_hit = True
            return SCORE_CACHE[key]
        await self.emit("validators", "tool_call", "4 scorers running in parallel")
        out = await self.call("POST", f"{VALIDATORS_URL}/score_all",
                              {"idea": text, "profile": self.req.profile.model_dump(mode="json"),
                               "run_id": self.req.run_id})
        self.ctx.usage.cost_usd += out.get("usage", {}).get("cost_usd", 0.0)
        self.ctx.usage.tokens += out.get("usage", {}).get("tokens", 0)
        n = sum(s["score"] is not None for s in out["scores"])
        await self.emit("validators", "tool_call", f"{n}/6 dimensions scored with evidence")
        SCORE_CACHE[key] = out
        return out

    async def challenge(self, title: str, text: str) -> list[Objection]:
        try:
            out = await self.call("POST", f"{IDEATION_URL}/skeptic", {
                "profile": self.req.profile.model_dump(mode="json"), "title": title, "text": text,
                "run_id": self.req.run_id})
        except (httpx.HTTPError, RuntimeError) as e:
            await self.emit("skeptic", "tool_call", f"challenge skipped: {type(e).__name__}")
            return []
        self.ctx.usage.cost_usd += out.get("usage", {}).get("cost_usd", 0.0)
        objs = [Objection(dimension=o["dimension"], claim=o["claim"], accepted=o["accepted"],
                          evidence_ids=o["evidence_ids"] if o["accepted"] else [])
                for o in out.get("objections", [])]
        kept = sum(o.accepted for o in objs)
        await self.emit("critic", "decision", f"{kept} of {len(objs)} objections backed by evidence")
        return objs

    async def verdict(self, idea_id: str, version: int, title: str, text: str) -> VerdictCard:
        await self.goto("SCORE")
        scored = await self.score(text)
        await self.goto("CHALLENGE")
        objections = await self.challenge(title, text)
        await self.goto("VERDICT")
        req = VerdictRequest(idea_id=idea_id, version=version, run_id=self.req.run_id, profile=self.req.profile,
                             scores=scored["scores"], gate_inputs=scored["gate_inputs"], challenges=objections,
                             rubrics_version=self.req.rubrics_version)
        v = Verdict.model_validate(await self.call("POST", f"{VERDICT_URL}/verdict", req.model_dump(mode="json")))
        await self.emit("verdict", "decision", f"{v.verdict} (score {v.score})")
        reason = next((s["reason"] for s in scored["scores"] if s["dimension"] == v.weakest_dimension), "") \
            if v.weakest_dimension else ""
        return VerdictCard(title=title, text=text, reason=reason or v.verdict, request=req, verdict=v,
                           evidence=scored["evidence"])

    # ---- workflows ----------------------------------------------------------------------------
    async def validate(self) -> None:
        idea = self.req.idea
        assert idea is not None
        text = idea.text
        await self.goto("INTAKE")
        # Clarify only when the answer changes the result.
        if len(text) < MIN_IDEA_CHARS:
            text += " " + await self.ask("Who exactly is the user, and what problem does it solve for them?")
        if not self.req.profile.skills:
            skills = await self.ask("Which skills does your team already have (comma separated)?")
            self.req.profile.skills = [s.strip() for s in skills.split(",") if s.strip()]
        await self.goto("BUDGET")
        await self.budget_gate(EST_VALIDATE_TOKENS, EST_VALIDATE_USD, "validate")
        card = await self.verdict(idea.idea_id, idea.version, idea.title, text)
        self.state.cards = [card]

    async def discover(self) -> None:
        await self.goto("BUDGET")
        await self.budget_gate(EST_VALIDATE_TOKENS * (DISCOVER_MAX_IDEAS + 1),
                               EST_VALIDATE_USD * (DISCOVER_MAX_IDEAS + 1), "discover")
        await self.goto("IDEATE")
        await self.emit("ideator", "llm_call", "Ideator, Gap Analyst and Skeptic debating (max 3 rounds)")
        out = await self.call("POST", f"{IDEATION_URL}/generate", {
            "profile": self.req.profile.model_dump(mode="json"), "niche": self.req.niche,
            "n": DISCOVER_MAX_IDEAS, "run_id": self.req.run_id})
        self.ctx.usage.cost_usd += out.get("usage", {}).get("cost_usd", 0.0)
        await self.emit("ideator", "decision",
                        f"{len(out['ideas'])} ideas survived, {len(out['dropped'])} dropped after {out['rounds']} rounds")
        cards = []
        for n, idea in enumerate(out["ideas"]):
            if n:
                await self.budget_gate(EST_VALIDATE_TOKENS, EST_VALIDATE_USD, f"validate idea {n + 1}")
            cards.append(await self.verdict(f"gen_{self.req.run_id}_{n}", 1, idea["title"], idea["text"]))
        rank = {"GO": 0, "PIVOT": 1, "INSUFFICIENT_EVIDENCE": 2, "NO-GO": 3}
        self.state.cards = sorted(cards, key=lambda c: (rank[c.verdict.verdict], -(c.verdict.score or 0)))

    async def run(self) -> None:
        try:
            await (self.validate() if self.req.type == "validate" else self.discover())
            self.step = "DONE"
            await self.emit("orchestrator", "decision", "run completed", status="completed")
        except PermissionError as e:
            self.state.error = str(e)
            await self.emit("orchestrator", "decision", str(e), status="failed")
        except Exception as e:  # noqa: BLE001 - any failure ends the run with a visible error
            self.state.error = f"{self.step}: {type(e).__name__}: {str(e)[:300]}"
            await self.ctx.trace("orchestrator", "decision", error=self.state.error)
            await self.emit("orchestrator", "decision", self.state.error, status="failed")


Factory = Callable[[StartRun], Run]
Runner = Callable[[Run], Awaitable[None]]
