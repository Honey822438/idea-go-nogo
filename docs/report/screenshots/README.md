# Report screenshots

Numbers follow `docs/report/screenshot-checklist.md`. A "b" suffix is a second view of the same item. All taken on 2026-12-04/05 on the local stack (UI on localhost:5173 through the gateway) and on GitHub.

| File | Caption |
|---|---|
| `01-protected-main.png` | Branch protection on `main`: the repository ruleset "Protection" (4 branch rules, targeting 1 branch) |
| `03-merge-conflict.png` | Merge-conflict demo PR #30 (`demo/conflict-b`): both demo branches edited the same line of `docs/finetune-handcheck.md`; resolved on GitHub and merged by Malaikaa0 with 19 checks passing |
| `03a-open-prs-incl-conflict-demo.png` | Open pull requests, including the merge-conflict demo PRs #29 and #30 (before the conflict was resolved) |
| `03b-merge-conflict-resolution.png` | The resolution commit on #30 (`Merge branch 'main' into demo/conflict-b`): the two conflicting "Budget about …" lines combined into one |
| `04-actions-green.png` | GitHub Actions `pr-checks` runs: green runs on PRs and on `main` after each merge |
| `05-actions-failing.png` | PR #35 with a failing required check (`test`: the spec's worked-example tests read the tuned config); fixed in the next commit |
| `05b-actions-failing-history.png` | Earlier failing runs (#22/#23: evaluation image copied a missing `services/__init__.py`), then green after the fix |
| `15-profile.png` | Profile form: skills, interests, hours per week, weeks, team size, compute, goal; saved as profile version 2 |
| `16-discover.png` | Discover results: Ideator / Gap Analyst / Skeptic debate, 3 ideas scored; the first, "AI-Assisted Code Review Companion", gets GO 75.5 (BORDERLINE) with evidence-id links per dimension |
| `16b-discover-nogo-hours.png` | Discover result rejected by the feasibility gate: NO-GO, "needs about 400 hours but 240 are available (gap 160 hours)" |
| `17-verdict-card.png` | Validate verdict card: per-dimension score, weight, reason and evidence-id links, gate results, challenge buttons. INSUFFICIENT_EVIDENCE because two scorers timed out (shown as "model unavailable: ReadTimeout") |
| `18-challenge.png` | Challenge: the critic removes an unsupported differentiation claim ("only 0% of the claim's terms appear in the cited evidence"), score 3 → 2, idea version 3 |
| `18b-challenge-defended.png` | Challenge on another idea: two claims removed after challenge, one defended ("36% of the claim's terms appear in the cited evidence") |
| `19-whatif-v2.png` | What-if applied: "AI-Assisted Code Review Companion" version 2, computed by the engine after Apply (competition 1.5 → 2): GO 77.0, BORDERLINE, with the next stable-GO change (competition 2 → 2.5, score 78.5) offered |
| `20-insufficient-evidence.png` | INSUFFICIENT_EVIDENCE on an idea outside the knowledge base (lab equipment booking): scorers abstain because no retrieved card supports a score |
| `20b-insufficient-evidence-gate.png` | INSUFFICIENT_EVIDENCE from the evidence gate: "platforms: found 1, need 2"; the other gates show not_checked. Top: the what-if suggestion "Raise competition from 1.5 to 2.5: score 78.5, stable" with Apply |
| `21-live-progress-discover.png` | Live run progress (SSE) for Discover: budget step, Ideator / Gap Analyst / Skeptic debate (max 3 rounds), cache hit with no new model calls |
| `21b-live-progress-validate.png` | Live run progress for Validate: intake, budget, 4 parallel scorers, critic challenge, deterministic verdict |
| `22-trace.png` | Trace of run `live-013305` from M13: one record per step with agent, kind, tokens, cost, latency, cache hit |
| `22b-trace-tool-call.png` | Same trace: a `search_kb` tool call by the risk scorer with the evidence ids it returned |
| `23-dashboard.png` | AgenticOps dashboard: runs, steps, cost, cost per run, cache-hit rate, fallbacks, approvals, blocked injections, mean latency per agent |
| `24-drift-report.png` | Drift report: cards per source, freshness, niche states |
| `24b-drift-verdict-shift.png` | Drift report verdict distribution and shift between two eval runs (floor 1.5 → 2.5) |
| `25-retrieval-eval.png` | Retrieval gate passing: recall@5 0.754, MRR 0.785 (hybrid + rerank), not below the stored baseline |
| `26-kb-coverage.png` | KB coverage (`/coverage`): 2,611 cards from 4 sources (devto 698, hackernews 713, github 700, stackexchange 500), recency counts, top niches |
| `30-confusion.png` | `tune.py` on 25 labelled ideas, run after the floor was already tuned to 2.5 (so before = after here); the floor 1.5 → 2.5 before/after matrices are in docs/report/verdict-tuning.md |
| `31-finetune-comparison.png` | `compare.py` on Person A's 30 hand-checked test rows (before Person B's half was added): base / fine-tuned / hosted MAE, within ±1, valid JSON, abstain agreement, real evidence ids, latency, cost |
| `33-history-compare.png` | History page: two validated ideas compared dimension by dimension |
