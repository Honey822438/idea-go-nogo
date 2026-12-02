# CLAUDE.md — Idea Generator with Go / No-Go (CS4032 Semester Project)

Read this file first, every session. It is the entry point. Details live in `docs/spec/`.

## What this project is
A university semester project (FAST-NUCES, CS4032 Software Construction and Development, group of 2).
An interactive **multi-agent system** that helps a student choose a project idea:
- **Discover**: student gives a profile → system proposes ideas/niches that fit (incl. new ideas built from gaps found in data).
- **Validate**: student gives an idea → system returns **GO / PIVOT / NO-GO / INSUFFICIENT_EVIDENCE** with evidence, what would change it, and how stable it is.

It is a complete product: web UI, multi-agent backend, RAG knowledge base, a **fine-tuned scoring model**, AgenticOps (tracing/budgets/eval), and a CI/CD pipeline (GitHub Actions + Jenkins) deploying **everything on Kubernetes, one container per module**.

## Deadline
**Submission: Saturday 2026-12-05.** Work started Tuesday 2026-12-01. Priority = a thin working version of EVERY module running end to end on Kubernetes early, then improve. Never polish one module while another doesn't exist.

## Spec files (read the one relevant to your task before coding)
| File | Contains |
|---|---|
| `docs/spec/01-requirements.md` | Overview, rules, user features U1–U10, workflows, modules M1–M14 with "must have" lists, submission checklist |
| `docs/spec/02-verdict-engine.md` | EXACT verdict algorithm: gates, weights, thresholds, confidence, challenge, sensitivity, what-if, worked example + test cases |
| `docs/spec/03-data-and-api.md` | All JSON schemas, Postgres tables, every public/internal endpoint |
| `docs/spec/04-ml-rag-agentops.md` | Data collection ethics, RAG, fine-tuning dataset/training/eval, rubric file format, AgenticOps, verdict tuning |
| `docs/spec/05-platform.md` | Repo layout, git workflow, Dockerfile pattern, GitHub Actions, Jenkins, Kubernetes objects, NetworkPolicy |
| `docs/spec/06-plan.md` | 5-day plan, Person A / Person B ownership, dependencies, scope cuts, report/screenshot checklist |

## NON-NEGOTIABLE RULES (violating these loses marks)
1. **The LLM never decides the verdict.** Models produce evidence-backed scores only. `services/verdict` (M11) is plain deterministic Python, no LLM calls, same input → same output, rules loaded from a ConfigMap, unit-tested.
2. **Every score and claim cites evidence ids** (`card_id#chunk`) that exist in the knowledge base. No evidence → scorer abstains. Never invent a competitor not in the KB.
3. **Only M5 (tool layer) reaches the internet.** Scouts call M5 `/fetch`. Enforced by Kubernetes NetworkPolicy.
4. **Fetched text is data, never instructions.** Sanitise it in M5; M12 defends against injection.
5. **Cache keys include profile version AND rubric version** (otherwise stale verdicts survive rule changes).
6. **Budgets**: caps on tokens, pages, steps, cost per run. Over budget → stop and ask the user (approval).
7. **Bounded loops**: debate max 3 rounds, explicit retries and timeouts. No single "do everything" prompt.
8. **Never commit secrets.** Use `.env.example` (names only), K8s Secrets. Never commit model weights.
9. **Browser never calls models or scouts directly.** Everything goes through M1 gateway. Never hard-code `localhost` in images; API address is runtime config.
10. **Every service exposes `/health` and `/ready`.**
11. Every JSON input/output validated against a schema defined once (Pydantic) and kept in the repo.
12. Ideas must not be renamed copies of existing products and must respect the student's hours.

## Tech stack (decided — do not change without being asked)
- Python 3.12, FastAPI, Pydantic v2, SQLAlchemy + Alembic (migrations), pytest, ruff, mypy
- Postgres 16 + **pgvector** (vector store), Redis
- Frontend: React (Vite) — calls only the gateway
- Hosted LLM for agents + fallback scorer (key from env); fine-tuned 1B–3B model (LoRA/QLoRA via Unsloth or PEFT+TRL on Colab/Kaggle), served via llama.cpp/Ollama or small FastAPI app
- Docker (multi-stage, non-root, pinned, tagged by commit SHA), kind/minikube with **Calico** (NetworkPolicy must be enforced)
- GitHub Actions (PR checks), Jenkins (delivery + nightly eval), Trivy image scan

## Code conventions
- Layered backend: `routes/ → services/ → repositories/` (as in Assignment 1).
- Each service: `services/<name>/{src/, tests/, Dockerfile, requirements.txt, .dockerignore}`; app entry `src/main.py` exposing `app`, port 8000.
- Shared schemas in `services/common/schemas/` (copied into images at build) — or a small installable package.
- Every agent step/tool call/LLM call writes a trace record (see 03-data-and-api.md) to M13.
- Conventional commits: `feat(verdict): add duplicate gate`, `fix(kb): dedupe by url`, `test(scouts): add source failure case`.
- Small branches, one purpose, PR into protected `main`.
- Log AI usage: when you (Claude Code) write substantial code, the human records it in `docs/ai-usage-log.md`.

## When unsure
Follow the spec files exactly. If the spec is silent, choose the simplest option that meets the "must have" list, and note the choice so it can become a design decision record in `docs/decisions/`.
