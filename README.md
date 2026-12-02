# Idea Generator with Go / No-Go

CS4032 semester project: a multi-agent system that suggests project ideas (Discover) and gives a GO / PIVOT / NO-GO / INSUFFICIENT_EVIDENCE verdict on an idea (Validate). It runs on Kubernetes with one container per module.

Start here: [CLAUDE.md](CLAUDE.md) for the project rules, and [docs/spec/](docs/spec/) for the full spec.

## Layout
| Path | Contents |
|---|---|
| `services/` | One folder per module (gateway, ui, orchestrator, scouts, tools, kb, analyst, ideation, validators, scorer, verdict, critic, agentops) plus `common/` schemas |
| `jobs/` | ingestion, finetune, evaluation |
| `rubrics/` | Versioned scoring rubrics, one per dimension |
| `config/` | Verdict weights, thresholds and budgets (mounted as a ConfigMap) |
| `eval/` | Retrieval queries and labelled sets |
| `k8s/` | Kubernetes manifests |
| `docs/` | Spec, decision records, AI-usage log |

## Run locally (development)
```bash
cp .env.example .env          # fill in values
docker compose up -d          # Postgres + pgvector, Redis, services
python -m venv .venv && . .venv/bin/activate
pip install -r requirements-dev.txt
PYTHONPATH=. pytest services/verdict -q
```
Kubernetes deployment steps will be added with `k8s/`.
