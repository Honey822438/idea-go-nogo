# Verdict design (M11)

M11 is plain Python with no model calls, network access or randomness: the same request always gives
the same verdict. Its rules are in `config/verdict.yaml`, mounted as a ConfigMap, and every reply
records the engine, rubric and weight versions. These are also part of the cache key.

## Order of evaluation
1. **Hard gates**, first failure decides:

| Gate | Passes when | Otherwise |
|---|---|---|
| Evidence | at least 3 independent sources on at least 2 platforms | INSUFFICIENT_EVIDENCE |
| Feasibility | estimated effort fits hours/week × weeks × team size | NO-GO, with the gap |
| Risk | no legal or safety blocker | NO-GO, blocker named |
| Duplicate | no existing product with the same core features, unless differentiation ≥ 3 | NO-GO, product named |

2. **Challenge penalties:** each objection the critic accepts takes 0.5 off its dimension (at most 1.0)
   and 0.1 off its confidence.
3. **Abstention:** if any dimension has no evidence-backed score, the result is INSUFFICIENT_EVIDENCE.
4. **Score:** `Σ(weight × score) / 5`, on a 0–100 scale.
5. **Confidence:** `0.7 × mean confidence + 0.3 × min(1, sources / 5)`. Below 0.5 the engine abstains.
6. **Thresholds:** GO at 70 or more with no score below the floor of 2.5 (1.5 before tuning; learning excluded); PIVOT from
   50, or a floor breach, naming the weakest dimension; NO-GO below 50.
7. **Stability:** 14 re-runs (each weight ±20%, the least confident score ±1). Any flip means BORDERLINE.
8. **What would make this GO:** for each dimension, the smallest increase in 0.5 steps that reaches GO.

## Weights by goal
| Goal | Demand | Competition | Differentiation | Feasibility | Risk | Learning |
|---|---|---|---|---|---|---|
| startup | 25 | 20 | 20 | 15 | 15 | 5 |
| portfolio | 15 | 15 | 15 | 25 | 10 | 20 |
| course project | 10 | 10 | 15 | 35 | 10 | 20 |

## Rubrics
Each dimension has a versioned file in `rubrics/` with a question, anchors from 0 to 5, the computed
features, an output schema and examples. A scorer without valid evidence abstains instead of scoring 0.

## Worked example
Portfolio goal; demand 3.5, competition 2.0, differentiation 3.0, feasibility 4.0, risk 3.5,
learning 4.5; all confidences 0.8; five sources on two platforms; all gates pass.

**With the starting floor of 1.5:** score 70.5, so **GO**, confidence 0.86, but **BORDERLINE**: 4 of 14
re-runs give PIVOT (competition weight +20% → 69.42, feasibility weight −20% → 69.87, learning weight
−20% → 69.53, demand −1 → 67.50). The smallest change to a stable GO is feasibility 4.0 → 4.5 (73.0);
competition 2.0 → 3.0, the change named in the specification, also works (73.5).

**With the tuned floor of 2.5:** the same scores give **PIVOT**, stable in all 14 re-runs, because
competition 2.0 is now below the floor. Raising it to 2.5 reaches GO (72.0), though that GO is borderline.

The unit tests in `services/verdict/tests/` cover every gate, each threshold edge, the floor, the
confidence cut-off, challenge penalties, sensitivity, what-if and determinism.

## Tuning
`eval/labelled/tune.py` searched `T_go`, `T_no` and `floor` offline against the labels in
`eval/labelled/ideas.yaml`, preferring fewer false GOs, then agreement, then the smallest change.
25 of the 30 ideas were usable; five runs failed on model quotas. The floor moved from 1.5 to 2.5.

| | Before tuning | After tuning |
|---|---|---|
| Agreement with labels | 0.20 | 0.20 |
| False GOs | 2 | 0 |
| False NO-GOs | 0 | 0 |

The confusion matrices and the reasons for the low agreement (mostly INSUFFICIENT_EVIDENCE outside the
knowledge base) are in `docs/report/verdict-tuning.md`. Tuning and evaluation used the same ideas, so
the "after" figures are optimistic.

**Agreement between labellers.** The second team member labelled the same ideas separately, with
AI-assisted research on existing products (`eval/labelled/second_labeller.yaml`). The two agreed on
15 of 30 (Cohen's kappa 0.28). The differences were not resolved before submission, so the human
reference itself is uncertain.
