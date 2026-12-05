# Report screenshots

Numbers follow `docs/report/screenshot-checklist.md`. A "b" suffix is a second view of the same item. All taken on 2026-12-04/05 on the local stack (UI on localhost:5173 through the gateway) and on GitHub.

| File | Caption |
|---|---|
| `03a-open-prs-incl-conflict-demo.png` | Open pull requests, including the merge-conflict demo PRs #29 and #30 (before the conflict was resolved) |
| `04-actions-green.png` | GitHub Actions `pr-checks` runs: green runs on PRs and on `main` after each merge |
| `05-actions-failing.png` | PR #35 with a failing required check (`test`: the spec's worked-example tests read the tuned config); fixed in the next commit |
| `05b-actions-failing-history.png` | Earlier failing runs (#22/#23: evaluation image copied a missing `services/__init__.py`), then green after the fix |
| `15-profile.png` | Profile form: skills, interests, hours per week, weeks, team size, compute, goal; saved as profile version 2 |
| `17-verdict-card.png` | Validate verdict card: per-dimension score, weight, reason and evidence-id links, gate results, challenge buttons. INSUFFICIENT_EVIDENCE because two scorers timed out (shown as "model unavailable: ReadTimeout") |
| `20-insufficient-evidence.png` | INSUFFICIENT_EVIDENCE on an idea outside the knowledge base (lab equipment booking): scorers abstain because no retrieved card supports a score |
| `21-live-progress-discover.png` | Live run progress (SSE) for Discover: budget step, Ideator / Gap Analyst / Skeptic debate (max 3 rounds), cache hit with no new model calls |
| `21b-live-progress-validate.png` | Live run progress for Validate: intake, budget, 4 parallel scorers, critic challenge, deterministic verdict |
| `22-trace.png` | Trace of run `live-013305` from M13: one record per step with agent, kind, tokens, cost, latency, cache hit |
| `22b-trace-tool-call.png` | Same trace: a `search_kb` tool call by the risk scorer with the evidence ids it returned |
| `23-dashboard.png` | AgenticOps dashboard: runs, steps, cost, cost per run, cache-hit rate, fallbacks, approvals, blocked injections, mean latency per agent |
| `24-drift-report.png` | Drift report: cards per source, freshness, niche states |
| `24b-drift-verdict-shift.png` | Drift report verdict distribution and shift between two eval runs (floor 1.5 → 2.5) |
| `25-retrieval-eval.png` | Retrieval gate passing: recall@5 0.754, MRR 0.785 (hybrid + rerank), not below the stored baseline |
| `33-history-compare.png` | History page: two validated ideas compared dimension by dimension |
