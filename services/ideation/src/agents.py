"""M8: Gap Analyst, Ideator and Skeptic debate (max 3 rounds); M12 critic keeps only evidence-backed objections."""
import json
import os
from typing import Any

import httpx

from agentlib.clients import EVIDENCE_IS_DATA, Ctx, evidence_block, parse_json
from common.schemas import StudentProfile

CRITIC_URL = os.getenv("CRITIC_URL", "http://critic:8000")
ANALYST_URL = os.getenv("ANALYST_URL", "http://analyst:8000")
MAX_ROUNDS = 3
DIMS = ["demand_pain", "competition", "differentiation", "feasibility", "risk", "learning"]


def _profile_line(p: StudentProfile) -> str:
    return (f"skills={p.skills}, hours_per_week={p.hours_per_week}, weeks={p.weeks_available}, "
            f"team_size={p.team_size}, compute={p.compute}, goal={p.goal}, interests={p.interests}, "
            f"available_hours={p.hours_per_week * p.weeks_available * p.team_size:.0f}")


async def gap_analyst(ctx: Ctx, profile: StudentProfile, niche: str | None) -> list[dict[str, Any]]:
    """Complaints / missing features for the niche: analyst gaps first, KB search as fallback."""
    items: list[dict[str, Any]] = []
    try:
        r = await ctx.client.get(f"{ANALYST_URL}/gaps", params={"niche": niche or "", "limit": 6}, timeout=10)
        r.raise_for_status()
        for g in r.json().get("gaps", []):
            items += g.get("evidence", [])
        await ctx.trace("gap_analyst", "tool_call", tool="analyst_gaps", input=niche or "", output=len(items))
    except httpx.HTTPError as e:
        await ctx.trace("gap_analyst", "tool_call", tool="analyst_gaps", error=type(e).__name__)
    topics = [niche] if niche else (profile.interests or ["students"])
    for t in topics[:3]:
        items += await ctx.search("gap_analyst", f"{t} problem missing feature looking for alternative frustrating",
                                  k=6)
    seen: dict[str, dict[str, Any]] = {}
    for it in items:
        seen.setdefault(it["card_id"], it)
    return list(seen.values())[:14]


IDEATOR = """You are the Ideator. Propose {n} distinct project ideas for this student.
Each idea must address a gap (complaint or missing feature) shown in the EVIDENCE and cite those evidence ids.
Ideas must fit the student's hours, skills and compute, and must NOT be a renamed copy of a product in the evidence.
{data_rule}
Reply JSON only: {{"ideas": [{{"title": "...", "text": "2-3 sentences: who, what problem, what is built",
"gap_evidence_ids": ["card_x#c0"], "why_fits_student": "..."}}]}}"""

SKEPTIC = """You are the Skeptic. Argue AGAINST each idea using ONLY the EVIDENCE (existing competitors,
weak demand, too big for the student's hours, risks). Each objection must cite evidence ids that support it.
Mark fatal=true only if the idea should be dropped (e.g. a direct free competitor already does exactly this).
{data_rule}
Reply JSON only: {{"objections": [{{"idea_index": 0, "dimension": one of {dims}, "claim": "...",
"evidence_ids": ["card_x#c0"], "fatal": false}}]}}"""


async def ideator(ctx: Ctx, profile: StudentProfile, gaps: list[dict[str, Any]], n: int,
                  feedback: str = "") -> list[dict[str, Any]]:
    allowed = {g["evidence_id"] for g in gaps}
    out = await ctx.llm("ideator", IDEATOR.format(n=n, data_rule=EVIDENCE_IS_DATA),
                        f"STUDENT: {_profile_line(profile)}\n{feedback}\nEVIDENCE:\n<evidence>\n"
                        f"{evidence_block(gaps)}\n</evidence>", max_tokens=2000)
    ideas = []
    for i in parse_json(out["content"]).get("ideas", [])[:n]:
        ids = [e for e in i.get("gap_evidence_ids", []) if e in allowed]
        if ids and i.get("title") and i.get("text"):  # every idea cites its gap evidence, else dropped
            ideas.append({"title": str(i["title"])[:120], "text": str(i["text"])[:800], "gap_evidence_ids": ids,
                          "why_fits_student": str(i.get("why_fits_student", ""))[:300]})
    return ideas


