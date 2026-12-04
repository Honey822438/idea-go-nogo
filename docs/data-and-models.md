# Data, knowledge base, agents and model (Person A)

All commands run from the repo root with `.env` loaded (`set -a; . ./.env; set +a`) and
`docker compose up -d postgres redis`.

## Data collection (M5 + M4)
| Step | Command |
|---|---|
| Start the tool layer (only internet exit; holds `GITHUB_TOKEN`, `LLM_API_KEY`) | `cd services/tools && TOOLS_CONFIG_PATH=../../config/tools.yaml uvicorn src.main:app --port 8105` |
| Run all scouts (CronJob entry point) | `cd services/scouts && TOOLS_URL=http://localhost:8105 PYTHONPATH=../../services:. python -m src.runner --limit 700 --out ../../data/raw/cards.jsonl` |

Sources: Hacker News (Algolia API), GitHub REST API, Dev.to API, Stack Exchange API. See DDR-003 for why
Reddit and Product Hunt are not used, DDR-004 for LLM calls through M5.

## Ingestion (M6i) and snapshot
```bash
cd services/kb && PYTHONPATH=../../services:. python -m src.ingest ../../data/raw/cards.jsonl \
    --snapshot ../../data/snapshot/cards.jsonl.gz      # idempotent: a re-run adds 0
```
Restore without scraping: release `kb-snapshot-2026-12-04` has `cards.jsonl.gz` (2,611 cards; re-embeds)
and `kb.sql.gz` (pg_dump with embeddings; `gunzip -c kb.sql.gz | psql "$DATABASE_URL"` after
`CREATE EXTENSION vector`).

## Search (M6) and retrieval quality
- API: `cd services/kb && PYTHONPATH=../../services:. uvicorn src.main:app --port 8106` → `POST /search`,
  `GET /evidence/{id}`, `GET /coverage`.
- Hybrid = pgvector cosine (bge-small-en-v1.5) + Postgres full text, reciprocal rank fusion, cross-encoder
  rerank (ms-marco-MiniLM-L-6-v2), filters: source, niche, date range.
- Eval: `python eval/retrieval/run_eval.py` → `eval/results/retrieval.json`. 20 queries in
  `eval/retrieval/queries.yaml`. Measured 2026-12-04: hybrid+rerank recall@5 **0.754**, MRR **0.785**;
  hybrid without rerank 0.621 / 0.727. CI gate fails below `eval/retrieval/baseline.json`.

## Niches and gaps (M7)
`cd services/analyst && PYTHONPATH=../../services:. uvicorn src.main:app --port 8108` → `GET /niches`,
`GET /gaps?niche=`, `POST /recompute` (run after each ingestion).

## Agents
| Service | Port (local) | Endpoint |
|---|---|---|
| validators (M9) | 8107 | `POST /score_all` – 4 scorers in parallel → 6 dimension scores + M11 gate inputs |
| ideation (M8) | 8109 | `POST /generate` (debate ≤3 rounds), `POST /skeptic` |
| orchestrator (M3) | 8110 | `POST /runs`, `GET /runs/{id}`, `GET /runs/{id}/events` (SSE), `/answer`, `/approve` |

Env: `TOOLS_URL`, `KB_URL`, `AGENTOPS_URL`, `CRITIC_URL`, `ANALYST_URL`, `VALIDATORS_URL`, `IDEATION_URL`,
`VERDICT_URL`, `RUBRICS_DIR` (default `rubrics`). Rubrics: `rubrics/*.yaml`, bundle version in `rubrics/VERSION`.

Hosted model: Groq `openai/gpt-oss-120b`. Free tier = 8,000 tokens/min, 1,000 requests/day per model; one
Validate run uses ~5–6k tokens (~$0.0015), so runs are paced by M5's retry-after handling.

## Fine-tuning (M10t)
1. `PYTHONPATH=services:. python jobs/finetune/make_dataset.py` → `jobs/finetune/data/{all,train,test}.jsonl`
   (50 ideas × 6 dimensions = 300 examples, hosted-model drafts, split by idea 40/10).
2. Hand-check the 60 test rows (`needs_hand_check: true`): fix the assistant JSON, then set `checked: true`.
3. Open `jobs/finetune/train_lora.ipynb` in Colab (T4) → QLoRA on Qwen2.5-1.5B-Instruct with
   `jobs/finetune/config.yaml`; download `preds_base.jsonl`, `preds_finetuned.jsonl` into `eval/finetune/`.
4. `python eval/finetune/compare.py base finetuned hosted` → comparison table + `eval/results/finetune_comparison.json`.
Weights are never committed (release asset).
