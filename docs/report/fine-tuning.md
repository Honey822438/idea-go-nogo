# Fine-tuned scoring model (M10t, M10) — Person A

## Task
Given an idea, a rubric and retrieved evidence chunks, output the dimension score as JSON:

```json
{"score": 0-5 | null, "confidence": 0-1, "evidence_ids": [...], "reason": "..."}
```

This is the same contract the hosted scorer meets, so M10 `/score` can serve either model. M10 uses the fine-tuned model at `FT_MODEL_URL` and falls back to the hosted model when it is unavailable.

## Dataset
`jobs/finetune/make_dataset.py` runs the real M9 scorers over seed ideas. There are 40 ideas built from KB niches and 10 deliberately weak ideas, so the model also learns to give low scores and to abstain. Each row is a chat example (system = rubric + rules, user = idea + evidence, assistant = the label) tagged with `idea_id`, `dimension` and `drafted_by`.
- **Split by idea**, not by row, so test ideas are never seen in training: 10 test ideas (60 rows) and the rest for training. A tenth of the training ideas is held out for validation loss.
- **Drafting models.** The drafts come from hosted models, and every row records which one wrote it:

| Model | Rows |
|---|---|
| Groq `openai/gpt-oss-120b` | 90 |
| Groq `openai/gpt-oss-20b` | 126 |
| Groq `qwen/qwen3.8-27b` | 78 |
| Gemini `gemini-3.6-flash` | 6 |

- Rows produced by an infrastructure failure (e.g. "model unavailable") are dropped and regenerated, so abstentions in the data are real "not enough evidence" judgments.
- **Gold labels.** The 60 test rows are hand-checked against the rubric by both students, 30 each (`docs/finetune-handcheck.md`). Training rows stay as model drafts. This is a form of distillation: the small model learns to imitate the hosted scorer.
- **Size:** 300 rows (240 train / 60 test), 50 ideas. 106 rows (35%) are abstentions (`score: null`), which teaches the model to abstain when evidence is thin.

## Training
QLoRA via Unsloth on a free Colab T4 (`jobs/finetune/train_lora.ipynb`, hyper-parameters in `jobs/finetune/config.yaml`):
- base `Qwen2.5-1.5B-Instruct`, 4-bit;
- LoRA r=16, α=32, dropout 0.05 on all attention and MLP projections;
- 3 epochs, lr 2e-4, effective batch 8, seed 42, max sequence length 3,072;
- loss is computed on the assistant turn only.

The merged weights are exported to GGUF q4_k_m and served by llama.cpp behind M10. Weights are a release asset and never committed.

[Placeholder: training/validation loss curve]

## Training run (2026-12-05)
- Qwen2.5-1.5B-Instruct, QLoRA via Unsloth on a Colab T4: 3 epochs, 90 steps.
- 216 train rows and 24 validation rows (split by idea).
- 18.5M trainable parameters (1.18% of the model).
- Exported as GGUF q4_k_m (986 MB) and published as release asset `model-v1`.

**Notebook fixes needed on the day.** The notebook pinned 2024 versions, which broke on today's Colab (Python 3.13). The repository being private also stopped the `git clone`. Fixes:
- one install cell: `pip install -U unsloth unsloth_zoo transformers trl peft accelerate bitsandbytes pyyaml`, then `"protobuf>=5.29.1,<7"` to restore the Google packages;
- the clone cell runs `%cd /content`, `rm -rf repo`, then clones, so a re-run starts clean;
- TRL's renamed arguments (`processing_class`, `max_length`) are chosen at run time;
- the predictions are downloaded in their own cell, before the GGUF export, so they survive if the export runs out of memory.

## Evaluation (`eval/finetune/compare.py`, 60 test rows)
> **Provisional:** these numbers are scored against the *drafted* labels, because the hand-check is not applied yet. They are rerun with `python jobs/finetune/handcheck.py apply && python eval/finetune/compare.py` once both people have checked their 30 rows. The hosted row covers only 9 of 60 rows so far, because gpt-oss-120b hit Groq's 200k tokens/day cap.

| Model | n | Valid JSON | Score MAE ↓ | Within ±1 | Abstain agreement | Real evidence ids | Latency p50 | Cost / score |
|---|---|---|---|---|---|---|---|---|
| Base Qwen2.5-1.5B (zero-shot) | 60 | 32% | 1.67 | 47% | 79% | – (cites none) | 1.9 s (T4) | $0 |
| **Fine-tuned (ours)** | 60 | **100%** | 1.67 | **55%** | 70% | **100%** | **1.6 s (T4)** | $0 |
| Hosted gpt-oss-120b (zero-shot) | 9 | 100% | 1.00 | 67% | 78% | 100% | 19.8 s* | $0.00022 |

\* Hosted latency includes waiting on Groq's rate limiter. A call without waiting takes about 0.7–1 s (see `docs/report/agenticops.md`).

**What fine-tuning fixed.**
- **Format:** the base model produced the required JSON on only 32% of rows. It invented keys (`{"demand_pain": 3, "details": …}`), wrapped replies in markdown fences, and cited ids in the wrong format. The fine-tuned model returns valid JSON on 100% of rows.
- **Citations:** every evidence id it cites exists in the retrieved evidence.
- **Usability:** in M10 that means no retries and no hosted fallback for format errors, at $0 per score.

**What fine-tuning did not fix.**
- **Judgment:** score accuracy did not improve (MAE 1.67 for both).
- **Abstention:** the fine-tuned model almost never abstains (1 of 60 rows), while the labels abstain on 17. This happens even though 35% of training rows are abstentions.
- **Per dimension:** its MAE is lowest on feasibility (0.8) and highest on learning (2.2).

**Case where fine-tuning did not help (`ft_026`, differentiation).**
- *Idea:* "A tool for people who ask: 'Parallel genetic algorithm library for C/C++'".
- *Evidence:* a Stack Exchange question complaining that no widely used parallel GA library exists.
- *Label:* 5.0 ("a gap the idea would fill").
- *Base model:* 5, but in an invalid format.
- *Fine-tuned model:* **1.0**, reasoning that "the idea is essentially a renamed copy of the existing parallel genetic algorithm library mentioned in [card_493daf825d54#c0]".

The model read the *request* for a library as an *existing product*. The format is perfect and the citation is real, but the judgment is inverted. With 216 training rows, the model has learned the output contract much better than the rubric's meaning. That is why M10 keeps schema validation, and why the verdict never depends on one model's score alone: the critic (M12) and the deterministic gates (M11) still apply.

## Limitations
- The free-tier daily token caps and the Gemini outages on 2026-12-05 meant the dataset was drafted by several hosted models rather than one, so the label style varies slightly. Each row records its drafter. All 300 planned rows were produced.
- Only the 60 test rows are hand-checked. Training labels inherit the hosted models' errors.
- 60 test rows give wide confidence intervals, so differences of a few points are not significant.
