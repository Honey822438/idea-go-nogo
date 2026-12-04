# Agents and AgenticOps (M3, M8, M9, M5 proxy, evaluation jobs) — Person A

## Agent design
- **Orchestrator (M3)** is an explicit state machine, not a free-running agent:
  - Validate: profile check → retrieval → 4 scorers → critic (M12) → verdict (M11) → sensitivity/what-if.
  - Discover: profile → niches/gaps (M7) → generate (M8) → skeptic debate → validate the top ideas.
  - It streams progress over SSE and pauses for approval when a budget would be exceeded.
- **Scorers (M9)**: Demand & Pain, Competition & Differentiation, Feasibility, and Risk. Each is one bounded call. Its score combines:
  - computed features (number of sources, platforms, complaint count, recency share), produced by code;
  - a model judgment that applies a versioned rubric (`rubrics/*.yaml`, bundle `r1`).
  - Output is validated with Pydantic and retried once on invalid JSON. Cited ids are checked against the retrieved chunks.
  - A dimension without valid evidence **abstains** (`score: null`) instead of guessing.
- **Ideation (M8)**: a generator/skeptic debate capped at **3 rounds**. Ideas that copy an existing product, or that don't fit the student's available hours, are rejected.
- **The LLM never decides the verdict.** M11 is deterministic Python over the scores and gate inputs.

## LLM access (DDR-004)
Every model call goes through M5 `POST /llm`, so keys live in exactly one Secret.
- The ordered provider chain is: Groq `openai/gpt-oss-120b` → Gemini (OpenAI-compatible endpoint).
- Fallback happens only on 429/5xx/timeout. M5 honours `retry-after`, and a malformed model reply is returned as 422 so the caller retries.
- M5 records tokens, cost, latency, errors and fallbacks per call (`GET /metrics`).

## Observability and control
- **Traces**: every agent step, tool call and LLM call writes a trace record to M13 (run id, agent, kind, input/output summary, tokens, cost, latency, error, retries). Writes are best-effort, so tracing never breaks a run.
- **Budgets**: before each step, M3 checks tokens, pages, steps and cost against the run's caps from M13. Over budget, the run stops and asks the user for approval.
- **Replay** (`jobs/evaluation/replay.py <run_id>`): re-runs a stored run from its trace, feeding the recorded model outputs back in. The verdict can then be reproduced and debugged without model calls or cost.
- **Evaluation Job** (`jobs/evaluation/run_eval.py`): a Kubernetes Job plus a nightly CronJob. It runs:
  - retrieval recall@5 and MRR;
  - behaviour tests (abstains without evidence; never cites ids that weren't retrieved; never invents a competitor);
  - the labelled set of 30 ideas → a confusion matrix, with **false GOs reported separately** because they are the costly error.
- **Drift report** (`jobs/evaluation/drift.py`): compares today's score distributions, abstention rate, KB freshness and source mix with the stored baseline, and flags changes above a threshold.

## Results (fill in)
| Metric | Value |
|---|---|
| Labelled-set accuracy (before / after threshold tuning) | `TODO` / `TODO` |
| False GOs (before / after) | `TODO` / `TODO` |
| Mean tokens and cost per Validate run | ~5–6k tokens, ~$0.0015 (`TODO`: confirm from `/metrics`) |
| Abstention rate per dimension | `TODO` |

[Screenshot placeholders: live run SSE view, trace list for one run, budget approval prompt, eval Job logs, drift report]

## Problems met and fixes
- **Rate limits.** The free tier caps each model at 8k tokens/min and 200k tokens/day, so parallel scorers hit 429s. Fixes:
  - M5 honours `retry-after`;
  - a provider chain with Gemini;
  - bulk jobs are kept off the live path.
- **Model citing bare card ids.** The model sometimes cited `card_x` instead of `card_x#c0`. The scorer now maps a bare card id to that card's retrieved chunk and drops anything not retrieved.
- **KB model-loading race on cold start.** Fixed with a lock and a warm-up step before `/ready`.
