---
title: "Idea Generator with Go / No-Go: project report"
subtitle: "FAST-NUCES. 2026-12-05"
---

<div class="cover">
<p><b>Course:</b> CS4032 Software Construction and Development &nbsp;&nbsp; <b>Section:</b> SE-5A</p>
<p><b>Instructor:</b> Sir Irfanullah</p>
<p><b>Group members:</b> Malaika (24i-3098) &nbsp;&nbsp; Rehan Ahmad (24i-3012)</p>
</div>


# Summary and changes from the architecture

Students often pick a project idea without checking whether the problem is real, whether it already
exists, or whether it fits their hours. This system helps with both ends of that choice:
- **Discover:** the student gives a profile and receives ideas built from gaps found in collected data.
- **Validate:** the student gives an idea and receives GO, PIVOT, NO-GO or INSUFFICIENT_EVIDENCE, with
  the evidence behind each score, what would change the result, and how stable it is.

Language models only produce evidence-backed scores. A deterministic program decides the verdict.

## Changes from the proposed architecture

| Change | Reason | Record |
|---|---|---|
| M2 is layered code inside the gateway, not its own service | No separate folder or Kubernetes object was specified for it; one hop and image fewer | DDR-002 |
| Reddit and Product Hunt replaced by Dev.to and Stack Exchange | Terms of service and authentication requirements | DDR-003, DDR-005 |
| Every model call goes through M5 | Keys live in one Secret and the network policy needs one exception | DDR-004 |
| Training rows drafted by several hosted models | Free-tier daily caps and outages | DDR-006 |
| Cases the verdict specification did not cover were decided by the team | Abstention, gate inputs under challenge, what-if output | DDR-001 |
| The validators score with the hosted model directly; the M10 service is deployed beside them but not yet called | Integration not finished | Known limits |

# Modules and architecture

```mermaid
flowchart LR
  student([Student]) --> ingress[Ingress] --> ui[M1 Web UI]
  ui --> gw[M1 Gateway + M2 profile/cache]
  gw --> orch[M3 Orchestrator]
  gw --> pg[(Postgres + pgvector)]
  gw --> redis[(Redis)]
  orch --> val[M9 Validators] --> kb[M6 Knowledge base] --> pg
  orch --> idea[M8 Ideation] --> analyst[M7 Analyst] --> pg
  orch --> verdict[M11 Verdict engine]
  orch --> critic[M12 Critic]
  scorer[M10 Scorer] --> ft[Fine-tuned model server]
  scouts[M4 Scouts] --> tools[M5 Tool layer] --> net([Internet])
  val --> tools
  idea --> tools
  scorer --> tools
  orch -. telemetry .-> ops[M13 AgenticOps]
  eval[Evaluation job] --> orch
```
Only M5 has a network path to the internet, including to the hosted language model.

## Modules

| Module | Container | Role |
|---|---|---|
| M1 Web UI and gateway | `ui`, `gateway` | The only entrance: login, forms, live progress, verdict card, history |
| M2 Profile, session, cache | inside `gateway` | Postgres tables and migrations, Redis verdict cache |
| M3 Orchestrator | `orchestrator` | Discover and Validate state machines, budgets, approvals |
| M4 Scouts | `scouts` | New data from four sources, on schedule and on demand |
| M5 Tool layer | `tools` | Single exit to the internet: allow-list, rate limits, sanitiser, model proxy |
| M6, M6i Knowledge base | `kb`, ingestion jobs | Hybrid search with reranking, citable evidence ids |
| M7 Analyst | `analyst` | Niches, trends and gaps |
| M8 Ideation | `ideation` | Idea generation and skeptic debate, at most three rounds |
| M9 Validators | `validators` | Four scorers producing six dimensions |
| M10, M10t Scoring model | `scorer`, model server, notebook | Fine-tuned rubric scorer with hosted fallback |
| M11 Verdict engine | `verdict` | Gates, weights, thresholds, sensitivity, what-if |
| M12 Critic and guardrails | `critic` | Claim check, injection scan, input rail |
| M13 AgenticOps | `agentops`, evaluation jobs | Traces, budgets, registry, dashboard, evaluation, drift |
| M14 Platform | CI, Jenkins, `k8s/` | Build, test, scan, deploy, roll back |

# Verdict design

M11 is plain Python with no model calls, network access or randomness: the same request always gives
the same verdict. Its rules are in `config/verdict.yaml`, mounted as a ConfigMap, and every reply
records the engine, rubric and weight versions. These are also part of the cache key.

### Order of evaluation
1. **Hard gates**, first failure decides:

| Gate | Passes when | Otherwise |
|---|---|---|
| Evidence | at least 3 independent sources on at least 2 platforms | INSUFFICIENT_EVIDENCE |
| Feasibility | estimated effort fits hours/week × weeks × team size | NO-GO, with the gap |
| Risk | no legal or safety blocker | NO-GO, blocker named |
| Duplicate | no existing product with the same core features, unless differentiation ≥ 3 | NO-GO, product named |

2. **Challenge penalties:** each objection the critic accepts takes 0.5 off its dimension (at most 1.0)
   and 0.1 off its confidence.
3. **Abstention:** if any dimension has no evidence-backed score, the result is INSUFFICIENT_EVIDENCE.
4. **Score:** `Σ(weight × score) / 5`, on a 0–100 scale.
5. **Confidence:** `0.7 × mean confidence + 0.3 × min(1, sources / 5)`. Below 0.5 the engine abstains.
6. **Thresholds:** GO at 70 or more with no score below the floor of 2.5 (1.5 before tuning; learning excluded); PIVOT from
   50, or a floor breach, naming the weakest dimension; NO-GO below 50.
