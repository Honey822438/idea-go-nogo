# Known limits and next steps

| Limit | Consequence | Next step |
|---|---|---|
| Agreement with the labels is 0.20, and the two labellers agree on only half the ideas | the verdicts are not validated | resolve the labels, widen the knowledge base, add a held-out set |
| Validators do not call the M10 service | the fine-tuned model does not yet affect verdicts | point the validators at `SCORER_URL` |
| The fine-tuned model under-scores and rarely abstains | see the fine-tuning section | more hand-checked training rows |
| The critic's claim check compares words | a paraphrased but false claim can pass | an entailment model |
| What-if changes scores directly in M11 | the changed idea is not re-scored from evidence | re-run scorers for an applied change |
| Orchestrator run state is in memory | one replica only; runs are lost on restart | store runs in Redis or Postgres |
| Evidence comes from four developer sites | non-technical ideas often get INSUFFICIENT_EVIDENCE | add sources |
| Free-tier model quotas | runs slow down or fall back under load | paid tier or the local model |
| Deployed on a single-node local cluster | no node-failure tolerance | a managed multi-node cluster |
