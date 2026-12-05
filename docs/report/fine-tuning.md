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
- **Gold labels.** The 60 test rows are checked against the rubric, 30 by each student (`docs/finetune-handcheck.md`). Person B's check was AI-assisted: an AI (Claude) suggested the score and reason for 28 of the 30 rows, which Person B reviewed against the evidence and accepted; the other 2 kept the draft after AI-assisted review. Every row records this in its `note`. Training rows stay as model drafts. This is a form of distillation: the small model learns to imitate the hosted scorer.
- **Size:** 300 rows (240 train / 60 test), 50 ideas. 106 rows (35%) are abstentions (`score: null`), which teaches the model to abstain when evidence is thin.

## Training
QLoRA via Unsloth on a free Colab T4 (`jobs/finetune/train_lora.ipynb`, hyper-parameters in `jobs/finetune/config.yaml`):
- base `Qwen2.5-1.5B-Instruct`, 4-bit;
- LoRA r=16, α=32, dropout 0.05 on all attention and MLP projections;
- 3 epochs, lr 2e-4, effective batch 8, seed 42, max sequence length 3,072;
- loss is computed on the assistant turn only.

The merged weights are exported to GGUF q4_k_m and served by llama.cpp behind M10. Weights are a release asset and never committed.

## Training run (2026-12-05)
- Qwen2.5-1.5B-Instruct, QLoRA via Unsloth on a Colab T4: 3 epochs, 90 steps.
- 216 train rows and 24 validation rows (split by idea).
- 18.5M trainable parameters (1.18% of the model).
- Training loss started at about 2.9 (step 5) and fell over the 3 epochs; validation loss was computed once per epoch on the held-out ideas. The loss-curve screenshot was not captured.
- Exported as GGUF q4_k_m (986 MB) and published as release asset `model-v1`.

**Notebook fixes needed on the day.** The notebook pinned 2024 versions, which broke on today's Colab (Python 3.13). The repository being private also stopped the `git clone`. Fixes:
- one install cell: `pip install -U unsloth unsloth_zoo transformers trl peft accelerate bitsandbytes pyyaml`, then `"protobuf>=5.29.1,<7"` to restore the Google packages;
- the clone cell runs `%cd /content`, `rm -rf repo`, then clones, so a re-run starts clean;
- TRL's renamed arguments (`processing_class`, `max_length`) are chosen at run time;
- the predictions are downloaded in their own cell, before the GGUF export, so they survive if the export runs out of memory.

## Evaluation (`eval/finetune/compare.py`, 60 checked test rows)
All three models answered the same 60 rows (screenshot 31b).

| Model | n | Valid JSON | Score MAE ↓ | Within ±1 | Abstain agreement | Real evidence ids | Latency p50 | Cost / score |
|---|---|---|---|---|---|---|---|---|
| Base Qwen2.5-1.5B (zero-shot) | 60 | 32% | 1.88 | 41% | 89% | – (cites none) | 1.9 s (T4) | $0 |
| **Fine-tuned (ours)** | 60 | **100%** | 1.66 | 52% | 83% | **100%** | **1.6 s (T4)** | $0 |
| Hosted gpt-oss-120b (zero-shot) | 60 | 100% | **0.93** | **76%** | 80% | 100% | 4.8 s* | $0.00023 |

\* Includes waiting on the provider's rate limiter.

The two halves differ. On Person A's 30 rows alone the fine-tuned model was no more accurate than the base model (MAE 1.83 against 1.78; hosted 1.09; screenshot 31). Its advantage on all 60 rows therefore comes from the AI-assisted half and should be read with caution.

**What fine-tuning fixed.**
- **Format:** the base model produced the required JSON on a third of rows (invented keys, markdown fences, wrongly formatted ids). The fine-tuned model returns valid JSON on every row.
- **Citations:** every evidence id it cites exists in the retrieved evidence.
- **Cost:** in M10 this means no retries or hosted fallback for format errors, at $0 per score.

**What it did not fix.** Score accuracy is at best slightly better than the base model (see the two halves above), and the hosted model is clearly better. With 216 training rows the small model learned the output contract, not the rubric's meaning.

**Case where fine-tuning did not help (`ft_004`, risk).**
- *Idea:* a student version of the household health register a community health worker in Turkana County keeps.
- *Hand-checked label:* 1.0: community health data is a regulated domain with legal and privacy risk.
- *Hosted model:* 1.
- *Fine-tuned model:* **5.0**, stating that the register "does not involve sensitive personal data such as medical records", while citing the same two cards as the label.

The JSON is valid and the citations are real, but the judgment is reversed on the dimension where a mistake is most harmful. This is why M10 keeps schema validation and why no verdict rests on one score: the critic (M12) and the deterministic risk gate (M11) still apply.

## Limitations
- The free-tier daily token caps and the Gemini outages on 2026-12-05 meant the dataset was drafted by several hosted models rather than one, so the label style varies slightly. Each row records its drafter. All 300 planned rows were produced.
- Only the 60 test rows are checked, and half of that check was AI-assisted, so those labels are not independent human judgement. Training labels inherit the hosted models' errors.
- 60 test rows give wide confidence intervals, so differences of a few points are not significant.
