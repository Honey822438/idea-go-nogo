# Resource requests and limits

## How the figures were measured
`kubectl top pods -n idea-validator` (metrics-server) in the CI `cluster` job of pull request #20:
a fresh kind cluster on a GitHub-hosted runner, sampled about one minute after all deployments were
ready and one full Validate run and the network policy test had finished. CI has no model key, so no
hosted model calls were in flight.

| Module | CPU observed | Memory observed | Memory request | Memory limit |
|---|---|---|---|---|
| gateway | 5-72m | 73Mi | 128Mi | 384Mi |
| ui | 1m | 3Mi | 32Mi | 96Mi |
| verdict | 2-34m | 40Mi | 64Mi | 192Mi |
| critic | 3m | 39Mi | 64Mi | 192Mi |
| agentops | 4m | 40Mi | 64Mi | 192Mi |
| tools | 4m | 45Mi | 64Mi | 256Mi |
| scouts | 50m | 43Mi | 64Mi | 256Mi |
| kb | 1504m | 1131Mi | 1200Mi | 1792Mi |
| analyst | 2m | 78Mi | 128Mi | 768Mi |
| validators | 7m | 45Mi | 96Mi | 384Mi |
| ideation | 7m | 44Mi | 96Mi | 384Mi |
| orchestrator | 4m | 45Mi | 96Mi | 384Mi |
| postgres | 22m | 66Mi | 128Mi | 512Mi |
| redis | 7m | 3Mi | 32Mi | 128Mi |

## How the values were chosen
- Memory request: at or above the observed use, with room for a request in flight.
- Memory limit: several times the request, so a spike restarts a pod only when something is wrong.
- `kb` holds the embedding and reranking models in memory; its earlier request (768Mi) was below real
  use, which would have let the scheduler overcommit the node.
- CPU requests are kept low so every module fits on a two-core runner; `kb` peaked at about 1.5 cores
  while loading models and answering its first queries, which its CPU limit of 2 allows.

## Limits of this measurement
- One sample from one run, not a load test. `scorer` and the evaluation job were not measured.
- Idle figures understate memory under concurrent runs.
