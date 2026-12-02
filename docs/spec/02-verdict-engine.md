# 02 — Verdict Engine (M11) — exact algorithm

**Principle.** The language model never outputs the verdict. Models produce evidence-backed scores; a deterministic, unit-tested program (M11) turns them into the verdict. Explainable, repeatable, testable. Decision support, not a prediction of success.

Why: idea-validation frameworks give no formula, so the team defines and defends one. Weighted scoring is standard but weights are subjective and close totals flip → engine reports stability. LLM-judge scores drift unless rubric is locked, evidence required and calibrated against human labels → every score carries evidence ids and a versioned rubric.

Implementation: `services/verdict/` — pure Python, **no LLM, no network, no randomness**. Config (weights presets, thresholds, floor, confidence cutoff, challenge penalties, sensitivity params) loaded from a ConfigMap-mounted YAML (`config/verdict.yaml`), with an engine version string (e.g. `m11@v1`).

## Inputs
- Six dimension scores (schema in 03): `demand_pain, competition, differentiation, feasibility, risk, learning`. Each: `score` 0–5 (higher = better for the student), `confidence` 0–1, `evidence_ids`, `features`.
- Profile (hours_per_week, weeks_available, team_size, skills, compute, goal).
- Gate inputs: number of independent sources + platforms (from evidence), estimated build effort hours, risk blockers list, duplicate product (if any).
- Accepted challenge objections (from M12).

## Step 1 — Hard gates (checked first, in this order; first failure decides)
| Gate | Passes when | If it fails |
|---|---|---|
| Evidence | ≥3 independent sources on ≥2 platforms | **INSUFFICIENT_EVIDENCE** (state what is missing, do not guess) |
| Feasibility | estimated build effort hours ≤ available hours (`hours_per_week × weeks_available × team_size`) | **NO-GO**, hours gap stated |
| Risk | no legal or safety blocker | **NO-GO**, blocker named |
| Duplicate | no existing product with same core features for same user, **unless differentiation ≥ 3** | **NO-GO**, product named |

Record every gate result (`pass` / `fail` / `not_checked`) in `gates`.

## Step 2 — Apply challenge penalties (before scoring)
The Skeptic argues the opposite. For each objection the critic accepts as evidence-backed: matching dimension score −0.5 (**max total −1.0 per dimension**), its confidence −0.1. Unsupported objections are discarded. Clamp score to [0,5], confidence to [0,1].

## Step 3 — Weighted score (0–100)
`score = Σ(weight_d × score_d) / 5` where weights sum to 100 (so max = 500/5 = 100).

Weight presets by goal (starting values; may change with justification):
| Goal | Demand | Compet. | Differ. | Feasib. | Risk | Learn. |
|---|---|---|---|---|---|---|
| startup | 25 | 20 | 20 | 15 | 15 | 5 |
| portfolio | 15 | 15 | 15 | 25 | 10 | 20 |
| course_project | 10 | 10 | 15 | 35 | 10 | 20 |

## Step 4 — Confidence
`confidence = 0.7 × mean(dimension confidences) + 0.3 × min(1, n_sources / 5)`
If `confidence < 0.5` → **INSUFFICIENT_EVIDENCE** (confidence too low; abstain).

## Step 5 — Thresholds (starting values, tuned later): `T_go = 70`, `T_no = 50`, `floor = 1.5`
- **GO**: score ≥ T_go AND no score below floor on the **first five** dimensions (learning excluded from floor).
- **PIVOT**: T_no ≤ score < T_go, OR score ≥ T_go but a floor breach. Name the **weakest dimension**.
- **NO-GO**: score < T_no (score too low).
Edge: exactly 70.0 → GO; exactly 50.0 → PIVOT; score 1.5 is not a floor breach (breach = strictly below).

## Step 6 — Sensitivity (stability)
Recompute the verdict for:
- each of the 6 weights moved **+20% and −20%** (relative, e.g. 25 → 30 / 20), with the difference shared among the other five **in proportion to their weights** so the total stays 100 → 12 runs
- the **least confident** score moved **+1 and −1** (clamped 0–5) → 2 runs
Total 14 runs. If any run changes the verdict → `stability = BORDERLINE` and list what flips it; else `STABLE`. Report `{runs: 14, flipped: n}`.

## Step 7 — What would make this GO
If verdict ≠ GO (and not a gate fail that can't be fixed by scores): find the **smallest change** that changes the verdict to GO — search single-dimension increases in 0.5 steps (up to 5), pick the smallest total increase; tie-break by highest weight. Output list of `{change, dimension, from, to, new_score, new_verdict}` plus whether the new GO is stable. Natural-language "change" text (e.g. "Narrow to a less crowded segment") is produced by an agent, but the **numbers come from the engine**. Applying a change re-runs scorers + engine and creates a new idea **version**.

## Worked example (must be a unit test)
Goal portfolio (15/15/15/25/10/20). Scores: Demand 3.5, Competition 2.0, Differentiation 3.0, Feasibility 4.0, Risk 3.5, Learning 4.5. All gates pass.
1. Weighted sum = 52.5 + 30 + 45 + 100 + 35 + 90 = 352.5 → /5 = **70.5** ≥ 70, no floor breach → **GO**.
2. Feasibility weight −20% (25 → 20); 5 freed points shared over others in proportion (×80/75): (252.5 × 80/75 + 20×4)/5 = (269.33 + 80)/5 ≈ **69.87** → PIVOT → card says **GO, BORDERLINE**.
3. What would make this GO (stably): Competition 2.0 → 3.0 → score **73.5**; under the same weight change ≈ **73.1** → stable GO.

## Required unit tests (`services/verdict/tests/`)
- each gate pass + fail (4 gates × 2), gate order (evidence checked before feasibility, etc.)
- duplicate gate passes when differentiation ≥ 3
- threshold edges: 69.99 / 70.0 / 49.99 / 50.0
- floor breach exactly 1.5 (no breach) vs 1.49 (breach) → PIVOT, weakest named
- learning below floor does NOT block GO
- confidence 0.49 vs 0.5
- challenge: one penalty −0.5, three penalties capped at −1.0, confidence −0.1 each
- sensitivity: worked example → BORDERLINE, flipped ≥ 1; clearly strong idea → STABLE
- weights always sum to 100 after redistribution
- what-if: worked example returns Competition 2→3, score 73.5
- determinism: same input twice → identical output
- each goal preset sums to 100

## Output
Verdict JSON exactly as in `03-data-and-api.md` §2.3.

## Tuning (Guide §10)
Build a labelled set (ideas + profile + human verdict: clear GOs, clear NO-GOs, borderline, thin evidence; both members label independently, resolve differences, record labeller). Run system → confusion matrix vs human. Tune T_go, T_no, floor, weights. **False GO on an expert NO-GO is worse than missing a good idea — report it separately.** Final values in ConfigMap; before/after matrices in report. Don't overfit. Labelled set is NEVER used to train the scoring model.
