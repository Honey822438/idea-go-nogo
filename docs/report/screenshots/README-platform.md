# Platform screenshots: captions

| File | Caption |
|---|---|
| `06-jenkins-green.png` | Jenkins pipeline `ideas`: a green build (tag, build, push, deploy, smoke) |
| `07-jenkins-failing.png` | Jenkins pipeline `ideas`: a failing build, stopped at the failing stage |
| `02b-pr-checks.png` | Pull request #9 with its checks, before the conflict with main was resolved |
| `02c-pr-merged.png` | Pull request #9 merged into main |
| `03b-merge-conflict-pr9.png` | A real merge conflict on pull request #9 (workflow file and Compose file) |
| `03c-pr9-merged-commits.png` | Commits of pull request #9 after the conflict was resolved and it was merged |
| `03d-conflict-markers-pr30.png` | Conflict markers in the GitHub editor, pull request #30 |
| `04b-actions-green-platform.png` | A green GitHub Actions run on pull request #9 |
| `04c-actions-retrieval-gate.png` | A green run including the retrieval quality gate |
| `05c-actions-failing-platform.png` | A failing run: every image build failed the vulnerability scan on pull request #9 |
| `09-pods-running.png` | CI cluster run (kind on a GitHub runner): pods Running and Ready |
| `10-usage-rollout-start.png` | Same CI run: `kubectl top pods`, then a new image set on the verdict deployment to start a rollout |
| `11-rollback.png` | A later CI cluster run: the bad image on the verdict deployment ends in `ErrImagePull` while both old pods keep Running, then `rollout undo` restores it |
| `12-netpol-test.png` | Same CI run: NetworkPolicy test, the verdict pod is blocked and a pod labelled as the tool layer reaches the internet |
| `29-eval-job.png` | The same later run: the evaluation Job on one labelled idea (limit 1), without a model key, so the system returns INSUFFICIENT_EVIDENCE |
| `31b-finetune-comparison-60.png` | `compare.py` on all 60 checked test rows (30 per student, Person B's half AI-assisted): base / fine-tuned / hosted |
