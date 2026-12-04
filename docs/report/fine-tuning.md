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

## Evaluation (`eval/finetune/compare.py`, on the 60 hand-checked rows)
| Model | Valid JSON % | Score MAE ↓ | Within ±0.5 % | Abstain agreement % | Cites only retrieved ids % | Latency p50 |
|---|---|---|---|---|---|---|
| Base Qwen2.5-1.5B | `TODO` | `TODO` | `TODO` | `TODO` | `TODO` | `TODO` |
| **Fine-tuned (ours)** | `TODO` | `TODO` | `TODO` | `TODO` | `TODO` | `TODO` |
| Hosted (gpt-oss-120b) | `TODO` | `TODO` | `TODO` | `TODO` | `TODO` | `TODO` |

Interpretation: `TODO`. Expected: fine-tuning mostly fixes format and citation discipline, while the hosted model stays stronger on nuanced judgments.

## Limitations
- The free-tier daily token caps and the Gemini outages on 2026-12-05 meant the dataset was drafted by several hosted models rather than one, so the label style varies slightly. Each row records its drafter. All 300 planned rows were produced.
- Only the 60 test rows are hand-checked. Training labels inherit the hosted models' errors.
- 60 test rows give wide confidence intervals, so differences of a few points are not significant.
