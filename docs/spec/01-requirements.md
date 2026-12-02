# 01 — Requirements (from Semester_Project_Description.pdf)

## 1. Overview
An interactive system that helps a student choose a project. It collects startup ideas, products and niches from public sources (**YC directory, Hacker News, GitHub, Product Hunt or Reddit** — at least 3), organises them into a map of niches and trends, and works in two ways:

- **Discover.** Student gives a profile (skills, hours, team size, compute, goal: `startup | portfolio | course_project`). System proposes ideas and niches that fit, including **new ideas built from gaps** it found in the data.
- **Validate.** Student brings an idea (or picks a proposed one). System returns a verdict **GO, PIVOT, NO-GO or INSUFFICIENT EVIDENCE**, with the evidence behind it, what would change it, and how stable it is.

Complete product: web interface, multi-agent backend, knowledge base (RAG), fine-tuned scoring model, monitoring/evaluation of agents (AgenticOps), and a delivery pipeline that builds, tests and deploys everything on Kubernetes.

### At a glance
- Group size: 2 students
- Required tech: GitHub, GitHub Actions, Jenkins, Docker, Kubernetes, RAG, fine-tuning, AgenticOps
- Deployment: whole system on Kubernetes, one container per module

### Rules
- Both members commit code, review each other's PRs, and must be able to explain the whole system.
- AI coding tools and any library allowed. Keep an **AI-usage log** (what AI wrote, what was changed, why).
- Collect data only via official APIs or pages that allow it; respect robots.txt and rate limits; keep no private data. Never commit keys/passwords.

## 2. What the user can do (acceptance criteria)
| # | User can | Done when |
|---|---|---|
| U1 | Sign up, log in, save a profile | Profile stored, editable, and changes later recommendations |
| U2 | Ask for ideas in a niche or in general (Discover) | Ranked list of ideas returned, each with a verdict and short reason |
| U3 | Watch agents work live | Screen shows running agent, its tool calls and its spend as they happen |
| U4 | Approve/decline an expensive deep search | System states the cost and waits before going over budget |
| U5 | Submit own idea (Validate) and answer clarifying questions | Only questions that change the result are asked, then a verdict card is shown |
| U6 | Read a verdict card | Shows verdict, gates, six scores with evidence links, weights, confidence, stability |
| U7 | Ask "what would make this GO?" | Concrete changes proposed; one can be applied, giving version 2 computed by the engine |
| U8 | Press "Challenge" on a claim | Critic re-checks it against its evidence and defends or removes it |
| U9 | Compare ideas and see history | Past ideas and versions listed; two ideas compare on all six dimensions |
| U10 | See why a verdict is INSUFFICIENT EVIDENCE | Card says what was missing and does not guess |

The same idea can get different verdicts for different students (200 free hours team → GO; solo with 20 hours → NO-GO).

## 3. Architecture
Every module is its own container. Solid flows = requests/data; every module sends telemetry to M13. **Scouts reach the internet only through M5.**

### 3.1 Discover workflow
1. **Request** — student sends profile + niche wish (M1, M2)
2. **Niches** — pick niches and trends that fit (M7 + M6)
3. **Ideator** — proposes ideas citing gap evidence (M8)
4. **Gap Analyst** — adds complaints and missing features (M8 + M6)
5. **Skeptic** — argues against each idea with evidence (M8)
6. **Critic** — keeps only objections backed by evidence (M12)
7. **Validate** — survivors go through the Validate workflow (M9 to M11)
8. **Result** — ranked ideas with verdict cards (M1, M13)

Debate loop: steps 3–6 repeat **up to 3 rounds**; ideas the Skeptic defeats with evidence are dropped.

### 3.2 Validate workflow
1. **Intake** — idea + profile; clarify if needed (M1, M3)
2. **Evidence** — retrieve cards; scout on demand (M6, M4, M5)
3. **Scorers** — 4 scorers run **in parallel**, each with its own rubric (M9 + M10)
4. **Features** — computed numbers from the evidence (M6, M7)
   → scores, features and evidence ids flow on
5. **Verdict** — gates, weights, thresholds, confidence (M11)
6. **Challenge** — Skeptic objects; critic checks claims (M8, M12)
7. **Stability** — sensitivity check and what-would-make-GO (M11)
8. **Card** — verdict card; trace and cost recorded (M1, M13)

The language model gives scores with evidence; **only the Verdict Engine decides the verdict.**

