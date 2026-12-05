# Hand-checking the 60 fine-tuning test rows

The scorer model is evaluated on 10 held-out ideas × 6 dimensions = **60 rows**. The hosted model drafted them;
a human must confirm or correct each label before the base/fine-tuned/hosted comparison is run.

| File | Who | Ideas (5 × 6 dims = 30 rows) |
|---|---|---|
| `jobs/finetune/data/handcheck_person_a.jsonl` | Person A | ft_004, ft_009, ft_011, ft_016, ft_019 |
| `jobs/finetune/data/handcheck_person_b.jsonl` | Person B | ft_023, ft_025, ft_026, ft_029, ft_045 |

Regenerate with `python jobs/finetune/handcheck.py export` (rows already marked `checked` are kept).

## For each row (one JSON object per line)
1. Read `idea_and_evidence`: the idea plus the evidence chunks, each with its id in brackets, e.g. `[card_6b92b068dc21#c0]`.
2. Open the rubric for the row's `dimension` in `rubrics/<dimension>.yaml`.
3. Check `label` (it starts as a copy of `draft`) and fix it if needed:
   - `score`: 0–5 in steps of 0.5, following the rubric anchors. Use `null` if the evidence does not let you judge.
   - `evidence_ids`: only ids that appear in `idea_and_evidence` and actually support the score. A non-null score needs at least one.
   - `reason`: one or two sentences that cite the ids.
   - `confidence`: 0–1.
4. Set `"checked": true`, `"checked_by": "<your github login>"`, and optionally a short `note`, for example "score 3.5→2: only one platform".
5. Leave `draft` untouched, because it is used to measure how far the hosted model's drafts were from the human labels.

Rules of thumb: never add a competitor that is not in the evidence. A draft that cites no ids but gives a score is wrong: set the score to `null` or cite the right ids.

Budget about 1–2 minutes per row; check the evidence ids first, then the score, and do the 6 dimensions of one idea in one sitting.

## When both files are done
```bash
python jobs/finetune/handcheck.py apply     # writes jobs/finetune/data/test.jsonl with the gold labels
```
Commit the two hand-check files and `test.jsonl`, then run the notebook and `eval/finetune/compare.py`.
