# Screenshot checklist

The required list is in `docs/spec/01-requirements.md` §3 and `docs/spec/06-plan.md`. Save each file in `docs/report/assets/` under the given file name and put the caption under it in the report.

"A" = Person A, "B" = Person B (who takes it: the owner of the module shown). Cluster commands assume `scripts/kind_up.sh && scripts/deploy.sh` has run. `NS=idea-validator`.

## GitHub and CI/CD (B)
| # | File | What to show | How to produce it | Who |
|---|---|---|---|---|
| 1 | `01-protected-main.png` | Branch protection on `main` (required reviews and checks) | GitHub → Settings → Branches → `main` rule | B |
| 2 | `02-pr-required-checks.png` | A PR with all required checks green | Any merged PR, e.g. #27 → "Checks" | B |
| 3 | `03-merge-conflict.png` | The conflict on GitHub, then the resolved merge | PRs #29/#30, see "Merge-conflict demo" below | A |
| 4 | `04-actions-green.png` | A green GitHub Actions run | Actions → "PR checks" run of #23 (after the fix) | B |
| 5 | `05-actions-failing.png` | A failing GitHub Actions run | Actions → the #23 run before the fix: `images (evaluation)` failed on the missing `services/__init__.py` | A |
| 6 | `06-jenkins-green.png` / `07-jenkins-failing.png` | A green and a failing Jenkins build | Jenkins UI → pipeline → build history | B |
| 7 | `08-trivy.png` | Trivy scan in CI (image tagged by commit SHA) | Actions → `images (kb)` job → Trivy step | B |

## Kubernetes (B, NetworkPolicy test with A)
| # | File | What to show | How to produce it | Who |
|---|---|---|---|---|
| 8 | `09-pods-running.png` | All pods Running/Ready | `kubectl -n idea-validator get pods -o wide` | B |
| 9 | `10-rollout.png`, `11-rollback.png` | Rollout and rollback | `kubectl -n $NS set image deploy/verdict verdict=idea/verdict:<new-sha> && kubectl -n $NS rollout status deploy/verdict`, then `kubectl -n $NS rollout undo deploy/verdict && kubectl -n $NS rollout history deploy/verdict` | B |
| 10 | `12-netpol-test.png` | Internet blocked from a non-M5 pod, allowed from M5 | `scripts/netpol_test.sh` (one terminal showing both results) | B |
| 11 | `13-hpa-resources.png` | HPA and the measured requests/limits | `kubectl -n $NS get hpa; kubectl -n $NS top pods` | B |
| 12 | `14-ft-model-served.png` | Fine-tuned scorer served, fallback logged | After the import (`docs/serving-finetuned-model.md`): `kubectl -n $NS port-forward svc/scorer 8014:8000` and `curl -s localhost:8014/ready; curl -s localhost:8014/metrics` | A |

## Interface (B runs the UI; A checks the agent output)
UI: `kubectl -n $NS port-forward svc/ui 8080:8000`, then open http://localhost:8080.

| # | File | What to show | Who |
|---|---|---|---|
| 13 | `15-profile.png` | Profile form filled (skills, hours, weeks, team, goal) | B |
| 14 | `16-discover.png` | Discover results: niches and ideas, each citing evidence | B |
| 15 | `17-verdict-card.png` | Validate verdict card: verdict, score, gates, evidence links (use the markdown-sync idea from run `live-013305`: PIVOT 67) | B |
| 16 | `18-challenge.png` | Challenge: an objection accepted or rejected, with the score change | B |
| 17 | `19-whatif-v2.png` | What-if: idea version 2 with the changed verdict | B |
| 18 | `20-insufficient-evidence.png` | INSUFFICIENT EVIDENCE (use an obscure idea, e.g. a lab_ "insufficient" idea from `eval/labelled/ideas.yaml`) | B |
| 19 | `21-live-progress.png` | Live run progress (SSE steps) | B |

## AgenticOps, data and model (A)
| # | File | What to show | How to produce it | Who |
|---|---|---|---|---|
| 20 | `22-trace.png` | One run's trace: steps, tools, tokens, latency | `curl -s localhost:8113/runs/live-013305/trace \| python -m json.tool \| head -80` (or the dashboard's run page) | A |
| 21 | `23-dashboard.png` | M13 dashboard | `kubectl -n $NS port-forward svc/agentops 8013:8000`, then open http://localhost:8013/dashboard | B |
| 22 | `24-drift-report.png` | Drift report | Open `docs/report/assets/drift-report.md` in VS Code and press Ctrl+Shift+V (Markdown preview) | A |
| 23 | `25-retrieval-eval.png` | recall@5 / MRR, hybrid vs rerank | `PYTHONPATH=.:services python eval/retrieval/run_eval.py` (terminal) | A |
| 24 | `26-kb-coverage.png` | KB size per source and niches | `curl -s localhost:8106/coverage \| python -m json.tool` | A |
| 25 | `27-budget-approval.png` | A run paused for budget approval | Start a run with a low budget in the UI; the approval prompt appears | B |
| 26 | `28-replay.png` | A stored run replayed with no LLM cost and the same verdict | `KB_URL=http://localhost:8106 VERDICT_URL=http://localhost:8111 python jobs/evaluation/replay.py eval/runs/<run_id>.json` | A |
| 27 | `29-eval-job.png` | Eval Job finished in the cluster | `kubectl -n $NS logs job/eval --tail=40` | A |
| 28 | `30-confusion.png` | Before/after confusion matrix and false GOs | `PYTHONPATH=.:services python eval/labelled/tune.py` (terminal) | A |
| 29 | `31-finetune-comparison.png` | Base / fine-tuned / hosted table | `python eval/finetune/compare.py` (terminal) | A |
| 30 | `32-colab-training.png` | Training and validation loss in Colab | The Colab notebook loss cell | A |

## Merge-conflict demo (A, #29 and #30)
1. On GitHub open **#29** (`demo/conflict-a`) → "Merge pull request". Screenshot the merged state.
2. Open **#30** (`demo/conflict-b`). It now shows "This branch has conflicts that must be resolved". Screenshot it (`03-merge-conflict.png`).
3. Click **Resolve conflicts**. The editor shows `<<<<<<< demo/conflict-b`, `=======`, `>>>>>>> main` around the "Budget about …" line.
4. Keep one combined line, e.g. `Budget about 1–2 minutes per row (30–60 minutes each); check the evidence ids first, then the score.`, and delete the three marker lines.
5. Click **Mark as resolved** → **Commit merge**. Screenshot the resolved diff, wait for checks, then merge #30.
