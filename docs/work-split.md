# Work split (written Fri 2026-12-04, deadline Sat 2026-12-05)

Replaces the ownership table and day plan in `docs/spec/06-plan.md`, which gave Person A much more work and assumed five days.

## Where we are

| Item | State |
|---|---|
| Spec, project rules, folder skeleton | Done |
| `.gitignore`, `.env.example`, DDR template, AI-usage log (1 row) | Done |
| GitHub Actions | Stub only: runs ruff, and verdict tests if they exist |
| M1 to M13 code | **None.** Each service folder holds only a "not built yet" README |
| `services/common`, `rubrics/`, `config/` | Folders do not exist yet |
| `k8s/`, `jobs/`, `eval/` | Empty |
| `docker-compose.yml`, `Jenkinsfile`, Dockerfiles | Missing (README mentions compose, but there is no file) |
| Protected `main` | Not on. GitHub needs a public repo or Pro for this on our private repo |

## Before anyone codes
- [ ] Ask the instructor about an extension.
- [ ] Repo owner: enable branch protection on `main` (public repo or GitHub Pro / Student Pack).
- [ ] Both: Docker Desktop running; `.env` filled in locally (never committed).
- [ ] Get a hosted LLM API key and a GitHub token. Get a Product Hunt token (third data source). Reddit only if the key is already approved.

## Ownership
Points are rough relative effort, used only to balance the split.

### Person A: data, model, agents (42 points)
| Task | Must deliver | Pts |
|---|---|---|
| Rubrics | 6 YAML files, anchors 0 to 5, examples, versioned | 2 |
| M5 tool layer | `/fetch`, allow-list, rate limit, robots.txt, cache, sanitiser | 3 |
| M4 scouts | 3 sources, via M5 only, on demand + CronJob entry point, failure handling | 3 |
| M6i ingestion | Dedupe, chunk, embed, index; at least 1,500 cards; snapshot | 3 |
| M6 knowledge base | Hybrid search + rerank, filters, evidence ids, freshness; 20 queries + retrieval gate | 5 |
| M7 analyst | Clusters, named niches, monthly series, gap list | 3 |
| M9 validators | 4 parallel scorers giving 6 dimensions, computed features, abstain without evidence | 4 |
| M10t fine-tuning | 300 examples, split by idea, Colab LoRA, base / tuned / hosted table, one failure case | 5 |
| M10 scorer service | `/score`, schema check, retry once, hosted fallback, logged | 2 |
| M3 orchestrator | Validate then Discover state machines, SSE events, timeouts, budget stop + approval, clarifying questions | 6 |
| M8 ideation | Ideator, Gap Analyst, Skeptic; at most 3 rounds; gap evidence cited | 3 |
| Eval harness | Eval Job, replay command, 4 behaviour tests (invalid JSON, timeout, empty source, poisoned page) | 2 |
| Drift report | Freshness, niche coverage, verdict distribution shift | 1 |

### Person B: platform, verdict, product (43 points)
| Task | Must deliver | Pts |
|---|---|---|
| Shared schemas | `services/common/schemas` in Pydantic. **First job, A depends on it** | 2 |
| Compose + Dockerfile template | Postgres + pgvector, Redis, one working template | 3 |
| M11 verdict engine | Gates, weights, thresholds, confidence, challenge, sensitivity, what-if; `config/`; unit tests incl. worked example | 5 |
| M2 profile, session, cache | Migrations, auth, profile, ideas/versions, cache keys with profile + rubric versions | 5 |
| M1 gateway | All public endpoints, login, rate limit, validation, SSE pass-through | 4 |
| M1 React UI | U1 to U10, runtime API address, component tests | 6 |
| M12 critic | `/check`, challenge, injection defence, input rail | 3 |
| M13 traces and budgets | `/trace`, run trace, budget counters, approvals, prompt/rubric registry | 3 |
| M13 dashboard | Page reading `/metrics` | 1 |
| GitHub Actions | ruff, mypy, tests, UI tests, retrieval gate, Docker matrix, Trivy, manifest check | 2 |
| Jenkins | Build, SHA tag, push, deploy, smoke test, nightly eval, SCM polling | 3 |
| Kubernetes | kind + Calico, all manifests, probes, limits, HPA, Ingress, NetworkPolicy test, rollout + rollback | 6 |

Each person writes the Dockerfile, `.dockerignore`, `/health`, `/ready` and tests for their own services.

## Shared work, split in half
| Task | Person A | Person B |
|---|---|---|
| Hand-check training examples (60) | 30 | 30 |
| Labelled set (about 30 ideas) | Labels all, independently | Labels all, independently, then resolve together |
| Threshold tuning | Runs the eval, before/after matrices, false-GO count | Updates `config/`, writes the verdict section |
| Report (max 10 pages) | Knowledge base, fine-tuning, AgenticOps, tuning results | Summary, architecture, verdict design, platform, limits |
| Decision records (at least 3) | 2 | 2 |
| Screenshots | Trace, drift report, retrieval result, fine-tuning table | Protected main, PRs, Actions, Jenkins, pods, rollout, NetworkPolicy, UI, dashboard |
| Merge conflict PR | Opens one side | Opens other side and resolves |
| PR reviews | Reviews all of B's PRs | Reviews all of A's PRs |
| AI-usage log, contribution table, signature | Own rows | Own rows |
| README | Data and model commands | Setup and deploy commands |

## Order of work
| When | Person A | Person B | Done together when |
|---|---|---|---|
| 1. First 2 hours | M5 + scouts, start collecting cards; rubrics | Schemas, compose, Dockerfile template, M11 + tests | Schemas merged; cards arriving |
| 2. Fri night | Ingestion, basic search, hosted scorers; generate 300 examples | M2, gateway, kind + Calico, first manifests | A score with real evidence ids reaches M11 |
| 3. Sat early | Start Colab training; orchestrator Validate path | M12, M13 traces, UI profile + validate + verdict card | **Validate works end to end on Kubernetes** |
| 4. Sat midday | Discover, M7, M8, eval run, tuning | Rest of UI, CI, Jenkins, NetworkPolicy test | Discover works |
| 5. Last 5 hours (feature freeze) | Report, comparison table, drift report | Screenshots, rollout + rollback, README | Submitted |

Sleep and a time buffer before the GCR upload are not in this table; set the freeze earlier if the submission hour is early.

## If we run out of time
Cut in this order: Grafana, HPA tuning, drift report polish, compare view, niche quality, clarifying questions, Discover debate rounds (keep 1).

Never cut: M11 as pure code with tests, evidence ids on every score, one container per module on Kubernetes, NetworkPolicy test, fine-tuning comparison table, screenshots, AI-usage log.

Anything not finished goes under "known limits" in the report. Do not fake screenshots, numbers or hand-checked labels.

## Rules for both
- One small branch per task, PR into `main`, reviewed by the other person.
- Commit under your own account; the contribution table must match git history.
- Do not rename schema fields without telling each other.
- Be able to explain the other person's half.
