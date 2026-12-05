# DDR-006: Mixed drafting models for the fine-tuning dataset

- **Date:** 2026-12-05
- **Status:** accepted
- **Deciders:** Person A

## Context
The fine-tuned scorer (M10t) is trained on 300 examples (50 ideas × 6 dimensions). The labels are drafted by running the real M9 scorers with a hosted model, then the 60 test rows are hand-checked. The plan was to draft everything with one model, Groq `openai/gpt-oss-120b`. On 2026-12-04/05 we hit the free-tier limits:
- Groq allows 8k tokens per minute and **200k tokens per day per model**, and one idea costs about 5k tokens.
- 120b's daily cap ran out after 15 ideas.
- The Gemini fallback (DDR-004) was unusable that night: `gemini-2.0-flash` is retired, and `gemini-3.6-flash` failed 14 of 18 calls with 503s.

The deadline left no time to wait for the cap to reset.

## Options considered
1. **Wait for the daily cap to reset.** Rejected: it would lose about 24 h before the deadline.
2. **Stop at about 90 rows.** Rejected: too little data to fine-tune and evaluate.
3. **Pay for a higher tier.** Not available to us.
4. **Draft the rest with other hosted models that have separate daily caps, record the drafter of every row, and keep the hand-checked test labels as the ground truth.**

## Decision
Option 4. `jobs/finetune/make_dataset.py` writes `drafted_by` on every row and can run as parallel shards (`DATASET_SHARD=i/n`, one output file per worker). Final mix:

| Drafting model | Rows |
|---|---|
| Groq `openai/gpt-oss-120b` | 90 |
| Groq `openai/gpt-oss-20b` | 126 |
| Groq `qwen/qwen3.8-27b` | 78 |
| Gemini `gemini-3.6-flash` | 6 |

The split is by idea (240 train / 60 test). Rows that came from an infrastructure failure (e.g. "model unavailable", invalid twice) were dropped and regenerated, so every abstention left in the data is a judgment that the evidence was too thin. All drafts use the same prompts, rubric versions and evidence retrieval. Only the drafting model differs.

## Consequences
- **Good:** the full 300 rows were produced in about 30 minutes, every row is traceable to its drafter, and the parallel runner is reusable.
- **Bad:** the label style varies between drafters (e.g. how readily they abstain), which adds noise to the training targets. The small model imitates a mixture rather than one teacher.
- **Mitigation:** the 60 test rows are hand-checked, so the evaluation measures agreement with humans, not with any one drafter. If time allows, the training rows can be re-drafted with one model, or `drafted_by` can be used to weight or filter them.
- In the comparison table, the "hosted" baseline is `gpt-oss-120b`, the best single teacher, run on the same 60 rows with an explicit output-shape line (zero-shot).