7. **Stability:** 14 re-runs (each weight ±20%, the least confident score ±1). Any flip means BORDERLINE.
8. **What would make this GO:** for each dimension, the smallest increase in 0.5 steps that reaches GO.

### Weights by goal
| Goal | Demand | Competition | Differentiation | Feasibility | Risk | Learning |
|---|---|---|---|---|---|---|
| startup | 25 | 20 | 20 | 15 | 15 | 5 |
| portfolio | 15 | 15 | 15 | 25 | 10 | 20 |
| course project | 10 | 10 | 15 | 35 | 10 | 20 |

### Rubrics
Each dimension has a versioned file in `rubrics/` with a question, anchors from 0 to 5, the computed
features, an output schema and examples. A scorer without valid evidence abstains instead of scoring 0.

### Worked example
Portfolio goal; demand 3.5, competition 2.0, differentiation 3.0, feasibility 4.0, risk 3.5,
learning 4.5; all confidences 0.8; five sources on two platforms; all gates pass.

**With the starting floor of 1.5:** score 70.5, so **GO**, confidence 0.86, but **BORDERLINE**: 4 of 14
re-runs give PIVOT (competition weight +20% → 69.42, feasibility weight −20% → 69.87, learning weight
−20% → 69.53, demand −1 → 67.50). The smallest change to a stable GO is feasibility 4.0 → 4.5 (73.0);
competition 2.0 → 3.0, the change named in the specification, also works (73.5).

**With the tuned floor of 2.5:** the same scores give **PIVOT**, stable in all 14 re-runs, because
competition 2.0 is now below the floor. Raising it to 2.5 reaches GO (72.0), though that GO is borderline.

The unit tests in `services/verdict/tests/` cover every gate, each threshold edge, the floor, the
confidence cut-off, challenge penalties, sensitivity, what-if and determinism.

### Tuning
`eval/labelled/tune.py` searched `T_go`, `T_no` and `floor` offline against the labels in
`eval/labelled/ideas.yaml`, preferring fewer false GOs, then agreement, then the smallest change.
25 of the 30 ideas were usable; five runs failed on model quotas. The floor moved from 1.5 to 2.5.

| | Before tuning | After tuning |
|---|---|---|
| Agreement with labels | 0.20 | 0.20 |
| False GOs | 2 | 0 |
| False NO-GOs | 0 | 0 |

The confusion matrices and the reasons for the low agreement (mostly INSUFFICIENT_EVIDENCE outside the
knowledge base) are in `docs/report/verdict-tuning.md`. Tuning and evaluation used the same ideas, so
the "after" figures are optimistic.

