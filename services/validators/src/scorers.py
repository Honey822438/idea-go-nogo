"""M9: four scorers (Demand & Pain, Competition & Differentiation, Feasibility, Risk) -> six dimensions.

Score = computed features (code) + model judgment (LLM, applying the versioned rubric).
Every score must cite evidence ids that were retrieved for it; otherwise the dimension abstains.
"""
import asyncio
import json
import os
from datetime import date, timedelta
from typing import Any

import httpx

from agentlib.clients import EVIDENCE_IS_DATA, Ctx, evidence_block, parse_json
from common.schemas import DimensionScore, StudentProfile

from .rubrics import rubric_text, rubric_version

MODEL_NAME = os.getenv("SCORER_MODEL_NAME", "hosted:" + os.getenv("LLM_MODEL", "openai/gpt-oss-120b"))
SCORER_TIMEOUT_S = float(os.getenv("SCORER_TIMEOUT_S", "180"))


def features(items: list[dict[str, Any]]) -> dict[str, float]:
    cards = {i["card_id"]: i for i in items}
    recent = date.today() - timedelta(days=183)
    dated = [i for i in cards.values() if i.get("date")]
    complaint_words = ("slow", "broken", "hate", "wish", "missing", "frustrat", "looking for", "alternative",
                       "need", "problem", "can't", "cannot", "?")
    return {
        "n_sources": float(len(cards)),
        "n_platforms": float(len({i["source"] for i in cards.values()})),
        "complaint_count": float(sum(any(w in i["quote"].lower() for w in complaint_words) for i in cards.values())),
        "recent_share": round(sum(date.fromisoformat(i["date"]) >= recent for i in dated) / len(dated), 2)
        if dated else 0.0,
    }


def abstain(dim: str, reason: str) -> DimensionScore:
    return DimensionScore(dimension=dim, score=None, confidence=0.0, reason=reason,
                          rubric_version=rubric_version(dim), model=MODEL_NAME)


SYSTEM = """You are the {agent} scorer for a student project-idea validator.
Score ONLY with the rubric(s) below and ONLY from the EVIDENCE given. {data_rule}
Rules:
- Cite evidence ids exactly as written in square brackets, e.g. card_ab12#c0. Cite only ids that support the score.
- If the evidence does not let you judge a dimension, set its score to null (abstain).
- Never mention a product or competitor that is not in the EVIDENCE.
- Scores are numbers from 0 to 5 in steps of 0.5. confidence is 0-1.
{rubrics}
Reply with JSON only, shape:
{shape}"""


async def run_scorer(ctx: Ctx, agent: str, dims: list[str], idea: str, items: list[dict[str, Any]],
                     extra_user: str = "", extra_shape: str = "") -> tuple[list[DimensionScore], dict[str, Any]]:
    """Ask the model for the given dimensions; validate; retry once on invalid output; else abstain."""
    if not items:
        return [abstain(d, "no evidence found in the knowledge base") for d in dims], {}
    feats = features(items)
    allowed = {i["evidence_id"] for i in items}
    shape = '{"scores": {' + ", ".join(
        f'"{d}": {{"score": 0-5 or null, "confidence": 0-1, "evidence_ids": [...], "reason": "cites ids"}}'
        for d in dims) + "}" + extra_shape + "}"
    system = SYSTEM.format(agent=agent, data_rule=EVIDENCE_IS_DATA, rubrics="\n".join(rubric_text(d) for d in dims),
                           shape=shape)
    user = (f"IDEA: {idea}\n{extra_user}\nCOMPUTED FEATURES: {json.dumps(feats)}\n"
            f"EVIDENCE:\n<evidence>\n{evidence_block(items)}\n</evidence>")
    last_err = ""
    for attempt in range(2):
        try:
            out = await ctx.llm(agent, system, user + (f"\n\nYour previous reply was invalid: {last_err}. "
                                                       "Reply with valid JSON in the exact shape." if attempt else ""))
            obj = parse_json(out["content"])
            scores = [_to_score(d, obj.get("scores", {}).get(d), allowed, feats) for d in dims]
            return scores, obj
        except (ValueError, KeyError, TypeError) as e:
            last_err = str(e)[:200]
            await ctx.trace(agent, "decision", input="validate model output", error=f"invalid output: {last_err}",
                            retries=attempt)
        except httpx.HTTPError as e:
            return [abstain(d, f"model unavailable: {type(e).__name__}") for d in dims], {}
    return [abstain(d, f"model output invalid twice: {last_err}") for d in dims], {}


def _to_score(dim: str, raw: Any, allowed: set[str], feats: dict[str, float]) -> DimensionScore:
    if not isinstance(raw, dict):
        raise ValueError(f"missing dimension {dim}")
    cited = [str(i).strip(" []`'\"") for i in raw.get("evidence_ids") or []]
    by_card: dict[str, str] = {}
    for a in sorted(allowed):
        by_card.setdefault(a.split("#")[0], a)
    # A bare card id is mapped to that card's retrieved chunk; anything not retrieved is dropped.
    mapped = [i if i in allowed else by_card.get(i, "") for i in cited]
    ids = [i for i in dict.fromkeys(mapped) if i]
    s = raw.get("score")
    if s is None or not ids:
        why = "model abstained" if s is None else f"cited ids not in retrieved evidence: {cited[:3]}"
        return abstain(dim, f"{why}. {raw.get('reason', '')}"[:600])
    s = max(0.0, min(5.0, round(float(s) * 2) / 2))
    return DimensionScore(dimension=dim, score=s, confidence=max(0.0, min(1.0, float(raw.get("confidence", 0.5)))),
                          evidence_ids=ids, features=feats, reason=str(raw.get("reason", ""))[:600],
                          rubric_version=rubric_version(dim), model=MODEL_NAME)