async def critic_check(ctx: Ctx, objections: list[dict[str, Any]], evidence: dict[str, dict[str, Any]]) -> list[bool]:
    """M12 keeps only objections backed by the cited evidence."""
    if not objections:
        return []
    claims = [{"claim": o["claim"], "evidence_ids": o["evidence_ids"],
               "evidence": [{k: evidence[e][k] for k in ("evidence_id", "card_id", "quote", "source", "url",
                                                         "retrieved_at")} for e in o["evidence_ids"] if e in evidence]}
              for o in objections]
    try:
        r = await ctx.client.post(f"{CRITIC_URL}/check", json={"claims": claims}, timeout=20)
        r.raise_for_status()
        res = [x["supported"] for x in r.json()["results"]]
    except httpx.HTTPError as e:  # critic down: keep only objections whose ids exist (weaker check)
        res = [bool(o["evidence_ids"]) for o in objections]
        await ctx.trace("critic", "tool_call", tool="critic_check", error=type(e).__name__)
    await ctx.trace("critic", "decision", tool="critic_check", input=[o["claim"][:80] for o in objections],
                    output=res)
    return res


async def skeptic(ctx: Ctx, profile: StudentProfile, ideas: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Objections per idea, each checked by the critic. Returns objections with accepted flag."""
    evidence: dict[str, dict[str, Any]] = {}
    blocks = []
    for n, idea in enumerate(ideas):
        items = await ctx.search("skeptic", idea["text"], k=5)
        for it in items:
            evidence.setdefault(it["evidence_id"], it)
        blocks.append(f"IDEA {n}: {idea['title']} - {idea['text']}")
    if not evidence:
        return []
    out = await ctx.llm("skeptic", SKEPTIC.format(data_rule=EVIDENCE_IS_DATA, dims=DIMS),
                        f"STUDENT: {_profile_line(profile)}\n" + "\n".join(blocks) +
                        f"\nEVIDENCE:\n<evidence>\n{evidence_block(list(evidence.values()))}\n</evidence>",
                        max_tokens=2000)
    objs = []
    for o in parse_json(out["content"]).get("objections", []):
        ids = [e for e in o.get("evidence_ids", []) if e in evidence]
        idx = o.get("idea_index")
        if isinstance(idx, int) and 0 <= idx < len(ideas) and o.get("dimension") in DIMS and o.get("claim"):
            objs.append({"idea_index": idx, "dimension": o["dimension"], "claim": str(o["claim"])[:400],
                         "evidence_ids": ids, "fatal": bool(o.get("fatal"))})
    ok = await critic_check(ctx, objs, evidence)
    for o, s in zip(objs, ok):
        o["accepted"] = bool(s and o["evidence_ids"])
    return objs


async def debate(ctx: Ctx, profile: StudentProfile, niche: str | None, n: int) -> dict[str, Any]:
    gaps = await gap_analyst(ctx, profile, niche)
    if not gaps:
        return {"ideas": [], "rounds": 0, "dropped": [], "reason": "no gap evidence found"}
    survivors: list[dict[str, Any]] = []
    dropped: list[dict[str, Any]] = []
    feedback = ""
    rounds = 0
    for rounds in range(1, MAX_ROUNDS + 1):
        try:
            new = await ideator(ctx, profile, gaps, n - len(survivors), feedback)
        except ValueError:
            new = []
        if not new:
            break
        try:
            objs = await skeptic(ctx, profile, new)
        except ValueError:
            objs = []
        for i, idea in enumerate(new):
            mine = [o for o in objs if o["idea_index"] == i]
            idea["objections"] = [{k: v for k, v in o.items() if k != "idea_index"} for o in mine]
            fatal = [o for o in mine if o["fatal"] and o["accepted"]]
            (dropped if fatal else survivors).append(idea)
            if fatal:
                idea["dropped_because"] = fatal[0]["claim"]
        await ctx.trace("debate", "decision", input=f"round {rounds}",
                        output={"survivors": len(survivors), "dropped": len(dropped)})
        if len(survivors) >= n:
            break
        feedback = "These ideas were defeated with evidence, do not repeat them: " + json.dumps(
            [d["title"] + ": " + d["dropped_because"] for d in dropped])[:1500]
    return {"ideas": survivors[:n], "rounds": rounds, "dropped": dropped}
