"""M10: fine-tuned rubric scorer with schema check, one retry, and logged hosted fallback."""
import os
import time
from typing import Any

import httpx

from agentlib.clients import Ctx, evidence_block, parse_json
from common.schemas import DimensionScore

FT_MODEL_URL = os.getenv("FT_MODEL_URL", "")  # llama.cpp / Ollama OpenAI-compatible server, e.g. http://ft-model:8080
FT_MODEL_NAME = os.getenv("FT_MODEL_NAME", "scorer-lora@v1")
HOSTED_NAME = "hosted:" + os.getenv("LLM_MODEL", "openai/gpt-oss-120b")
# Zero-shot models (hosted fallback, base model) are not trained on the output format, so they get it spelled out.
# The fine-tuned model sees exactly the training prompt.
SHAPE = ('\nReply with one JSON object exactly in this shape: {"score": number 0-5 in steps of 0.5, or null to '
         'abstain, "confidence": number 0-1, "evidence_ids": ["card_<id>#c<n>", ...] copied exactly from the '
         'EVIDENCE brackets, "reason": "one or two sentences citing the ids"}')
STATS = {"scores": 0, "ft_ok": 0, "ft_invalid": 0, "ft_unavailable": 0, "fallbacks": 0, "abstained": 0}


def prompt(dim: str, rubric_version: str, rubric_text: str, idea: str, items: list[dict[str, Any]],
           profile_line: str = "") -> tuple[str, str]:
    """Same format as the training data (jobs/finetune/make_dataset.py)."""
    system = (f"Score the idea on {dim} using rubric {rubric_version}. Cite only evidence ids given. "
              f"Abstain (score null) without evidence. Reply with JSON only.\n{rubric_text}")
    user = f"IDEA: {idea}\n{profile_line}EVIDENCE:\n{evidence_block(items)}"
    return system, user


def validate(dim: str, raw: dict[str, Any], allowed: set[str], rubric_version: str, model: str) -> DimensionScore:
    ids = [str(i).strip(" []") for i in raw.get("evidence_ids") or []]
    ids = [i for i in dict.fromkeys(ids) if i in allowed]
    score = raw.get("score")
    if score is None or not ids:
        return DimensionScore(dimension=dim, score=None, confidence=0.0, reason=str(raw.get("reason", ""))[:600],
                              rubric_version=rubric_version, model=model)
    return DimensionScore(dimension=dim, score=max(0.0, min(5.0, round(float(score) * 2) / 2)),
                          confidence=max(0.0, min(1.0, float(raw.get("confidence", 0.5)))), evidence_ids=ids,
                          reason=str(raw.get("reason", ""))[:600], rubric_version=rubric_version, model=model)


async def call_ft(ctx: Ctx, system: str, user: str) -> str:
    t0 = time.monotonic()
    r = await ctx.client.post(f"{FT_MODEL_URL}/v1/chat/completions", timeout=60, json={
        "model": FT_MODEL_NAME, "temperature": 0, "max_tokens": 400,
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]})
    r.raise_for_status()
    d = r.json()
    u = d.get("usage", {})
    content = d["choices"][0]["message"]["content"]
    await ctx.trace("scorer_ft", "llm_call", input=user[-1500:], output=content, model=FT_MODEL_NAME,
                    tokens_in=u.get("prompt_tokens", 0), tokens_out=u.get("completion_tokens", 0),
                    latency_ms=round((time.monotonic() - t0) * 1000))
    return content


async def score(ctx: Ctx, dim: str, rubric_version: str, rubric_text: str, idea: str,
                items: list[dict[str, Any]], profile_line: str = "") -> DimensionScore:
    STATS["scores"] += 1
    rv = rubric_version
    if not items:
        STATS["abstained"] += 1
        return DimensionScore(dimension=dim, score=None, confidence=0.0, reason="no evidence",
                              rubric_version=rv, model=FT_MODEL_NAME)
    allowed = {i["evidence_id"] for i in items}
    system, user = prompt(dim, rv, rubric_text, idea, items, profile_line)
    why = "fine-tuned model not configured"
    if FT_MODEL_URL:
        for attempt in range(2):  # invalid -> retry once
            try:
                out = validate(dim, parse_json(await call_ft(ctx, system, user)), allowed, rv, FT_MODEL_NAME)
                STATS["ft_ok"] += 1
                return out
            except (ValueError, KeyError, TypeError) as e:
                STATS["ft_invalid"] += 1
                why = f"invalid output: {str(e)[:100]}"
            except httpx.HTTPError as e:
                STATS["ft_unavailable"] += 1
                why = f"unavailable: {type(e).__name__}"
                break
    STATS["fallbacks"] += 1
    await ctx.trace("scorer", "decision", input=f"{dim} fallback to hosted", error=f"fallback: {why}")
    try:
        out = await ctx.llm("scorer_hosted", system + SHAPE, user, max_tokens=1200)
        return validate(dim, parse_json(out["content"]), allowed, rv, HOSTED_NAME)
    except (ValueError, KeyError, TypeError, httpx.HTTPError) as e:
        STATS["abstained"] += 1
        return DimensionScore(dimension=dim, score=None, confidence=0.0, reason=f"scoring failed: {e}"[:300],
                              rubric_version=rv, model=HOSTED_NAME)

