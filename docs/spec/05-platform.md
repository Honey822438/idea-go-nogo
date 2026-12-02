# 05 — Platform: repo, git, Docker, CI/CD, Kubernetes (Guide §4, §8, §9)

## Repository layout
```
README.md               how to run everything, step by step (new person starts system with few commands)
docs/                   report, decisions/ (DDRs), ai-usage-log.md, contribution.md, spec/
services/               gateway, ui, orchestrator, scouts, tools, kb, analyst,
                        ideation, validators, scorer, verdict, critic, agentops  (+ common/ schemas)
jobs/                   ingestion, finetune, evaluation
rubrics/  config/  eval/   versioned rubrics; weights & thresholds; labelled sets
k8s/                    manifests (or Helm / Kustomize)
.github/workflows/      pull request checks
Jenkinsfile             delivery pipeline
docker-compose.yml      local development only
.env.example            names, no secrets
```
Each module = its own deployable unit with its own Dockerfile.

## Git workflow
- Protect `main`: no direct pushes, PRs only, required status checks, one review from the other member.
- One issue per task linked to its PR. Small one-purpose branches.
- Conventional commits (`feat(verdict): ...`, `fix(kb): ...`, `test(scouts): ...`).
- **Create one merge conflict on purpose** (two branches edit same lines), resolve in a PR, screenshot it.

## Local setup
1. Docker, kubectl, local Kubernetes (kind/minikube/k3d) whose network plugin **enforces NetworkPolicy** (use Calico or Cilium; kind default does NOT).
2. docker-compose (Postgres, Redis, vector store, services) for development only; target is Kubernetes.
3. Settings in env vars / ConfigMaps; commit `.env.example`.

## Dockerfile pattern
```dockerfile
FROM python:3.12-slim AS build
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir --prefix=/install -r requirements.txt
FROM python:3.12-slim
RUN useradd -m app
WORKDIR /app
COPY --from=build /install /usr/local
COPY src/ ./src/
USER app
EXPOSE 8000
CMD ["uvicorn", "src.main:app", "--host", "0.0.0.0", "--port", "8000"]
```
Rules: one image per module (**≥6 distinct images**), multi-stage, non-root, pinned versions, `.dockerignore`, tagged by **commit SHA** (never only `latest`), scanned in CI (Trivy).

## GitHub Actions (every PR) — all required checks on main
lint + type checks → unit tests (verdict engine) → component tests (UI) → retrieval quality gate (fails below baseline) → docker build → image scan → manifest validation (kubeconform / kubeval).
```yaml
name: pr-checks
on: pull_request
jobs:
  test:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with: { python-version: "3.12" }
      - run: pip install -r requirements-dev.txt
      - run: ruff check . && mypy services
      - run: pytest services/verdict -q
      - run: pytest eval/retrieval -q      # retrieval gate
  docker:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - run: docker build -t gateway:${{ github.sha }} services/gateway
      - uses: aquasecurity/trivy-action@0.24.0
        with: { image-ref: "gateway:${{ github.sha }}", exit-code: "1", severity: "CRITICAL" }
```
(Use a matrix over all services for the docker job; add UI component tests job, e.g. Vitest + Testing Library.)

## Jenkins (after merge, and nightly)
Stages: checkout → build + tag by commit SHA → push to registry → deploy to test cluster → smoke test → (nightly) full evaluation vs stored baseline. Failure stops pipeline; nothing deployed. Rollback: `kubectl rollout undo`.
Jenkins runs in a container with Docker access and cluster kubeconfig (a **Jenkins credential**, never in repo). GitHub webhook can't reach laptop Jenkins → **SCM polling every 2 min** (or ngrok).
```groovy
pipeline {
  agent any
  environment { TAG = "${env.GIT_COMMIT.take(7)}" }
  stages {
    stage('Build')  { steps { sh 'docker build -t gateway:$TAG services/gateway' } }
    stage('Push')   { steps { sh './scripts/push_images.sh $TAG' } }
    stage('Deploy') { steps { sh 'kubectl set image deploy/gateway gateway=registry/gateway:$TAG' } }
    stage('Smoke')  { steps { sh './scripts/smoke_test.sh' } }
    stage('Eval')   { when { triggeredBy 'TimerTrigger' }
                      steps { sh 'kubectl apply -f k8s/eval-job.yaml && ./scripts/check_eval.sh' } }
  }
  post { failure { echo 'Pipeline failed, nothing promoted' } }
}
```
(Build/push/deploy all services, not just gateway. Local registry: kind/minikube registry or `kind load docker-image`.)

## Kubernetes — namespace `idea-validator`
| Object | Used for |
|---|---|
| Deployments + Services | M1 (ui, api — autoscaled), M3, M5, M6, M7, M8+M9 (agents), M10 (model-server), M11, M12, M13 |
| StatefulSet / PVC | Postgres (PVC), Redis (if persistent), vector store |
| CronJobs | Scouts (hourly/daily), ingestion + freshness check |
| Jobs | Evaluation run, fine-tuned model import |
| ConfigMaps | weights, thresholds, floors, rubric versions, budgets |
| Secrets | API keys, DB password |
| Probes / requests / limits | liveness + readiness on every service; requests/limits **from measurements** (`kubectl top`) |
| HPA | On the API gateway |
| Ingress | Single entry point |
| NetworkPolicy | Default deny; only M5 reaches internet; ui reaches api only |
| Rollout | RollingUpdate, `maxUnavailable: 0`, demonstrate `kubectl rollout undo` |
Every workload: liveness + readiness probes, requests + limits, non-root, pinned image. Observability: traces to stdout (JSON lines) + trace volume, metrics endpoint, dashboard, cost per verdict.

Example:
```yaml
apiVersion: apps/v1
kind: Deployment
metadata: { name: verdict }
spec:
  replicas: 2
  selector: { matchLabels: { app: verdict } }
  template:
    metadata: { labels: { app: verdict } }
    spec:
      containers:
      - name: verdict
        image: registry/verdict:abc1234
        ports: [{ containerPort: 8000 }]
        envFrom: [{ configMapRef: { name: verdict-config } }]
        readinessProbe: { httpGet: { path: /ready, port: 8000 } }
        livenessProbe: { httpGet: { path: /health, port: 8000 } }
        resources:
          requests: { cpu: 100m, memory: 128Mi }
          limits:   { cpu: 500m, memory: 256Mi }
---
apiVersion: batch/v1
kind: CronJob
metadata: { name: scout-hn }
spec:
  schedule: "0 */6 * * *"
  jobTemplate:
    spec:
      template:
        spec:
          restartPolicy: OnFailure
          containers:
          - { name: scout, image: registry/scouts:abc1234, args: ["--source", "hn"] }
```
Commands: `kubectl get pods -n idea-validator`, `kubectl logs deploy/verdict -n idea-validator`, `kubectl describe pod <name> -n idea-validator`, `kubectl top pods -n idea-validator`, `kubectl rollout status deploy/gateway -n idea-validator`, `kubectl rollout undo deploy/gateway -n idea-validator`.

## NetworkPolicy
Default-deny **egress** for namespace; then allow DNS, traffic between your services, and internet egress only for M5 pods (by label, e.g. `app: tools`). **Test**: from a non-M5 pod `curl https://example.com` fails; from M5 it works — screenshot both. Put the test in `scripts/netpol_test.sh`.
