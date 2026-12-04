# Idea Generator with Go / No-Go

CS4032 semester project: a system that suggests project ideas (Discover) and gives a GO / PIVOT /
NO-GO / INSUFFICIENT_EVIDENCE verdict on an idea (Validate). The verdict comes from fixed rules in
code, never from a language model.

## What runs today
| Module | Service |
|---|---|
| M1, M2 | `ui`, `gateway` |
| M3 | `orchestrator` |
| M4, M5 | `scouts`, `tools` |
| M6, M6i | `kb` |
| M7, M8, M9 | `analyst`, `ideation`, `validators` |
| M10 | Not served yet: scorers call the hosted model through M5. Fine-tuning scripts are in `jobs/finetune/` |
| M11, M12, M13 | `verdict`, `critic`, `agentops` |

Set `LLM_API_KEY` in `.env` before deploying; without it every scorer abstains and the verdict is
INSUFFICIENT_EVIDENCE.

## Kubernetes
Needs Docker, kind, kubectl, the GitHub CLI (to download the knowledge base snapshot) and Git
Bash or Linux.

```bash
bash scripts/kind_up.sh                    # cluster with Calico, ingress, metrics-server
TAG=$(git rev-parse --short=7 HEAD)
bash scripts/build_images.sh $TAG
bash scripts/push_images.sh $TAG           # loads the images into kind
bash scripts/deploy.sh $TAG
bash scripts/smoke_test.sh                 # http://localhost:8088
bash scripts/netpol_test.sh
```

Rollout and rollback:
```bash
kubectl -n idea-validator rollout status deploy/gateway
kubectl -n idea-validator rollout undo deploy/gateway
kubectl -n idea-validator top pods
kubectl -n idea-validator port-forward svc/agentops 8013:8000   # http://localhost:8013/dashboard
```

## Docker Compose (development)
```bash
cp .env.example .env       # set POSTGRES_PASSWORD and JWT_SECRET
docker compose up --build  # UI on http://localhost:8080
```

## Tests
```bash
python -m venv .venv && . .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
pytest services/verdict -q                       # run one service at a time
(cd services/ui && npm ci && npm test)
```

## More
- [docs/spec/](docs/spec/): requirements and design
- [docs/orchestrator-contract.md](docs/orchestrator-contract.md): what M3 must provide
- [docs/work-split.md](docs/work-split.md): who does what
- [jenkins/README.md](jenkins/README.md): delivery pipeline
- `.dockerignore` is at the root because every image builds from the repository root, so that
  `services/common` can be copied in.
