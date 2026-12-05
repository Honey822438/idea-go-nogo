# Idea Generator with Go / No-Go

CS4032 semester project: a system that suggests project ideas (Discover) and gives a GO / PIVOT /
NO-GO / INSUFFICIENT_EVIDENCE verdict on an idea (Validate). The verdict comes from fixed rules in
code, never from a language model.

## What runs today
| Module | Service |
|---|---|
| M1, M2 | `ui`, `gateway` |
| M3 | `orchestrator` |
| M4, M5 | `scouts`, `tools` |
| M6, M6i | `kb` |
| M7, M8, M9 | `analyst`, `ideation`, `validators` |
| M10 | Not served yet: scorers call the hosted model through M5. Fine-tuning scripts are in `jobs/finetune/` |
| M11, M12, M13 | `verdict`, `critic`, `agentops` |

Set `LLM_API_KEY` in `.env` before deploying; without it every scorer abstains and the verdict is
INSUFFICIENT_EVIDENCE.

## Kubernetes
Needs Docker, kind, kubectl, the GitHub CLI (to download the knowledge base snapshot) and Git
Bash or Linux.

```bash
bash scripts/kind_up.sh                    # cluster with Calico, ingress, metrics-server
TAG=$(git rev-parse --short=7 HEAD)
bash scripts/build_images.sh $TAG
bash scripts/push_images.sh $TAG           # loads the images into kind
bash scripts/deploy.sh $TAG
bash scripts/smoke_test.sh                 # http://localhost:8088
bash scripts/netpol_test.sh
```

Rollout and rollback:
```bash
kubectl -n idea-validator rollout status deploy/gateway
kubectl -n idea-validator rollout undo deploy/gateway
kubectl -n idea-validator top pods
kubectl -n idea-validator port-forward svc/agentops 8013:8000   # http://localhost:8013/dashboard
```

## Docker Compose (development)
```bash
cp .env.example .env       # set POSTGRES_PASSWORD and JWT_SECRET
docker compose up --build  # UI on http://localhost:8080
```

## Tests
```bash
python -m venv .venv && . .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
pytest services/verdict -q                       # run one service at a time
(cd services/ui && npm ci && npm test)
```

## Running the data, agent and model services locally (Person A)
Without Docker for the app services: only Postgres and Redis run in Compose. Run every command from the repo root in Python 3.12 with `.env` loaded.
```bash
python3.12 -m venv .venv && . .venv/bin/activate && pip install -r requirements-dev.txt
docker compose up -d postgres redis
set -a; . ./.env; set +a
export DATABASE_URL=postgresql://$POSTGRES_USER:$POSTGRES_PASSWORD@localhost:5432/$POSTGRES_DB
```

**Environment variables** (names only; values live in `.env`, which is git-ignored, and in K8s Secrets):

| Variable | Used by | Meaning |
|---|---|---|
| `LLM_API_KEY`, `LLM_MODEL` | M5 | Groq key and model (`openai/gpt-oss-120b`). Only M5 sees keys. |
| `GEMINI_API_KEY`, `GEMINI_MODEL` | M5 | Second provider in the fallback chain (`gemini-3.6-flash`) |
| `GITHUB_TOKEN` | M5 | GitHub REST API (`gh auth token`) |
| `TOOLS_CONFIG_PATH` | M5 | Allow-list, rate limits, provider chain (`config/tools.yaml`) |
| `DATABASE_URL` | M6/M6i, M7, drift | Postgres + pgvector |
| `TOOLS_URL`, `KB_URL`, `ANALYST_URL`, `VALIDATORS_URL`, `IDEATION_URL`, `VERDICT_URL`, `CRITIC_URL`, `AGENTOPS_URL` | agents | Service addresses (runtime config, never hard-coded) |
| `RUBRICS_DIR` | M9 | Rubric YAML folder (`rubrics/`) |
| `FT_MODEL_URL` | M10 | Fine-tuned model server; empty means hosted fallback ([runbook](docs/serving-finetuned-model.md)) |
| `ORCHESTRATOR_URL` | eval jobs | M3 address for the eval harness, replay and the labelled run |

