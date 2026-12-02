# 06 — Plan, ownership, dependencies (deadline Saturday 2026-12-05)

## Strategy
- Thin version of every module end to end on Kubernetes early; then improve.
- Use a **hosted LLM for scorers from day 1**; fine-tuning runs in parallel on Colab and is plugged in Friday (hosted fallback is a requirement anyway).
- UI built against fake JSON (schemas in 03) until real services exist.
- Write report sections as you go.

## Ownership
**Person A (AI/backend):** M4 scouts, M5 tool layer, M6/M6i KB + ingestion, M7 analyst, M8 ideation agents, M9 scorers, M10/M10t fine-tuning, M3 orchestrator, M12 critic, M13 tracing/budgets, rubrics, eval sets.
**Person B (platform/UI):** repo + protected main, docker-compose, M2 (Postgres/Redis, migrations, auth, profile), M11 verdict engine + tests, M1 gateway + React UI, Dockerfiles, GitHub Actions, Jenkins, all k8s manifests, NetworkPolicy, M13 dashboard, screenshots.

## Day plan
| Day | Person A | Person B |
|---|---|---|
| Tue | Scouts (HN, GitHub, Reddit) via M5 → ingestion → 1,500 cards. 6 rubric YAMLs. | Repo, protected main, docker-compose, Postgres+pgvector/Redis, migrations, auth + profile API. **M11 verdict engine + all unit tests.** |
| Wed | Hybrid RAG + reranking, 20 retrieval queries. 4 scorers on hosted model. Generate 300 training examples, hand-check 60, start Colab LoRA. M7 clustering/gaps. | Dockerfile per module, kind/minikube + Calico, k8s manifests, NetworkPolicy + test, GitHub Actions (all checks). |
| Thu | M3 orchestrator: Validate then Discover (debate ≤3 rounds). M12 critic + challenge. Traces + budgets + approval. | React UI: profile, Discover, live progress (SSE), approval prompt, verdict card, challenge, what-if v2, compare/history, INSUFFICIENT_EVIDENCE view. Jenkins in Docker. |
| Fri | Fine-tuned model behind `/score` + fallback. Base/FT/hosted comparison table. Labelled set (~30 ideas) → confusion matrix → tune thresholds. Behaviour tests + eval harness Job. | Full deploy on k8s, measured requests/limits, HPA, rollout + rollback, merge-conflict PR, failing + green CI and Jenkins runs, dashboard, drift report. |
| Sat | Report, ≥3 decision records, AI-usage log. | All screenshots, README, contribution table. Submit. |

## Dependencies
- **A needs from B:** repo + DB running (Tue morning, first thing); M11 by Thursday (use a stub until then).
- **B needs from A:** real scorers/agents for UI (use fake JSON meanwhile); finished services by Thu night for Friday k8s deploy; working system for result screenshots.
- **Independent:** A — scouts, RAG, rubrics, Colab training. B — auth, M11, Dockerfiles, CI, Jenkins, NetworkPolicy.
- Contract = schemas in `03-data-and-api.md`. Do not change field names without telling the other person.

## Allowed scope cuts (if time runs out)
Drift report = simple JSON/markdown output; dashboard = page reading `/metrics` instead of Grafana; niche clustering = KMeans on embeddings + top keywords; exactly 60 hand-checked examples. Several modules may share code but each still has its own Dockerfile/Deployment.
**Never cut:** M11 as pure code with tests, evidence ids on every score, NetworkPolicy test, the screenshots list, fine-tuning comparison table.

## Final checklist
- [ ] ≥1,500 cards, ≥3 sources, snapshot saved
- [ ] 20 retrieval queries + gate in CI
- [ ] 6 rubric files with anchors 0–5 + examples
- [ ] 300 training examples, 60 hand-checked, split by idea
- [ ] FT model served + fallback logged + comparison table + "did not help" case
- [ ] M11 unit tests incl. worked example
- [ ] Labelled set, before/after confusion matrix, false-GO reported separately
- [ ] Traces, replay command, budgets, approvals, eval Job, drift report, dashboard
- [ ] Behaviour tests: invalid JSON, tool timeout, empty source, poisoned page
- [ ] ≥6 images, SHA tags, Trivy, protected main, required checks, Jenkins (poll), nightly eval
- [ ] All pods running, probes, measured requests/limits, HPA, Ingress, rollout + rollback
- [ ] NetworkPolicy test screenshots
- [ ] U1–U10 all work in UI
- [ ] README, report ≤10 pages, screenshots with captions, AI-usage log, ≥3 DDRs, signed contribution table
