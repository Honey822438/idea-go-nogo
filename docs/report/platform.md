# Platform (M14)

## Pipeline
| Stage | Where | What it does |
|---|---|---|
| Checks on every pull request | GitHub Actions | lint, type checks, unit and component tests, retrieval quality gate, UI tests and build |
| Images | GitHub Actions | one multi-stage, non-root image per module, scanned with Trivy; a critical finding with a fix fails the build |
| Manifests | GitHub Actions | schema validation of `k8s/` with kubeconform |
| End to end | GitHub Actions | creates a kind cluster with Calico, deploys everything, runs a full Validate, the network policy test, the evaluation job, and a rollout with rollback |
| Delivery | Jenkins | polls the repository, builds images tagged by commit, deploys, smoke-tests, rolls back on failure |
| Nightly | Jenkins and a CronJob | evaluation of the labelled ideas, drift report |

Jenkins polls because a webhook cannot reach a laptop. The end-to-end stage has no model key, so its
verdicts are INSUFFICIENT_EVIDENCE; it proves the wiring, not the quality of the scores.

## Kubernetes design
- One namespace; a Deployment and Service per module; Postgres as a StatefulSet; Redis.
- Every service has `/health` (liveness) and `/ready` (readiness); `kb` and `analyst` also have a
  startup probe because they load models.
- Containers run as a non-root user, without privilege escalation or Linux capabilities.
- Gateway and verdict engine run two replicas; the gateway also has a HorizontalPodAutoscaler.
- The orchestrator runs exactly one replica with the `Recreate` strategy, because run state is held in
  memory.
- Rules, budgets, tool allow-list and rubrics are ConfigMaps. Secrets are generated or read from an
  untracked file at deploy time and are never in git.
- Images use rolling updates with no unavailable pods; `kubectl rollout undo` restores the previous one.

## Network policy
Outgoing traffic is denied by default. Pods may resolve DNS and call each other; the UI may call only
the gateway; only the tool layer may reach ports 80 and 443 on the internet. The cluster uses Calico so
that the policy is enforced. `scripts/netpol_test.sh` shows the verdict pod being blocked while a pod
labelled as the tool layer succeeds.

## Requests and limits
Values were set from `kubectl top pods` in the end-to-end run; method, figures and the limits of the
measurement are in `docs/resource-measurements.md`. The main correction was the knowledge base, which
used about 1.1 GiB against an earlier request of 768 MiB.

## Problems met and fixes
| Problem | Fix |
|---|---|
| Pod stayed Pending on the two-core CI runner | lowered CPU requests |
| Critical findings in base images and two libraries | system packages upgraded in the build, libraries updated |
| Spend counted twice between orchestrator and budget service | usage is now the run total |
| Live progress stopped after an approval | the UI reconnects to the event stream |
| A merge left two commands in one workflow step, so no checks ran on main | merged into one command |

Screenshots: pull request checks (02b, 02c), merge conflicts (03, 03b–03d), green and failing Actions
runs (04–05c), and from the CI cluster run the pods (09), resource usage with the start of a rollout (10)
and the network policy test (12), and from a later one a failed rollout and `rollout undo` restoring the
deployment (11). Protected main is in screenshot 01. Jenkins: a green build through build, push, deploy and smoke (06) and a failing build (07).