**Start the services** (one terminal each, or append `&`):

| Module | Command | Port |
|---|---|---|
| M5 tools | `(cd services/tools && TOOLS_CONFIG_PATH=../../config/tools.yaml uvicorn src.main:app --port 8105)` | 8105 |
| M6 kb | `(cd services/kb && PYTHONPATH=../../services:. uvicorn src.main:app --port 8106)` | 8106 |
| M9 validators | `(cd services/validators && TOOLS_URL=http://localhost:8105 KB_URL=http://localhost:8106 RUBRICS_DIR=$PWD/../../rubrics PYTHONPATH=../../services:. uvicorn src.main:app --port 8107)` | 8107 |
| M7 analyst | `(cd services/analyst && PYTHONPATH=../../services:. uvicorn src.main:app --port 8108)` | 8108 |
| M8 ideation | `(cd services/ideation && TOOLS_URL=http://localhost:8105 KB_URL=http://localhost:8106 PYTHONPATH=../../services:. uvicorn src.main:app --port 8109)` | 8109 |
| M3 orchestrator | `(cd services/orchestrator && VALIDATORS_URL=http://localhost:8107 ANALYST_URL=http://localhost:8108 IDEATION_URL=http://localhost:8109 VERDICT_URL=http://localhost:8111 CRITIC_URL=http://localhost:8112 AGENTOPS_URL=http://localhost:8113 KB_URL=http://localhost:8106 PYTHONPATH=../../services:. uvicorn src.main:app --port 8110)` | 8110 |
| M10 scorer | `(cd services/scorer && TOOLS_URL=http://localhost:8105 PYTHONPATH=../../services:. uvicorn src.main:app --port 8114)` | 8114 |

**Common tasks**

| Task | Command |
|---|---|
| Collect cards (scouts via M5) | `(cd services/scouts && TOOLS_URL=http://localhost:8105 PYTHONPATH=../../services:. python -m src.runner --limit 700 --out ../../data/raw/cards.jsonl)` |
| Ingest (idempotent) | `(cd services/kb && PYTHONPATH=../../services:. python -m src.ingest ../../data/raw/cards.jsonl)` |
| Or restore the KB snapshot | `gh release download kb-snapshot-2026-12-04 -p kb.sql.gz && gunzip -c kb.sql.gz \| psql "$DATABASE_URL"` |
| Search eval (recall@5, MRR) | `PYTHONPATH=.:services python eval/retrieval/run_eval.py` |
| Score one idea (4 scorers) | `curl -XPOST localhost:8107/score_all -H 'content-type: application/json' -d '{"idea":"...","profile":{...}}'` |
| Validate end to end | `POST localhost:8110/runs` with `type: validate`, then `GET /runs/<id>` or `/runs/<id>/events` (SSE) |
| Eval harness (labelled ideas) | `ORCHESTRATOR_URL=http://localhost:8110 AGENTOPS_URL=http://localhost:8113 python jobs/evaluation/run_eval.py` |
| Labelled run → confusion → tuning | `python eval/labelled/run_system.py`, then `PYTHONPATH=.:services python eval/labelled/tune.py --write` |
| Drift report | `python jobs/evaluation/drift.py` → `eval/results/drift_<date>.md` |
| Replay a stored run (no LLM cost) | `KB_URL=http://localhost:8106 VERDICT_URL=http://localhost:8111 python jobs/evaluation/replay.py eval/runs/<run_id>.json` |
| Fine-tuning dataset / hand-check / comparison | `python jobs/finetune/make_dataset.py`, `python jobs/finetune/handcheck.py export\|apply`, `python eval/finetune/compare.py` |

More detail: [docs/data-and-models.md](docs/data-and-models.md).

## More
- [docs/spec/](docs/spec/): requirements and design
- [docs/orchestrator-contract.md](docs/orchestrator-contract.md): what M3 must provide
- [docs/work-split.md](docs/work-split.md): who does what
- [jenkins/README.md](jenkins/README.md): delivery pipeline
- `.dockerignore` is at the root because every image builds from the repository root, so that
  `services/common` can be copied in.
