# AI-usage log

Claude Code (claude-opus-5-5) generated the items below. The human fills in "What we changed and why".

| Date | Commit/PR | What AI generated | What we changed and why |
|---|---|---|---|
| 2026-12-02 | feat/skeleton | Repo skeleton: folder layout, .gitignore, .env.example, README, CI workflow stub, DDR template | |
| 2026-12-04 | feat/verdict-engine | Shared Pydantic schemas, config/verdict.yaml, M11 verdict engine, API, unit tests, DDR-001 draft | No manual code edits. Checked by CI (lint, types, tests) when it reached main through #9 |
| 2026-12-04 | feat/gateway | Gateway (M1) and profile/session/cache (M2): auth, migrations, runs, cache keys, history, challenge, what-if, tests | No manual code edits. Checked by CI (lint, types, tests) when it reached main through #9 |
| 2026-12-04 | feat/critic-agentops | Critic and guardrails (M12), traces, budgets, registry and dashboard (M13), tests | No manual code edits. Checked by CI (lint, types, tests) when it reached main through #9 |
| 2026-12-04 | feat/ui | React UI (M1): login, profile, discover, validate, live run view, verdict card, history, component tests, nginx runtime config | No manual code edits. Checked by CI (lint, types, tests) when it reached main through #9 |
| 2026-12-04 | feat/platform | Dockerfiles, Compose, Kubernetes manifests, NetworkPolicy, scripts, Jenkinsfile, CI workflow, README | No manual code edits. Followed the failing and then green Actions runs and the conflict with main, and took screenshots; vulnerable base images and libraries were fixed before merge |
| 2026-12-04 | feat/integration | Images and manifests for orchestrator, kb, analyst, validators, ideation; knowledge base loading; end-to-end cluster job in CI; budget and live-progress fixes | No manual code edits. Brought in the partner's change requests (new model name, tool secrets, passing 409 through); checked by the CI cluster run, with screenshots of pods, usage and the network policy test |
| 2026-12-02 | feat/tools (M5) | Tool layer: allow-listed fetcher, robots/rate limits, cache, sanitiser, `/llm` proxy with retry-after, tests | |
| 2026-12-03 | feat/scouts (M4) | HN, GitHub, Dev.to, Stack Exchange scouts calling M5, card normalisation, runner | |
| 2026-12-03 | feat/kb (M6i, M6) | Ingestion with dedupe/chunk/embed, hybrid search + RRF + rerank, `/coverage`, retrieval eval + CI gate, snapshot restore | |
| 2026-12-03 | feat/rubrics | Six rubric YAML files and the rubric loader | |
| 2026-12-04 | feat/validators (M9) | Four scorers, feature computation, citation checks and abstention, `/score_all` | |
| 2026-12-04 | feat/agents (M3, M7, M8) | Orchestrator state machine with SSE and budgets, niche/gap analysis, generator/skeptic debate | |
| 2026-12-04 | feat/finetune (M10t, M10) | Dataset generator, QLoRA notebook and config, comparison script, `/score` with hosted fallback | |
| 2026-12-04 | feat/eval-harness (#22) | Evaluation Job/CronJob, replay, drift report, 30 labelled ideas, confusion matrix | |
| 2026-12-04 | feat/tools-gemini (#21, #24) | Provider chain with Gemini fallback, `drafted_by` per dataset row | |
| 2026-12-05 | fix/eval-dockerfile (#25), #23 | Removed COPY of a missing file from the evaluation image | |
| 2026-12-05 | feat/finetune-dataset | Parallel sharded dataset workers, hand-check export/apply script and instructions, report drafts (KB, AgenticOps, fine-tuning) | |
| 2026-12-05 | feat/scorer-serving (#28) | llama.cpp ft-model Deployment, model-import Job and script, fallback-only test, serving runbook | |
| 2026-12-05 | feat/finetune-eval (#31) | Output-shape fix for zero-shot scoring, hosted prediction script, comparison table additions | |
| 2026-12-05 | feat/labelled-tuning-tools (#32) | Resumable labelled-set runner, one-command threshold tuning | |
| 2026-12-05 | feat/eval-platform (#23) | Repair of the CI workflow; image and manifest for the scorer; evaluation job in k8s; resource requests and limits from measurements | No manual code edits. Checked by CI before merge |
| 2026-12-05 | docs/report-a | DDR-005, DDR-006, README section for Person A services, AgenticOps worked example, screenshot checklist | |
| 2026-12-05 | docs/report-b | Labelling page; second-labeller file with the verdicts given by Malaikaa0, decided with AI-assisted research on existing products | Decided the 30 verdicts, using AI-assisted research on existing products; kept separate from the partner's labels because they differ on 15 |
| 2026-12-05 | docs/report-b | Drafts of the report sections: overview, verdict design, platform, known limits | No manual text edits; accepted DDR-001 and DDR-002 |
| 2026-12-05 | docs/report-b | Platform screenshots with captions; 2 of the 30 person B hand-check rows (drafts kept, reviewed with AI help) | Took the screenshots; merged #28 to #34 and resolved the demo conflict on #30; kept the two drafted scores |
| 2026-12-05 | docs/handcheck-b | Person B hand-check: scores and reasons for 28 rows suggested by Claude, reviewed and accepted by Malaikaa0; gold labels rebuilt, comparison table and report PDF updated | Reviewed the 28 suggestions against the evidence and cross-checked them with own conclusions; accepted them because they matched and were explained more clearly |
