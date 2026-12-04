# Orchestrator (M3) contract

What the gateway expects. Schemas are in `services/common/schemas/run.py`.

| Call from gateway | Body | Reply |
|---|---|---|
| `POST /runs` | `StartRun` | any JSON object, 2xx |
| `GET /runs/{id}` | | `RunState` |
| `GET /runs/{id}/events` | | Server-sent events |
| `POST /runs/{id}/answer` | `{"answer": "..."}` | any JSON object |
| `POST /runs/{id}/approve` | `{"approved": true}` | any JSON object |

## Events
Each `data:` line is one JSON object; the stream ends when the run finishes or needs input.

```json
{"agent": "competition_scorer", "kind": "tool_call", "tool": "search_kb",
 "message": "found 6 cards", "cost_usd": 0.0004, "status": "running"}
```

`cost_usd` is the run's total so far. `/budget/check` also takes run totals.

## Completed runs
- Each `VerdictCard` holds the exact `VerdictRequest` sent to M11, M11's `Verdict`, and the
  `EvidenceItem`s behind the scores. Challenge and what-if need all three.
- For `validate`, keep the `idea_id` and `version` from `StartRun`.
- For `discover`, any placeholder idea id is fine; the gateway creates the idea.

## Other services the orchestrator can call
| Service | Endpoint |
|---|---|
| verdict (M11) | `POST /verdict`, `POST /whatif` |
| critic (M12) | `POST /check`, `POST /scan`, `POST /input-rail` |
| agentops (M13) | `POST /trace`, `GET /runs/{id}/trace`, `POST /budget/check`, `POST /budget/approve`, `GET /registry` |