async def demand(ctx: Ctx, idea: str, profile: StudentProfile) -> dict[str, Any]:
    items = await ctx.search("demand_scorer", f"{idea} problem complaint need frustration", k=8)
    scores, _ = await run_scorer(ctx, "demand_scorer", ["demand_pain"], idea, items)
    return {"scores": scores, "evidence": items}


async def competition(ctx: Ctx, idea: str, profile: StudentProfile) -> dict[str, Any]:
    items = await ctx.search("competition_scorer", idea, k=8)
    scores, obj = await run_scorer(
        ctx, "competition_scorer", ["competition", "differentiation"], idea, items,
        extra_shape=', "duplicate_of": "evidence id of a product this idea copies, or null"')
    dup = obj.get("duplicate_of")
    dup_name = next((i["name"] for i in items if i["evidence_id"] == dup), None) if dup else None
    return {"scores": scores, "evidence": items, "duplicate_product": dup_name}


async def feasibility(ctx: Ctx, idea: str, profile: StudentProfile) -> dict[str, Any]:
    items = await ctx.search("feasibility_scorer", f"{idea} built with stack open source", k=6)
    avail = profile.hours_per_week * profile.weeks_available * profile.team_size
    prof = (f"STUDENT PROFILE: skills={profile.skills}, hours_per_week={profile.hours_per_week}, "
            f"weeks={profile.weeks_available}, team_size={profile.team_size}, compute={profile.compute}, "
            f"goal={profile.goal}, interests={profile.interests}. AVAILABLE HOURS (computed) = {avail:.0f}.")
    scores, obj = await run_scorer(
        ctx, "feasibility_scorer", ["feasibility", "learning"], idea, items, extra_user=prof,
        extra_shape=', "estimated_effort_hours": number (hours for a minimal working version)')
    try:
        effort = max(0.0, float(obj.get("estimated_effort_hours")))
    except (TypeError, ValueError):
        effort = 0.0
    return {"scores": scores, "evidence": items, "estimated_effort_hours": effort}


async def risk(ctx: Ctx, idea: str, profile: StudentProfile) -> dict[str, Any]:
    items = await ctx.search("risk_scorer", f"{idea} privacy legal data security terms of service", k=6)
    scores, obj = await run_scorer(
        ctx, "risk_scorer", ["risk"], idea, items,
        extra_shape=', "risk_blockers": ["only show-stoppers: illegal, unsafe, or regulated without licence"]')
    blockers = [str(b)[:120] for b in obj.get("risk_blockers") or [] if b]
    return {"scores": scores, "evidence": items, "risk_blockers": blockers}


SCORERS = {"demand": demand, "competition": competition, "feasibility": feasibility, "risk": risk}
DIMS = {"demand": ["demand_pain"], "competition": ["competition", "differentiation"],
        "feasibility": ["feasibility", "learning"], "risk": ["risk"]}


async def score_all(ctx: Ctx, idea: str, profile: StudentProfile) -> dict[str, Any]:
    async def guarded(name: str) -> dict[str, Any]:
        try:
            return await asyncio.wait_for(SCORERS[name](ctx, idea, profile), SCORER_TIMEOUT_S)
        except (asyncio.TimeoutError, httpx.HTTPError) as e:
            await ctx.trace(f"{name}_scorer", "decision", error=f"scorer failed: {type(e).__name__}")
            return {"scores": [abstain(d, f"scorer {name} failed: {type(e).__name__}") for d in DIMS[name]],
                    "evidence": []}

    results = dict(zip(SCORERS, await asyncio.gather(*(guarded(n) for n in SCORERS))))
    evidence: dict[str, dict[str, Any]] = {}
    for r in results.values():
        for it in r["evidence"]:
            evidence.setdefault(it["evidence_id"], it)
    cited = {e for r in results.values() for s in r["scores"] for e in s.evidence_ids}
    cited_items = [evidence[e] for e in cited if e in evidence]
    gate_inputs = {
        "n_sources": len({i["card_id"] for i in cited_items}),
        "n_platforms": len({i["source"] for i in cited_items}),
        "estimated_effort_hours": results["feasibility"].get("estimated_effort_hours", 0.0),
        "risk_blockers": results["risk"].get("risk_blockers", []),
        "duplicate_product": results["competition"].get("duplicate_product"),
    }
    scores = [s for r in results.values() for s in r["scores"]]
    return {"scores": scores, "gate_inputs": gate_inputs,
            "evidence": [{k: v for k, v in i.items() if k in
                          ("evidence_id", "card_id", "quote", "source", "url", "retrieved_at")} for i in cited_items],
            "usage": ctx.usage.as_dict()}