## 4. Modules
| Module | What it does | Must have |
|---|---|---|
| **M1 Web UI and API Gateway** | The only entrance. Chat, live progress, verdict card, approval prompt, history. | API address set at runtime, login, rate limits, input validation, component tests. |
| **M2 Profile, Session and Cache** | Postgres for users, profiles, ideas, versions, runs. Redis for cached verdicts and retrieval. | Migrations. Cache keys include profile and rubric versions. Cache hits are visible. Layered backend (routes, services, repositories). |
| **M3 Orchestrator** | Supervisor running Discover and Validate workflows as **testable state machines**. | Parallel agents, retries and timeouts, stop at budget and ask the user, re-run only what changed, every decision traced. |
| **M4 Scout agents** | Bring in new data from at least 3 sources. | Scheduled (CronJob) and on demand, per-source rate limits and failure handling, internet only through M5. |
| **M5 Tool Layer** | The single controlled exit to the internet. | Connectors, domain allow-list, rate limits, robots.txt, cache, a sanitiser that strips instructions aimed at models, NetworkPolicy so only M5 reaches internet. |
| **M6 Knowledge Base (RAG)** | Searchable memory of ideas; the source of every piece of evidence. | Hybrid search with reranking, filters by date/source/niche, card ids for citations, freshness and coverage tracking, retrieval quality measured on ≥20 hand-written queries. |
| **M6i Ingestion jobs** | Turn fetched pages into idea cards: dedupe, chunk, embed, index. | Repeatable without duplicates. **≥1,500 cards from ≥3 sources.** |
| **M7 Niche and Trend Analyst** | Clusters cards into niches; finds rising, flat, saturated niches and gaps. | Named niches, monthly time series, a list of gaps that feeds M8 and M9. |
| **M8 Idea Generator agents** | Ideator, Gap Analyst and Skeptic debate to propose ideas that fit the profile. | Limited debate rounds, every idea cites its gap evidence, ideas defeated with evidence are dropped. |
| **M9 Validation agents** | Four scorers in parallel: **Demand & Pain, Competition & Differentiation, Feasibility for this student, Risk.** | Own rubric, tools and output schema each. Computed features + model judgment. Every score cites evidence ids, otherwise the scorer abstains. |
| **M10 Scoring Model** | Fine-tuned **1B–3B** model (LoRA/QLoRA) in its own container applying the rubrics. | **≥300 training examples, ≥60 checked by hand.** Fallback to a hosted model. Comparison of base, fine-tuned and hosted models. |
| **M10t Fine-tuning pipeline** | Offline: data, training, evaluation, model. | Data, scripts and documented commands in the repo. |
| **M11 Verdict Engine** | Turns six scores into a verdict by fixed rules. | Plain code, no LLM, same input = same output, rules in a ConfigMap, unit tests for every gate, threshold edge, sensitivity check and what-if. |
| **M12 Critic and Guardrails** | Stops unsupported claims and manipulation. | Claim check against evidence, injection defence (fetched text is data), input rail, approval above budget. |
| **M13 AgenticOps** | Shows, limits and evaluates what agents do. | Tracing per run, budgets, prompt and rubric registry, evaluation harness, drift reports, dashboard. |
| **M14 Platform** | Builds, tests, ships, runs the system. | GitHub with protected main + PRs, GitHub Actions on every PR, Jenkins for delivery, one Docker image per module, full Kubernetes deployment with rollout and rollback. |

Note: 4 scorers produce 6 dimensions — "Competition & Differentiation" scorer outputs both `competition` and `differentiation`; `learning` (Learning & portfolio value) is produced by the Feasibility scorer (it already has the profile/skills) — document this choice in a decision record.

## 6. Submission (via GCR)
1. **GitHub repo link** — code, Dockerfiles, workflows, Jenkinsfile, `k8s/`, fine-tuning data and scripts, rubrics, evaluation sets, README that lets someone else start the system. Markers must be able to open it.
2. **Report** (PDF, ≤10 pages excluding screenshots). Sections:
   - summary and changes from the architecture
   - modules and architecture figure
   - verdict design (gates, weights, thresholds, rubrics, tuning results with **before and after confusion matrix**, one worked example)
   - knowledge base (sources, card counts, retrieval results)
   - fine-tuning (data, settings, comparison table, **one case where it did not help**)
   - AgenticOps results
   - platform (pipeline, Kubernetes design, how requests/limits were measured)
   - known limits and next steps
3. **Screenshots** with one-line captions:
   - protected main and a PR with required checks
   - the merge-conflict PR
   - a green and a failing GitHub Actions run
   - a green and a failing Jenkins run
   - all pods running
   - a rollout and a rollback
   - the NetworkPolicy test
   - the interface: profile, Discover results, verdict card, challenge, what-if version 2, INSUFFICIENT EVIDENCE
   - a trace, the dashboard, and a drift report
   - the retrieval result and the fine-tuning comparison
4. **AI-usage log** and **≥3 design decision records**.
5. **Contribution table**, signed by both members; must match git history.
