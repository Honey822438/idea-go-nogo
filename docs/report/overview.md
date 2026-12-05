# Summary and architecture

## Summary
Students often pick a project idea without checking whether the problem is real, whether it already
exists, or whether it fits their hours. This system helps with both ends of that choice:
- **Discover:** the student gives a profile and receives ideas built from gaps found in collected data.
- **Validate:** the student gives an idea and receives GO, PIVOT, NO-GO or INSUFFICIENT_EVIDENCE, with
  the evidence behind each score, what would change the result, and how stable it is.

Language models only produce evidence-backed scores. A deterministic program decides the verdict.

## Architecture
```mermaid
flowchart LR
  student([Student]) --> ingress[Ingress] --> ui[M1 Web UI]
  ui --> gw[M1 Gateway + M2 profile/cache]
  gw --> orch[M3 Orchestrator]
  gw --> pg[(Postgres + pgvector)]
  gw --> redis[(Redis)]
  orch --> val[M9 Validators] --> kb[M6 Knowledge base] --> pg
  orch --> idea[M8 Ideation] --> analyst[M7 Analyst] --> pg
  orch --> verdict[M11 Verdict engine]
  orch --> critic[M12 Critic]
  scorer[M10 Scorer] --> ft[Fine-tuned model server]
  scouts[M4 Scouts] --> tools[M5 Tool layer] --> net([Internet])
  val --> tools
  idea --> tools
  scorer --> tools
  orch -. telemetry .-> ops[M13 AgenticOps]
  eval[Evaluation job] --> orch
```
Only M5 has a network path to the internet, including to the hosted language model.

## Modules
| Module | Container | Role |
|---|---|---|
| M1 Web UI and gateway | `ui`, `gateway` | The only entrance: login, forms, live progress, verdict card, history |
| M2 Profile, session, cache | inside `gateway` | Postgres tables and migrations, Redis verdict cache |
| M3 Orchestrator | `orchestrator` | Discover and Validate state machines, budgets, approvals |
| M4 Scouts | `scouts` | New data from four sources, on schedule and on demand |
| M5 Tool layer | `tools` | Single exit to the internet: allow-list, rate limits, sanitiser, model proxy |
| M6, M6i Knowledge base | `kb`, ingestion jobs | Hybrid search with reranking, citable evidence ids |
| M7 Analyst | `analyst` | Niches, trends and gaps |
| M8 Ideation | `ideation` | Idea generation and skeptic debate, at most three rounds |
| M9 Validators | `validators` | Four scorers producing six dimensions |
| M10, M10t Scoring model | `scorer`, model server, notebook | Fine-tuned rubric scorer with hosted fallback |
| M11 Verdict engine | `verdict` | Gates, weights, thresholds, sensitivity, what-if |
| M12 Critic and guardrails | `critic` | Claim check, injection scan, input rail |
| M13 AgenticOps | `agentops`, evaluation jobs | Traces, budgets, registry, dashboard, evaluation, drift |
| M14 Platform | CI, Jenkins, `k8s/` | Build, test, scan, deploy, roll back |

## Changes from the proposed architecture
| Change | Reason | Record |
|---|---|---|
| M2 is layered code inside the gateway, not its own service | No separate folder or Kubernetes object was specified for it; one hop and image fewer | DDR-002 |
| Reddit and Product Hunt replaced by Dev.to and Stack Exchange | Terms of service and authentication requirements | DDR-003, DDR-005 |
| Every model call goes through M5 | Keys live in one Secret and the network policy needs one exception | DDR-004 |
| Training rows drafted by several hosted models | Free-tier daily caps and outages | DDR-006 |
| Cases the verdict specification did not cover were decided by the team | Abstention, gate inputs under challenge, what-if output | DDR-001 |
| The validators score with the hosted model directly; the M10 service is deployed beside them but not yet called | Integration not finished | Known limits |