**Agreement between labellers.** The second team member labelled the same ideas separately, with
AI-assisted research on existing products (`eval/labelled/second_labeller.yaml`). The two agreed on
15 of 30 (Cohen's kappa 0.28). The differences were not resolved before submission, so the human
reference itself is uncertain.

## Tuning results: confusion matrices

### Before / after
Before (`T_go=70, T_no=50, floor=1.5`): agreement 0.20, **false GO 2** (lab_05, lab_24), false NO-GO 0

| human \ system | GO | PIVOT | NO-GO | INSUFFICIENT_EVIDENCE |
|---|---|---|---|---|
| GO | 1 | 1 | 0 | 2 |
| PIVOT | 1 | 0 | 0 | 5 |
| NO-GO | 1 | 0 | 0 | 10 |
| INSUFFICIENT_EVIDENCE | 0 | 0 | 0 | 4 |

After (`T_go=70, T_no=50, floor=2.5`): agreement 0.20, **false GO 0**, false NO-GO 0

| human \ system | GO | PIVOT | NO-GO | INSUFFICIENT_EVIDENCE |
|---|---|---|---|---|
| GO | 0 | 2 | 0 | 2 |
| PIVOT | 0 | 1 | 0 | 5 |
| NO-GO | 0 | 1 | 0 | 10 |
| INSUFFICIENT_EVIDENCE | 0 | 0 | 0 | 4 |

**Change: dimension floor 1.5 → 2.5; T_go and T_no unchanged.** No pair of thresholds removed both false GOs. Both had a high weighted total but one weak dimension. Raising the floor means a GO now needs every dimension at 2.5 or above, so those two drop to PIVOT. False GOs are the costliest error here (a student commits a semester to a bad idea), which is why the objective ranks them first. The cost is that the one human GO the system had right (also with a weak dimension) became PIVOT. Agreement stays at 0.20.

### Why agreement is low
21 of 25 ideas end as INSUFFICIENT_EVIDENCE, and only 4 of those match the human label. The engine's own reason splits them into two groups:

| Cause | Ideas | Human labels |
|---|---|---|
| Evidence gate failed (fewer than 3 sources or 2 platforms) | 12: lab_02, 03, 10, 11, 12, 13, 15, 16, 17, 21, 27, 28 | 8 NO-GO, 2 PIVOT, 2 INSUFFICIENT_EVIDENCE |
| Gates passed, at least one scorer abstained | 9: lab_04, 07, 09, 14, 18, 19, 20, 26, 29 | 2 GO, 3 PIVOT, 2 NO-GO, 2 INSUFFICIENT_EVIDENCE |
| API or rate-limit errors | 0 (excluded by design) | — |

1. **The evidence gate runs first.** When an idea falls outside the knowledge base, the system returns INSUFFICIENT_EVIDENCE before the risk and feasibility gates are checked. This covers most of the obvious NO-GOs: lab_11, lab_12 and lab_16 even had risk blockers flagged (illegal or unsafe), but `risk` shows `not_checked`. The order is correct per the spec (no verdict without evidence), but it hides blockers that need no market evidence.
2. **Scorers abstain rather than guess.** In the second group most abstentions are the citation check rejecting a score that cited no evidence ids, or the model abstaining because the retrieved cards were off-topic. This is the intended behaviour (rule 2: no evidence means abstain), but the knowledge base is too narrow for these ideas.
3. **Tuned and evaluated on the same 25 ideas** (no held-out set), so the "after" numbers are optimistic. With n = 25 the result is a sanity check, not a measurement.

Screenshots: verdict cards (16, 17), INSUFFICIENT_EVIDENCE (20, 20b), challenge (18, 18b), what-if version 2 (19).

# Knowledge base

### Collection
All external data enters through **one service, the tool layer (M5)**. Its allow-list is `config/tools.yaml`: Hacker News (Algolia + Firebase), GitHub REST, Dev.to and Stack Exchange.
- Scouts (M4) never open a socket to the internet. They call `POST /fetch` on M5, and a Kubernetes NetworkPolicy enforces this.
- M5 does three things to every response:
  - honours robots.txt and per-host rate limits;
  - caches the response;
  - strips markup and prompt-injection patterns before returning text, which is always treated as data, never as instructions.
- Reddit and Product Hunt were left out because of their terms of service and authentication requirements (DDR-003).

The 2026-12-04 collection holds **2,611 evidence cards**:

| Source | Cards |
|---|---|
| Hacker News | 713 |
| GitHub | 700 |
| Dev.to | 698 |
| Stack Exchange | 500 |

1,170 cards were published in the last 365 days and 380 in the last 90 days.

Each card keeps:
- the source URL, the retrieval time and the publish date;
- niche tags;
- chunks with stable ids of the form `card_<hash>#c<n>`. Scores cite these ids.

### Ingestion (M6i)
- Cards are de-duplicated by URL and content hash, chunked, and embedded with `BAAI/bge-small-en-v1.5` (384-d, CPU, fastembed).
- They are stored in Postgres 16 + pgvector.
- Ingestion is idempotent: re-running it on the same file adds 0 rows.
- A snapshot (`cards.jsonl.gz` and a `pg_dump`) is published as the release `kb-snapshot-2026-12-04`. A fresh cluster or CI job restores it in about a minute instead of re-scraping.

### Retrieval (M6)
Hybrid search:
1. pgvector cosine search and Postgres full-text search run side by side.
2. Their results are merged with reciprocal rank fusion.
3. The merged list is re-ranked by the cross-encoder `ms-marco-MiniLM-L-6-v2`.
4. Optional filters: source, niche and date range.

Every hit returns the evidence id, quote, URL and date, so a scorer can only cite something that exists.

| Configuration (20 labelled queries) | recall@5 | MRR |
|---|---|---|
| Hybrid, no rerank | 0.621 | 0.727 |
| **Hybrid + rerank (deployed)** | **0.754** | **0.785** |

The CI job `retrieval-gate` restores the snapshot and fails a PR that drops below `eval/retrieval/baseline.json` (0.72 / 0.75).

### Niches and gaps (M7)
- M7 clusters card embeddings with KMeans and labels each cluster with its top keywords.
- A "gap" is a cluster with many complaint or request signals and few existing products.
- Ideation (M8) uses gaps as seeds, and every proposed idea must cite the gap evidence.

### Limitations
- Coverage is skewed towards developer audiences, because all four sources are developer sites.
- Dates are missing on some GitHub cards, so the recency feature is computed only over dated cards.
- The embedding model is small and English-only.

Screenshots: KB coverage (26) and the retrieval gate (25). A `/search` response was not captured on its own; evidence ids appear on every verdict card (16, 17).


# Fine-tuning

### Task
Given an idea, a rubric and retrieved evidence chunks, output the dimension score as JSON:

```json
{"score": 0-5 | null, "confidence": 0-1, "evidence_ids": [...], "reason": "..."}
```

This is the same contract the hosted scorer meets, so M10 `/score` can serve either model. M10 uses the fine-tuned model at `FT_MODEL_URL` and falls back to the hosted model when it is unavailable.

### Dataset
`jobs/finetune/make_dataset.py` runs the real M9 scorers over seed ideas. There are 40 ideas built from KB niches and 10 deliberately weak ideas, so the model also learns to give low scores and to abstain. Each row is a chat example (system = rubric + rules, user = idea + evidence, assistant = the label) tagged with `idea_id`, `dimension` and `drafted_by`.
- **Split by idea**, not by row, so test ideas are never seen in training: 10 test ideas (60 rows) and the rest for training. A tenth of the training ideas is held out for validation loss.
- **Drafting models.** The drafts come from hosted models, and every row records which one wrote it:

| Model | Rows |
|---|---|
| Groq `openai/gpt-oss-120b` | 90 |
| Groq `openai/gpt-oss-20b` | 126 |
| Groq `qwen/qwen3.8-27b` | 78 |
| Gemini `gemini-3.6-flash` | 6 |

- Rows produced by an infrastructure failure (e.g. "model unavailable") are dropped and regenerated, so abstentions in the data are real "not enough evidence" judgments.
- **Gold labels.** The 60 test rows are checked against the rubric, 30 by each student (`docs/finetune-handcheck.md`). Person B's check was AI-assisted: an AI (Claude) suggested the score and reason for 28 of the 30 rows, which Person B reviewed against the evidence and accepted; the other 2 kept the draft after AI-assisted review. Every row records this in its `note`. Training rows stay as model drafts. This is a form of distillation: the small model learns to imitate the hosted scorer.
- **Size:** 300 rows (240 train / 60 test), 50 ideas. 106 rows (35%) are abstentions (`score: null`), which teaches the model to abstain when evidence is thin.

### Training
QLoRA via Unsloth on a free Colab T4 (`jobs/finetune/train_lora.ipynb`, hyper-parameters in `jobs/finetune/config.yaml`):
- base `Qwen2.5-1.5B-Instruct`, 4-bit;
- LoRA r=16, α=32, dropout 0.05 on all attention and MLP projections;
- 3 epochs, lr 2e-4, effective batch 8, seed 42, max sequence length 3,072;
- loss is computed on the assistant turn only.

The merged weights are exported to GGUF q4_k_m and served by llama.cpp behind M10. Weights are a release asset and never committed.

### Training run (2026-12-05)
- Qwen2.5-1.5B-Instruct, QLoRA via Unsloth on a Colab T4: 3 epochs, 90 steps.
- 216 train rows and 24 validation rows (split by idea).
- 18.5M trainable parameters (1.18% of the model).
- Training loss started at about 2.9 (step 5) and fell over the 3 epochs; validation loss was computed once per epoch on the held-out ideas. The loss-curve screenshot was not captured.
- Exported as GGUF q4_k_m (986 MB) and published as release asset `model-v1`.

**Notebook fixes needed on the day.** The notebook pinned 2024 versions, which broke on today's Colab (Python 3.13). The repository being private also stopped the `git clone`. Fixes:
- one install cell: `pip install -U unsloth unsloth_zoo transformers trl peft accelerate bitsandbytes pyyaml`, then `"protobuf>=5.29.1,<7"` to restore the Google packages;
- the clone cell runs `%cd /content`, `rm -rf repo`, then clones, so a re-run starts clean;
- TRL's renamed arguments (`processing_class`, `max_length`) are chosen at run time;
- the predictions are downloaded in their own cell, before the GGUF export, so they survive if the export runs out of memory.

### Evaluation (`eval/finetune/compare.py`, 60 checked test rows)
All three models answered the same 60 rows (screenshot 31b).

| Model | n | Valid JSON | Score MAE ↓ | Within ±1 | Abstain agreement | Real evidence ids | Latency p50 | Cost / score |
|---|---|---|---|---|---|---|---|---|
| Base Qwen2.5-1.5B (zero-shot) | 60 | 32% | 1.88 | 41% | 89% | – (cites none) | 1.9 s (T4) | $0 |
| **Fine-tuned (ours)** | 60 | **100%** | 1.66 | 52% | 83% | **100%** | **1.6 s (T4)** | $0 |
| Hosted gpt-oss-120b (zero-shot) | 60 | 100% | **0.93** | **76%** | 80% | 100% | 4.8 s* | $0.00023 |

\* Includes waiting on the provider's rate limiter.

The two halves differ. On Person A's 30 rows alone the fine-tuned model was no more accurate than the base model (MAE 1.83 against 1.78; hosted 1.09; screenshot 31). Its advantage on all 60 rows therefore comes from the AI-assisted half and should be read with caution.

**What fine-tuning fixed.**
- **Format:** the base model produced the required JSON on a third of rows (invented keys, markdown fences, wrongly formatted ids). The fine-tuned model returns valid JSON on every row.
- **Citations:** every evidence id it cites exists in the retrieved evidence.
- **Cost:** in M10 this means no retries or hosted fallback for format errors, at $0 per score.

**What it did not fix.** Score accuracy is at best slightly better than the base model (see the two halves above), and the hosted model is clearly better. With 216 training rows the small model learned the output contract, not the rubric's meaning.

**Case where fine-tuning did not help (`ft_004`, risk).**
- *Idea:* a student version of the household health register a community health worker in Turkana County keeps.
- *Hand-checked label:* 1.0: community health data is a regulated domain with legal and privacy risk.
- *Hosted model:* 1.
- *Fine-tuned model:* **5.0**, stating that the register "does not involve sensitive personal data such as medical records", while citing the same two cards as the label.

The JSON is valid and the citations are real, but the judgment is reversed on the dimension where a mistake is most harmful. This is why M10 keeps schema validation and why no verdict rests on one score: the critic (M12) and the deterministic risk gate (M11) still apply.

### Limitations
- The free-tier daily token caps and the Gemini outages on 2026-12-05 meant the dataset was drafted by several hosted models rather than one, so the label style varies slightly. Each row records its drafter. All 300 planned rows were produced.
- Only the 60 test rows are checked, and half of that check was AI-assisted, so those labels are not independent human judgement. Training labels inherit the hosted models' errors.
- 60 test rows give wide confidence intervals, so differences of a few points are not significant.


# AgenticOps results

### Agent design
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

### LLM access (DDR-004)
Every model call goes through M5 `POST /llm`, so keys live in exactly one Secret.
- The ordered provider chain is: Groq `openai/gpt-oss-120b` → Gemini (OpenAI-compatible endpoint).
- Fallback happens only on 429/5xx/timeout. M5 honours `retry-after`, and a malformed model reply is returned as 422 so the caller retries.
- M5 records tokens, cost, latency, errors and fallbacks per call (`GET /metrics`).

### Observability and control
- **Traces**: every agent step, tool call and LLM call writes a trace record to M13 (run id, agent, kind, input/output summary, tokens, cost, latency, error, retries). Writes are best-effort, so tracing never breaks a run.
- **Budgets**: before each step, M3 checks tokens, pages, steps and cost against the run's caps from M13. Over budget, the run stops and asks the user for approval.
- **Replay** (`jobs/evaluation/replay.py <run_id>`): re-runs a stored run from its trace, feeding the recorded model outputs back in. The verdict can then be reproduced and debugged without model calls or cost.
- **Evaluation Job** (`jobs/evaluation/run_eval.py`): a Kubernetes Job plus a nightly CronJob. It runs:
  - retrieval recall@5 and MRR;
  - behaviour tests (abstains without evidence; never cites ids that weren't retrieved; never invents a competitor);
  - the labelled set of 30 ideas → a confusion matrix, with **false GOs reported separately** because they are the costly error.
- **Drift report** (`jobs/evaluation/drift.py`): compares today's score distributions, abstention rate, KB freshness and source mix with the stored baseline, and flags changes above a threshold.

### Worked example: live run `live-013305`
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

### Results
| Metric | Value |
|---|---|
| Labelled-set agreement, 25 ideas (before / after threshold tuning) | 0.20 / 0.20 |
| False GOs (before / after) | 2 (lab_05, lab_24) / 0 |
| Tokens and cost per Validate run (live-013305) | 5,342 in + 1,352 out = 6,694 tokens, $0.0016, 11.4 s wall time |
| Mean cost per run (M13 `/metrics`, 5 runs) | $0.0014 |
| LLM calls through M5 in the session (`/metrics`) | 105 calls, 0 errors, 0 fallbacks, $0.030 in total |
| Abstention rate per dimension (25 cached labelled runs) | demand 44%, competition 28%, differentiation 48%, feasibility 32%, risk 32%, learning 32%; 36% overall |

Screenshots: live progress (21, 21b), trace (22, 22b), dashboard (23), drift report (24, 24b), and the evaluation Job on one idea in the CI cluster (29). The budget approval prompt and the replay were not captured.

### Problems met and fixes
- **Rate limits.** The free tier caps each model at 8k tokens/min and 200k tokens/day, so parallel scorers hit 429s. Fixes:
  - M5 honours `retry-after`;
  - a provider chain with Gemini;
  - bulk jobs are kept off the live path.
- **Model citing bare card ids.** The model sometimes cited `card_x` instead of `card_x#c0`. The scorer now maps a bare card id to that card's retrieved chunk and drops anything not retrieved.
- **KB model-loading race on cold start.** Fixed with a lock and a warm-up step before `/ready`.


# Platform

### Pipeline
| Stage | Where | What it does |
|---|---|---|
| Checks on every pull request | GitHub Actions | lint, type checks, unit and component tests, retrieval quality gate, UI tests and build |
| Images | GitHub Actions | one multi-stage, non-root image per module, scanned with Trivy; a critical finding with a fix fails the build |
| Manifests | GitHub Actions | schema validation of `k8s/` with kubeconform |
| End to end | GitHub Actions | creates a kind cluster with Calico, deploys everything, runs a full Validate, the network policy test, the evaluation job, and a rollout with rollback |
| Delivery | Jenkins | polls the repository, builds images tagged by commit, deploys, smoke-tests, rolls back on failure |
| Nightly | Jenkins and a CronJob | evaluation of the labelled ideas, drift report |

Jenkins polls because a webhook cannot reach a laptop. The end-to-end stage has no model key, so its
verdicts are INSUFFICIENT_EVIDENCE; it proves the wiring, not the quality of the scores.

### Kubernetes design
- One namespace; a Deployment and Service per module; Postgres as a StatefulSet; Redis.
- Every service has `/health` (liveness) and `/ready` (readiness); `kb` and `analyst` also have a
  startup probe because they load models.
- Containers run as a non-root user, without privilege escalation or Linux capabilities.
- Gateway and verdict engine run two replicas; the gateway also has a HorizontalPodAutoscaler.
- The orchestrator runs exactly one replica with the `Recreate` strategy, because run state is held in
  memory.
- Rules, budgets, tool allow-list and rubrics are ConfigMaps. Secrets are generated or read from an
  untracked file at deploy time and are never in git.
- Images use rolling updates with no unavailable pods; `kubectl rollout undo` restores the previous one.

### Network policy
Outgoing traffic is denied by default. Pods may resolve DNS and call each other; the UI may call only
the gateway; only the tool layer may reach ports 80 and 443 on the internet. The cluster uses Calico so
that the policy is enforced. `scripts/netpol_test.sh` shows the verdict pod being blocked while a pod
labelled as the tool layer succeeds.

### Requests and limits
Values were set from `kubectl top pods` in the end-to-end run; method, figures and the limits of the
measurement are in `docs/resource-measurements.md`. The main correction was the knowledge base, which
used about 1.1 GiB against an earlier request of 768 MiB.

### Problems met and fixes
| Problem | Fix |
|---|---|
| Pod stayed Pending on the two-core CI runner | lowered CPU requests |
| Critical findings in base images and two libraries | system packages upgraded in the build, libraries updated |
| Spend counted twice between orchestrator and budget service | usage is now the run total |
| Live progress stopped after an approval | the UI reconnects to the event stream |
| A merge left two commands in one workflow step, so no checks ran on main | merged into one command |

Screenshots: pull request checks (02b, 02c), merge conflicts (03, 03b–03d), green and failing Actions
runs (04–05c), and from the CI cluster run the pods (09), resource usage with the start of a rollout (10)
and the network policy test (12), and from a later one a failed rollout and `rollout undo` restoring the
deployment (11). Protected main is in screenshot 01. Jenkins: a green build through build, push, deploy and smoke (06) and a failing build (07).

### Measured requests and limits

#### How the figures were measured
`kubectl top pods -n idea-validator` (metrics-server) in the CI `cluster` job of pull request #20:
a fresh kind cluster on a GitHub-hosted runner, sampled about one minute after all deployments were
ready and one full Validate run and the network policy test had finished. CI has no model key, so no
hosted model calls were in flight.

| Module | CPU observed | Memory observed | Memory request | Memory limit |
|---|---|---|---|---|
| gateway | 5-72m | 73Mi | 128Mi | 384Mi |
| ui | 1m | 3Mi | 32Mi | 96Mi |
| verdict | 2-34m | 40Mi | 64Mi | 192Mi |
| critic | 3m | 39Mi | 64Mi | 192Mi |
| agentops | 4m | 40Mi | 64Mi | 192Mi |
| tools | 4m | 45Mi | 64Mi | 256Mi |
| scouts | 50m | 43Mi | 64Mi | 256Mi |
| kb | 1504m | 1131Mi | 1200Mi | 1792Mi |
| analyst | 2m | 78Mi | 128Mi | 768Mi |
| validators | 7m | 45Mi | 96Mi | 384Mi |
| ideation | 7m | 44Mi | 96Mi | 384Mi |
| orchestrator | 4m | 45Mi | 96Mi | 384Mi |
| postgres | 22m | 66Mi | 128Mi | 512Mi |
| redis | 7m | 3Mi | 32Mi | 128Mi |

#### How the values were chosen
- Memory request: at or above the observed use, with room for a request in flight.
- Memory limit: several times the request, so a spike restarts a pod only when something is wrong.
- `kb` holds the embedding and reranking models in memory; its earlier request (768Mi) was below real
  use, which would have let the scheduler overcommit the node.
- CPU requests are kept low so every module fits on a two-core runner; `kb` peaked at about 1.5 cores
  while loading models and answering its first queries, which its CPU limit of 2 allows.

#### Limits of this measurement
- One sample from one run, not a load test. `scorer` and the evaluation job were not measured.
- Idle figures understate memory under concurrent runs.

# Known limits and next steps

| Limit | Consequence | Next step |
|---|---|---|
| Agreement with the labels is 0.20, and the two labellers agree on only half the ideas | the verdicts are not validated | resolve the labels, widen the knowledge base, add a held-out set |
| Validators do not call the M10 service | the fine-tuned model does not yet affect verdicts | point the validators at `SCORER_URL` |
| The fine-tuned model under-scores and rarely abstains | see the fine-tuning section | more hand-checked training rows |
| The critic's claim check compares words | a paraphrased but false claim can pass | an entailment model |
| What-if changes scores directly in M11 | the changed idea is not re-scored from evidence | re-run scorers for an applied change |
| Orchestrator run state is in memory | one replica only; runs are lost on restart | store runs in Redis or Postgres |
| Evidence comes from four developer sites | non-technical ideas often get INSUFFICIENT_EVIDENCE | add sources |
| Free-tier model quotas | runs slow down or fall back under load | paid tier or the local model |
| Deployed on a single-node local cluster | no node-failure tolerance | a managed multi-node cluster |


<div class="shot"><h1>Contribution table</h1></div>

Counts are from the GitHub pull-request history of `Honey822438/idea-go-nogo` and `git log` on `main`, as of
2026-12-05.

| Area | Member 1 (Rehan Ahmad, roll no. 24i-3012) | Member 2 (Malaika, roll no. 24i-3098) |
|---|---|---|
| Modules owned | M3, M4, M5, M6/M6i, M7, M8, M9, M10/M10t, rubrics, labelled tuning, drift | M1, M2, M11, M12, M13, M14 platform |
| Main work | Tool layer and scouts, ingestion (2,611 cards) and retrieval, niche analysis, ideation, scorers, orchestrator, fine-tuning, evaluation harness and tuning, combined report | Shared schemas, verdict engine, gateway with profile and cache, web UI, critic, traces, budgets and dashboard, Dockerfiles, CI, Jenkinsfile, Kubernetes and network policy, platform report sections |
| Labelling and hand-checks | Labels on the 30 ideas used for tuning; 30 fine-tuning test rows | Second set of labels on the 30 ideas (AI-assisted research); 30 fine-tuning test rows (AI-assisted) |
| Pull requests authored / partner's merged | 36 authored / 10 of partner's merged + 1 formal review | 11 authored / 11 of partner's merged |
| Approximate hours | 48 h | 36 h |
| Signature | &nbsp;<br>&nbsp;<br>______________________ | &nbsp;<br>&nbsp;<br>______________________ |

### Pull requests
**Authored by Rehan (36):** #1, #6 (closed), #7, #8, #10–#19, #21, #22, #24–#38, #40, #41, #43, #45, #46.

**Authored by Malaika (11):** #2, #3, #4, #5, #9, #20, #23, #39, #42, #44, #47.

**Malaika's PRs merged by Rehan (10):** #2, #3, #4, #5, #9, #20, #23, #39, #42, #44. Rehan also left a formal
GitHub review on #2.

**Rehan's PRs merged by Malaika (11):** #21, #22, #28–#34, #38, #45.

Rehan's other merged PRs (#1, #7, #8, #10–#19, #24–#27, #35–#37, #40, #41, #43) were merged by their author
after the required checks passed.

### Notes
- "Reviewed" counts the member who merged a PR (checks and diff seen before merging). GitHub records only
  one formal review (Rehan on #2), so that is listed separately.
- Rehan committed under two git names (`Rehan` and `i243012-sketch`) and Malaika under two (`Malaika` and
  `Malaikaa0`); the commit counts add both.
- Commits on `main`, including merge commits: Rehan 52, Malaika 23.
- AI coding tools wrote substantial parts of the code and documents of both members; see `docs/ai-usage-log.md`.

<div class="shot"><h1>Screenshots</h1><img src="screenshots/01-protected-main.png"><p><b>01-protected-main</b>: Branch protection on `main`: the repository ruleset "Protection" (4 branch rules, targeting 1 branch)</p></div>

<div class="shot"><img src="screenshots/02b-pr-checks.png"><p><b>02b-pr-checks</b>: Pull request #9 with its checks, before the conflict with main was resolved</p></div>

<div class="shot"><img src="screenshots/02c-pr-merged.png"><p><b>02c-pr-merged</b>: Pull request #9 merged into main</p></div>

<div class="shot"><img src="screenshots/03-merge-conflict.png"><p><b>03-merge-conflict</b>: Merge-conflict demo PR #30 (`demo/conflict-b`): both demo branches edited the same line of `docs/finetune-handcheck.md`; resolved on GitHub and merged by Malaikaa0 with 19 checks passing</p></div>

<div class="shot"><img src="screenshots/03a-open-prs-incl-conflict-demo.png"><p><b>03a-open-prs-incl-conflict-demo</b>: Open pull requests, including the merge-conflict demo PRs #29 and #30 (before the conflict was resolved)</p></div>

<div class="shot"><img src="screenshots/03b-merge-conflict-pr9.png"><p><b>03b-merge-conflict-pr9</b>: A real merge conflict on pull request #9 (workflow file and Compose file)</p></div>

<div class="shot"><img src="screenshots/03b-merge-conflict-resolution.png"><p><b>03b-merge-conflict-resolution</b>: The resolution commit on #30 (`Merge branch 'main' into demo/conflict-b`): the two conflicting "Budget about …" lines combined into one</p></div>

<div class="shot"><img src="screenshots/03c-pr9-merged-commits.png"><p><b>03c-pr9-merged-commits</b>: Commits of pull request #9 after the conflict was resolved and it was merged</p></div>

<div class="shot"><img src="screenshots/03d-conflict-markers-pr30.png"><p><b>03d-conflict-markers-pr30</b>: Conflict markers in the GitHub editor, pull request #30</p></div>

<div class="shot"><img src="screenshots/04-actions-green.png"><p><b>04-actions-green</b>: GitHub Actions `pr-checks` runs: green runs on PRs and on `main` after each merge</p></div>

<div class="shot"><img src="screenshots/04b-actions-green-platform.png"><p><b>04b-actions-green-platform</b>: A green GitHub Actions run on pull request #9</p></div>

<div class="shot"><img src="screenshots/04c-actions-retrieval-gate.png"><p><b>04c-actions-retrieval-gate</b>: A green run including the retrieval quality gate</p></div>

<div class="shot"><img src="screenshots/05-actions-failing.png"><p><b>05-actions-failing</b>: PR #35 with a failing required check (`test`: the spec's worked-example tests read the tuned config); fixed in the next commit</p></div>

<div class="shot"><img src="screenshots/05b-actions-failing-history.png"><p><b>05b-actions-failing-history</b>: Earlier failing runs (#22/#23: evaluation image copied a missing `services/__init__.py`), then green after the fix</p></div>

<div class="shot"><img src="screenshots/05c-actions-failing-platform.png"><p><b>05c-actions-failing-platform</b>: A failing run: every image build failed the vulnerability scan on pull request #9</p></div>

<div class="shot"><img src="screenshots/06-jenkins-green.png"><p><b>06-jenkins-green</b>: Jenkins pipeline `ideas`: a green build (tag, build, push, deploy, smoke)</p></div>

<div class="shot"><img src="screenshots/07-jenkins-failing.png"><p><b>07-jenkins-failing</b>: Jenkins pipeline `ideas`: a failing build, stopped at the failing stage</p></div>

<div class="shot"><img src="screenshots/09-pods-running.png"><p><b>09-pods-running</b>: CI cluster run (kind on a GitHub runner): pods Running and Ready</p></div>

<div class="shot"><img src="screenshots/10-usage-rollout-start.png"><p><b>10-usage-rollout-start</b>: Same CI run: `kubectl top pods`, then a new image set on the verdict deployment to start a rollout</p></div>

<div class="shot"><img src="screenshots/11-rollback.png"><p><b>11-rollback</b>: A later CI cluster run: the bad image on the verdict deployment ends in `ErrImagePull` while both old pods keep Running, then `rollout undo` restores it</p></div>

<div class="shot"><img src="screenshots/12-netpol-test.png"><p><b>12-netpol-test</b>: Same CI run: NetworkPolicy test, the verdict pod is blocked and a pod labelled as the tool layer reaches the internet</p></div>

<div class="shot"><img src="screenshots/15-profile.png"><p><b>15-profile</b>: Profile form: skills, interests, hours per week, weeks, team size, compute, goal; saved as profile version 2</p></div>

<div class="shot"><img src="screenshots/16-discover.png"><p><b>16-discover</b>: Discover results: Ideator / Gap Analyst / Skeptic debate, 3 ideas scored; the first, "AI-Assisted Code Review Companion", gets GO 75.5 (BORDERLINE) with evidence-id links per dimension</p></div>

<div class="shot"><img src="screenshots/16b-discover-nogo-hours.png"><p><b>16b-discover-nogo-hours</b>: Discover result rejected by the feasibility gate: NO-GO, "needs about 400 hours but 240 are available (gap 160 hours)"</p></div>

<div class="shot"><img src="screenshots/17-verdict-card.png"><p><b>17-verdict-card</b>: Validate verdict card: per-dimension score, weight, reason and evidence-id links, gate results, challenge buttons. INSUFFICIENT_EVIDENCE because two scorers timed out (shown as "model unavailable: ReadTimeout")</p></div>

<div class="shot"><img src="screenshots/18-challenge.png"><p><b>18-challenge</b>: Challenge: the critic removes an unsupported differentiation claim ("only 0% of the claim's terms appear in the cited evidence"), score 3 → 2, idea version 3</p></div>

<div class="shot"><img src="screenshots/18b-challenge-defended.png"><p><b>18b-challenge-defended</b>: Challenge on another idea: two claims removed after challenge, one defended ("36% of the claim's terms appear in the cited evidence")</p></div>

<div class="shot"><img src="screenshots/19-whatif-v2.png"><p><b>19-whatif-v2</b>: What-if applied: "AI-Assisted Code Review Companion" version 2, computed by the engine after Apply (competition 1.5 → 2): GO 77.0, BORDERLINE, with the next stable-GO change (competition 2 → 2.5, score 78.5) offered</p></div>

<div class="shot"><img src="screenshots/20-insufficient-evidence.png"><p><b>20-insufficient-evidence</b>: INSUFFICIENT_EVIDENCE on an idea outside the knowledge base (lab equipment booking): scorers abstain because no retrieved card supports a score</p></div>

<div class="shot"><img src="screenshots/20b-insufficient-evidence-gate.png"><p><b>20b-insufficient-evidence-gate</b>: INSUFFICIENT_EVIDENCE from the evidence gate: "platforms: found 1, need 2"; the other gates show not_checked. Top: the what-if suggestion "Raise competition from 1.5 to 2.5: score 78.5, stable" with Apply</p></div>

<div class="shot"><img src="screenshots/21-live-progress-discover.png"><p><b>21-live-progress-discover</b>: Live run progress (SSE) for Discover: budget step, Ideator / Gap Analyst / Skeptic debate (max 3 rounds), cache hit with no new model calls</p></div>

<div class="shot"><img src="screenshots/21b-live-progress-validate.png"><p><b>21b-live-progress-validate</b>: Live run progress for Validate: intake, budget, 4 parallel scorers, critic challenge, deterministic verdict</p></div>

<div class="shot"><img src="screenshots/22-trace.png"><p><b>22-trace</b>: Trace of run `live-013305` from M13: one record per step with agent, kind, tokens, cost, latency, cache hit</p></div>

<div class="shot"><img src="screenshots/22b-trace-tool-call.png"><p><b>22b-trace-tool-call</b>: Same trace: a `search_kb` tool call by the risk scorer with the evidence ids it returned</p></div>

<div class="shot"><img src="screenshots/23-dashboard.png"><p><b>23-dashboard</b>: AgenticOps dashboard: runs, steps, cost, cost per run, cache-hit rate, fallbacks, approvals, blocked injections, mean latency per agent</p></div>

<div class="shot"><img src="screenshots/24-drift-report.png"><p><b>24-drift-report</b>: Drift report: cards per source, freshness, niche states</p></div>

<div class="shot"><img src="screenshots/24b-drift-verdict-shift.png"><p><b>24b-drift-verdict-shift</b>: Drift report verdict distribution and shift between two eval runs (floor 1.5 → 2.5)</p></div>

<div class="shot"><img src="screenshots/25-retrieval-eval.png"><p><b>25-retrieval-eval</b>: Retrieval gate passing: recall@5 0.754, MRR 0.785 (hybrid + rerank), not below the stored baseline</p></div>

<div class="shot"><img src="screenshots/26-kb-coverage.png"><p><b>26-kb-coverage</b>: KB coverage (`/coverage`): 2,611 cards from 4 sources (devto 698, hackernews 713, github 700, stackexchange 500), recency counts, top niches</p></div>

<div class="shot"><img src="screenshots/29-eval-job.png"><p><b>29-eval-job</b>: The same later run: the evaluation Job on one labelled idea (limit 1), without a model key, so the system returns INSUFFICIENT_EVIDENCE</p></div>

<div class="shot"><img src="screenshots/30-confusion.png"><p><b>30-confusion</b>: `tune.py` on 25 labelled ideas, run after the floor was already tuned to 2.5 (so before = after here); the floor 1.5 → 2.5 before/after matrices are in docs/report/verdict-tuning.md</p></div>

<div class="shot"><img src="screenshots/31-finetune-comparison.png"><p><b>31-finetune-comparison</b>: `compare.py` on Person A's 30 hand-checked test rows (before Person B's half was added): base / fine-tuned / hosted MAE, within ±1, valid JSON, abstain agreement, real evidence ids, latency, cost</p></div>

<div class="shot"><img src="screenshots/31b-finetune-comparison-60.png"><p><b>31b-finetune-comparison-60</b>: `compare.py` on all 60 checked test rows (30 per student, Person B's half AI-assisted): base / fine-tuned / hosted</p></div>

<div class="shot"><img src="screenshots/33-history-compare.png"><p><b>33-history-compare</b>: History page: two validated ideas compared dimension by dimension</p></div>
