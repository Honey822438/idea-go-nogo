# Verdict threshold tuning (labelled set)

**Setup.** 30 labelled ideas (`eval/labelled/ideas.yaml`, human verdict + reason). The full system ran once per idea (`eval/labelled/run_system.py`) and cached each verdict request. `eval/labelled/tune.py` then recomputes verdicts offline with the deterministic M11 engine (no model calls) over a grid of `T_go` 55–90, `T_no` 30–70 and `floor` ∈ {1.0, 1.5, 2.0, 2.5}. The objective, in order: fewest false GOs, then highest agreement, then smallest change. Weights and gates were not tuned.

**Coverage.** 25 of 30 ideas are included. lab_06, lab_22, lab_23, lab_25 and lab_30 are excluded because every run failed for infrastructure reasons (model unavailable or timeouts once the Groq daily caps ran out). Runs with infrastructure failures are never cached, so no verdict below comes from an API error.

## Before / after
Before (`T_go=70, T_no=50, floor=1.5`): agreement 0.20, **false GO 2** (lab_05, lab_24), false NO-GO 0

| human \ system | GO | PIVOT | NO-GO | INSUFFICIENT_EVIDENCE |
|---|---|---|---|---|
| GO | 1 | 1 | 0 | 2 |
| PIVOT | 1 | 0 | 0 | 5 |
| NO-GO | 1 | 0 | 0 | 10 |
| INSUFFICIENT_EVIDENCE | 0 | 0 | 0 | 4 |

After (`T_go=70, T_no=50, floor=2.5`): agreement 0.20, **false GO 0**, false NO-GO 0

| human \ system | GO | PIVOT | NO-GO | INSUFFICIENT_EVIDENCE |
|---|---|---|---|---|
| GO | 0 | 2 | 0 | 2 |
| PIVOT | 0 | 1 | 0 | 5 |
| NO-GO | 0 | 1 | 0 | 10 |
| INSUFFICIENT_EVIDENCE | 0 | 0 | 0 | 4 |

**Change: dimension floor 1.5 → 2.5; T_go and T_no unchanged.** No pair of thresholds removed both false GOs. Both had a high weighted total but one weak dimension. Raising the floor means a GO now needs every dimension at 2.5 or above, so those two drop to PIVOT. False GOs are the costliest error here (a student commits a semester to a bad idea), which is why the objective ranks them first. The cost is that the one human GO the system had right (also with a weak dimension) became PIVOT. Agreement stays at 0.20.

## Why agreement is low
21 of 25 ideas end as INSUFFICIENT_EVIDENCE, and only 4 of those match the human label. The engine's own reason splits them into two groups:

| Cause | Ideas | Human labels |
|---|---|---|
| Evidence gate failed (fewer than 3 sources or 2 platforms) | 12: lab_02, 03, 10, 11, 12, 13, 15, 16, 17, 21, 27, 28 | 8 NO-GO, 2 PIVOT, 2 INSUFFICIENT_EVIDENCE |
| Gates passed, at least one scorer abstained | 9: lab_04, 07, 09, 14, 18, 19, 20, 26, 29 | 2 GO, 3 PIVOT, 2 NO-GO, 2 INSUFFICIENT_EVIDENCE |
| API or rate-limit errors | 0 (excluded by design) | — |

1. **The evidence gate runs first.** When an idea falls outside the knowledge base, the system returns INSUFFICIENT_EVIDENCE before the risk and feasibility gates are checked. This covers most of the obvious NO-GOs: lab_11, lab_12 and lab_16 even had risk blockers flagged (illegal or unsafe), but `risk` shows `not_checked`. The order is correct per the spec (no verdict without evidence), but it hides blockers that need no market evidence.
2. **Scorers abstain rather than guess.** In the second group most abstentions are the citation check rejecting a score that cited no evidence ids, or the model abstaining because the retrieved cards were off-topic. This is the intended behaviour (rule 2: no evidence means abstain), but the knowledge base is too narrow for these ideas.
3. **Tuned and evaluated on the same 25 ideas** (no held-out set), so the "after" numbers are optimistic. With n = 25 the result is a sanity check, not a measurement.

## Next steps (engine logic not changed in this submission)
- Check the risk and feasibility gates (and the duplicate gate when a known product is named) before the evidence gate, for blockers that need no market evidence: illegal or unsafe ideas, or effort far above the student's hours. These would become NO-GO instead of INSUFFICIENT_EVIDENCE. This is an ordering change to the spec (`docs/spec/02-verdict-engine.md`) and needs a decision record and new unit tests.
- Broaden the knowledge base (more sources and niches for the thin areas) so fewer ideas fail the gate for coverage reasons.
- Re-run the 5 excluded ideas, add a held-out labelled set, and tune again.

Reproduce: `PYTHONPATH=.:services python eval/labelled/tune.py` (add `--write` to update `config/verdict.yaml`).
