# 03 — Data formats and API (from Guide §2, §3)

All modules exchange JSON. Define each schema **once** (Pydantic), validate every input and output, keep schema files in the repo. Field lists are minimums — you may add.

## Postgres tables
**Application data (M2):**
- `users(id, email, hash, created_at)`
- `profiles(user_id, skills, hours, team, goal, ...)` — full fields per profile schema below, plus `version`
- `ideas(id, user_id, title, source: own|generated)`
- `idea_versions(idea_id, version, text, created_at)`
- `verdicts(version_id, verdict, score, confidence, ...)`
- `dimension_scores(verdict_id, dimension, score, conf, evidence)`
- `approvals(run_id, action, decision)`
- `traces_index(run_id, cost, latency, status)`
- `conversations(idea_id, turns)`
- runs table (run id, type discover/validate, status, user, budget used)

**Knowledge base (M6, M7):**
- `cards(id, name, one_liner, problem, customer, niche, ...)` — full fields per card schema
- `card_sources(card_id, platform, url, fetched_at)`
- `niches(id, name, size, trend_slope)`
- `niche_stats(niche_id, month, launches, mentions)`
- `ingestion_runs(run_id, source, added, dropped)`
- vector store (pgvector): `chunks(chunk_id, card_id, embedding, date, text)`

Relations: cards → niches; chunks → cards; every claim → card ids.
**Files on volumes:** `traces/*.jsonl`, `prompts/` and `rubrics/` (versioned in git), `eval/results/*.json`.
**Redis:** cache keys for verdicts and retrieval, with TTL. Verdict key MUST include `idea_version + profile_version + rubric_version + engine_version + weights_version`.

## 2.1 Idea card (M6)
```json
{ "id": "card_8f21", "name": "ExampleApp", "summary": "One line on what it does",
  "problem": "...", "customer": "...", "niche_tags": ["devtools"],
  "stage": "launched | seed | ... | unknown", "funding_usd": 1500000,
  "source": "hackernews", "url": "https://...", "published_at": "2026-03-02",
  "fetched_at": "2026-11-10", "text": "Cleaned text used for embeddings" }
```
## Student profile (M2)
```json
{ "user_id": "u_12", "skills": ["python", "react"], "hours_per_week": 10,
  "weeks_available": 12, "team_size": 2, "compute": "laptop | free_gpu | paid",
  "goal": "startup | portfolio | course_project", "interests": ["education"] }
```
## 2.2 Evidence item (from M6)
```json
{ "evidence_id": "card_8f21#c2", "card_id": "card_8f21", "quote": "Export is slow",
  "source": "hackernews", "url": "https://...", "retrieved_at": "..." }
```
## Dimension score (M9 using M10)
```json
{ "dimension": "demand_pain", "score": 3.5, "confidence": 0.7,
  "evidence_ids": ["card_8f21#c2", "card_77a1#c0"],
  "features": { "n_sources": 4, "trend_growth": 0.31 },
  "reason": "Short explanation that cites the ids above",
  "rubric_version": "demand_pain@v3", "model": "scorer-lora@v2" }
```
Dimensions: `demand_pain, competition, differentiation, feasibility, risk, learning`. Abstain = `score: null` with reason (no evidence).

## 2.3 Verdict (M11)
```json
{ "idea_id": "idea_5", "version": 2, "run_id": "run_90",
  "verdict": "GO | PIVOT | NO-GO | INSUFFICIENT_EVIDENCE",
  "stability": "STABLE | BORDERLINE", "score": 70.5, "confidence": 0.74,
  "gates": { "evidence": "pass", "feasibility": "pass", "risk": "pass", "duplicate": "pass" },
  "weights": { "demand_pain": 15, "competition": 15, "differentiation": 15,
               "feasibility": 25, "risk": 10, "learning": 20 },
  "thresholds": { "T_go": 70, "T_no": 50, "floor": 1.5 },
  "scores": [ /* six dimension scores */ ], "weakest_dimension": "competition",
  "what_would_make_go": [ { "change": "Narrow to X segment", "new_score": 73.5, "new_verdict": "GO" } ],
  "sensitivity": { "runs": 14, "flipped": 3 },
  "versions": { "engine": "m11@v1", "rubrics": "r5", "profile_weights": "w2" } }
```
Add `missing` (list of what was missing) for INSUFFICIENT_EVIDENCE and `flips` (what flips it) for BORDERLINE.

## Trace record (M13, every step)
```json
{ "run_id": "run_90", "step_id": 12, "parent_step": 9, "agent": "competition_scorer",
  "kind": "tool_call | llm_call | decision", "tool": "search_kb", "input": "...", "output": "...",
  "tokens_in": 812, "tokens_out": 140, "cost_usd": 0.0004, "latency_ms": 930,
  "retries": 0, "model": "scorer-lora@v2", "cache_hit": false, "error": null, "ts": "..." }
```

## 3. API
Names may differ if documented, but every capability must exist. **Every service exposes `/health` (process alive) and `/ready` (can serve now, e.g. DB reachable).**

### Public (M1 gateway)
| Endpoint | Purpose |
|---|---|
| `POST /auth/register`, `POST /auth/login` | Create account, log in (JWT) |
| `GET, PUT /profile` | Read/update profile |
| `POST /discover`, `POST /validate` | Start a run → returns run id |
| `GET /runs/{id}`, `GET /runs/{id}/events` | Status + result; live progress stream (SSE or WebSocket) |
| `POST /runs/{id}/answer`, `POST /runs/{id}/approve` | Answer clarifying question; approve/decline expensive step |
| `POST /ideas/{id}/challenge`, `POST /ideas/{id}/whatif` | Challenge a claim; apply a change → new version |
| `GET /ideas`, `GET /ideas/{id}/versions`, `GET /compare` | History, versions, comparison (six dimensions) |
| `GET /metrics` | Prometheus-style metrics (or JSON) |
Gateway also: rate limits, input validation, auth.

### Internal
| Endpoint | Purpose |
|---|---|
| M5 `POST /fetch` | Fetch for a scout; applies allow-list, rate limit, robots.txt, cache, sanitiser |
| M6 `POST /search` | Query with filters (date, source, niche) → ranked evidence items with ids |
| M10 `POST /score` | In: rubric, idea, evidence. Out: dimension score JSON |
| M11 `POST /verdict`, `POST /whatif` | In: six scores, profile, config. Out: verdict JSON |
| M12 `POST /check` | In: claims with evidence ids. Out: supported or not, per claim |
| M13 `POST /trace`, `GET /runs/{id}/trace` | Write/read trace records |
Suggested extra internal: M3 `POST /runs` (start workflow), M7 `GET /niches`, `GET /gaps`, M8 `POST /generate`, M9 `POST /score_all`.
