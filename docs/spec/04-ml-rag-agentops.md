# 04 — Data collection, RAG, Fine-tuning, AgenticOps (Guide §5, §6, §7, §10)

## Data collection and ethics (M4, M5, M6i)
- **Official APIs first**: Hacker News (Firebase API — Show HN / Ask HN / "Ask HN: who wants…" complaints), GitHub (REST API — trending/topic repos, issues as complaints), Reddit and Product Hunt (official APIs with keys). YC directory only if terms allow. Avoid scraping HTML where an API exists. Read terms + robots.txt for any site.
- Per-domain rate limits, clear User-Agent, caching, back-off on errors.
- No logins, no private data. Keep only what a card needs (name, public text, public URL).
- Every card keeps its source and URL; verdict card links to them.
- **Fetched text is data** — may contain instructions aimed at models; never obey (M5 sanitiser strips them, M12 defends).
- Keep a **snapshot** of card data (e.g. `data/snapshot/cards.jsonl.gz` or DB dump via release asset) so the system doesn't depend on websites being up.
- Scouts: CronJob (e.g. every 6h) and on demand; per-source failure handling (one source down ≠ run fails); all HTTP through M5 `/fetch`.

## Ingestion (M6i)
Fetch → normalise to card schema → **dedupe** (by URL + name similarity) → chunk (keep `card_id` on every chunk, chunk id `card_id#cN`) → embed → index. Idempotent: re-running adds no duplicates. Record `ingestion_runs(added, dropped)`. Target **≥1,500 cards from ≥3 sources**.

## Knowledge base (M6)
- **Hybrid search**: pgvector cosine + Postgres full-text (BM25-like), merge (e.g. reciprocal rank fusion), then **rerank** (cross-encoder such as `BAAI/bge-reranker-base` or `cross-encoder/ms-marco-MiniLM-L-6-v2`).
- Filters: date range, source, niche. Returns evidence items with ids.
- Freshness + coverage tracking (cards per source/niche, age distribution).
- **Retrieval quality**: ≥20 hand-written queries with expected card ids in `eval/retrieval/queries.yaml`; measure recall@5 / MRR; pytest gate fails if below stored baseline (runs in GitHub Actions).

## Niche and Trend Analyst (M7)
Cluster card embeddings (KMeans/HDBSCAN), name each cluster (LLM or top keywords), compute monthly time series (`launches`, `mentions`) → trend slope → rising / flat / saturated. **Gaps** = frequent complaints / missing features with few products addressing them → list feeds M8 and M9.

## Agents (M8, M9)
- M8: Ideator proposes ideas fitting profile, each citing gap evidence ids; Gap Analyst adds complaints/missing features; Skeptic argues against with evidence; M12 Critic keeps evidence-backed objections. Max 3 rounds. Defeated ideas dropped. Reject renamed copies of existing products.
- M9: four scorers in parallel, each with own rubric, tools (search_kb, compute_features), output schema. Score = computed features (code) + model judgment (M10). No evidence ids → abstain.
- Clarifying questions (Validate intake): ask only questions whose answer changes the result (e.g. missing hours/skills, unclear target user).

## Rubric files (`rubrics/<dimension>.yaml`, versioned)
One file per dimension, anchor for every score 0–5, at least one worked example per level:
```yaml
dimension: demand_pain
version: 3
scale: 0-5   # higher is better for the student
anchors:
  5: "Five or more independent sources on 2+ platforms show the same recurring problem, with growth in the last 6 months."
  4: "..."
  3: "Two or three sources show the problem, no clear growth."
  2: "..."
  1: "A single weak or old mention."
  0: "No evidence of the problem."
features: [n_sources, n_platforms, complaint_count, trend_growth]
output_schema: score, confidence, evidence_ids, reason
examples:
  - { input: "...", expected: { score: 5, evidence_ids: ["..."] } }
```
Dimension meaning of a 5: Demand = many independent sources show same strong recurring problem; Competition = few/weak direct competitors; Differentiation = clear gap existing products don't address; Feasibility = fits student's hours, skills, compute with margin; Risk = no legal/privacy/safety/platform-dependency concern; Learning = teaches skills student wants and shows well on CV.

## Fine-tuning (M10, M10t) — goal: cheaper, faster, more consistent rubric/format following, NOT smarter than hosted
### Dataset (`jobs/finetune/data/`)
1. ≥300 (idea, evidence, dimension) examples from the KB, covering all six dimensions and all score levels.
2. Draft labels with a hosted model using the rubric; **check ≥60 by hand** and fix; mark `checked: true`. Hand-checked ones are the test set.
3. **Split by idea, not by row** (80/20) — an idea never in both train and test. Never use ideas from the verdict labelled set (tuning) for training.
4. JSONL, one per line:
```json
{"messages": [
 {"role": "system", "content": "Score the idea on demand_pain using rubric demand_pain@v3. Reply with JSON only."},
 {"role": "user", "content": "IDEA: ... EVIDENCE: [card_8f21#c2] ... [card_77a1#c0] ..."},
 {"role": "assistant", "content": "{\"score\": 3.5, \"confidence\": 0.7, \"evidence_ids\": [\"card_8f21#c2\"], \"reason\": \"...\"}"}]}
```
### Train and serve
- Free GPU (Colab/Kaggle), LoRA/QLoRA on 1B–3B open model (e.g. Qwen2.5-1.5B/3B-Instruct, Llama-3.2-1B/3B-Instruct), HF PEFT + TRL or Unsloth. Few epochs, watch validation loss; record rank, lr, epochs, batch size in repo (`jobs/finetune/config.yaml`). Notebook + script + documented commands committed.
- Merge adapter into base; optionally quantise (GGUF) for CPU.
- Serve in own container (llama.cpp / Ollama / small FastAPI) behind `POST /score`, `/health`, `/ready`. **No weights in git** — release asset or registry; K8s Job imports model. Requests/limits from measurements.
- Validate every output against schema. Invalid → retry once → fall back to hosted model, **log the fallback** (metric + trace).
### Evaluate (`eval/finetune/`)
Base vs fine-tuned vs hosted on hand-checked test examples, one table: MAE vs human, share within 1 point, valid-JSON rate, share of real evidence ids, latency, cost per score. Plus **one example where fine-tuning did not help** and why.

## AgenticOps (M13)
| Capability | Build |
|---|---|
| Tracing | Every agent step, tool call, model call → trace record under one run id. **Replay command** re-runs a stored run using recorded tool results. |
| Budgets | Caps on tokens, pages, steps, cost per run; enforced in orchestrator and tool layer. Over budget → stop or ask user. |
| Prompt & rubric registry | Versioned files; each verdict records versions used; a change = new version + new evaluation. |
| Evaluation harness | Runs system on labelled ideas, scores verdicts (agreement, confusion matrix). Also checks behaviour: tools used, evidence cited, budget kept, injection resisted. Runs as K8s Job and nightly from Jenkins. |
| Drift reports | After each ingestion: data freshness, niche coverage, shift in verdict distribution. |
| Dashboard | Cost per verdict, latency per agent, cache hit rate, fallbacks, approvals, blocked injections (Prometheus+Grafana, or a page reading `/metrics`). |

**Behaviour tests**: record model responses once, replay in tests (fast, free, no model). Cover at least: invalid JSON from a scorer, a tool timeout, an empty source, a poisoned page (prompt injection).
