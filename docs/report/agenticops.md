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

## Worked example: live run `live-013305`
The idea was "A note-taking app that reliably syncs markdown notes offline between Linux, Windows and Android for university students". The profile was python/react, 10 h/week × 12 weeks × 2 people, goal portfolio.

The M13 trace has 16 records: 6 decisions, 5 tool calls and 5 LLM calls. The orchestrator moves INTAKE → BUDGET → SCORE → CHALLENGE → VERDICT.

| Step | Agent | What happened | Tokens in | Latency |
|---|---|---|---|---|
| search_kb ×4 | 4 scorers (parallel) | hybrid search; 6–8 evidence ids each | 0 | 6.4–7.6 s (first query, cold reranker) |
| llm_call ×4 | demand, competition, feasibility, risk | rubric scoring as JSON, ids checked | 1,001–1,314 | 0.7–1.0 s |
| search_kb + llm_call | skeptic (M8) | 4 objections against the scores | 734 | 0.7 s |
| critic_check | critic (M12) | 2 objections accepted (cited evidence), 2 rejected (no evidence) | 0 | – |
| verdict | M11 (no LLM) | deterministic decision | 0 | – |

Scores after the accepted challenges:

| Dimension | Score |
|---|---|
| Demand & pain | 3.5 |
| Competition | 1.5 |
| Differentiation | 4.0 |
| Feasibility | 4.0 |
| Risk | 3.0 |
| Learning | 3.5 |

All four gates pass (8 sources, 3 platforms, 180 estimated hours against 240 available). The result is **PIVOT, score 67.0** (T_go = 70), confidence 0.82, stability **BORDERLINE**. The weakest dimension is competition, and +1 on competition would flip the verdict to GO. The card explains why (the competitors found in the evidence) and lists what would make it a GO.

## Results
| Metric | Value |
|---|---|
| Labelled-set agreement, 25 ideas (before / after threshold tuning) | 0.20 / 0.20 |
| False GOs (before / after) | 2 (lab_05, lab_24) / 0 |
| Tokens and cost per Validate run (live-013305) | 5,342 in + 1,352 out = 6,694 tokens, $0.0016, 11.4 s wall time |
| Mean cost per run (M13 `/metrics`, 5 runs) | $0.0014 |
| LLM calls through M5 in the session (`/metrics`) | 105 calls, 0 errors, 0 fallbacks, $0.030 in total |
| Abstention rate per dimension (25 cached labelled runs) | demand 44%, competition 28%, differentiation 48%, feasibility 32%, risk 32%, learning 32%; 36% overall |

Screenshots: live progress (21, 21b), trace (22, 22b), dashboard (23), drift report (24, 24b), and the evaluation Job on one idea in the CI cluster (29). The budget approval prompt and the replay were not captured.

## Problems met and fixes
- **Rate limits.** The free tier caps each model at 8k tokens/min and 200k tokens/day, so parallel scorers hit 429s. Fixes:
  - M5 honours `retry-after`;
  - a provider chain with Gemini;
  - bulk jobs are kept off the live path.
- **Model citing bare card ids.** The model sometimes cited `card_x` instead of `card_x#c0`. The scorer now maps a bare card id to that card's retrieved chunk and drops anything not retrieved.
- **KB model-loading race on cold start.** Fixed with a lock and a warm-up step before `/ready`.
