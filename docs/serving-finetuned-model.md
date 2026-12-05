# Serving the fine-tuned scorer (M10)

The scorer is `services/scorer` with `POST /score`. For each score it:
1. calls the fine-tuned model at `FT_MODEL_URL`;
2. validates the JSON against the `DimensionScore` schema and checks the cited ids;
3. retries once if the output is invalid;
4. otherwise falls back to the hosted model through M5.

Every fallback is traced to M13 (`kind: decision`, `error: "fallback: ..."`) and counted in `GET /metrics` (`scorer_fallbacks`, `scorer_ft_invalid`, `scorer_ft_unavailable`).

**Today (no model yet):** `FT_MODEL_URL` is empty in `k8s/config.yaml`, so every score is a logged fallback, and `/ready` reports `"fine_tuned": "not configured"`.

## After Colab finishes, do this
1. **Get the GGUF.** The notebook writes `scorer-gguf/*.Q4_K_M.gguf`, about 1 GB. Download it from the Colab file browser, or let the notebook push it.
2. **Publish it.** Never commit it to git (`models/` is git-ignored). **Done for v1:** release `model-v1`, asset `scorer.gguf` (986 MB). Pick one:
   - GitHub release asset:
     ```bash
     gh release create model-v1 --title "scorer-lora@v1" --notes "QLoRA Qwen2.5-1.5B, q4_k_m" \
       "models/Qwen2.5-1.5B-Instruct.Q4_K_M.gguf#scorer.gguf"
     ```
   - Hugging Face: `huggingface-cli upload <you>/idea-scorer-lora scorer-gguf/unsloth.Q4_K_M.gguf scorer.gguf`
3. **Import it into the cluster and switch the scorer over.** One command does it all:
   ```bash
   MODEL_SOURCE=https://github.com/Honey822438/idea-go-nogo/releases/download/model-v1/scorer.gguf \
     scripts/import_model.sh
   # or MODEL_SOURCE=hf:<you>/idea-scorer-lora/scorer.gguf, or MODEL_SOURCE=./scorer.gguf
   ```
   The repo is private, so `curl` needs a token: run `gh release download model-v1 -p scorer.gguf -D models/` first and pass `MODEL_SOURCE=models/scorer.gguf`.

   The script:
   1. downloads the file on your machine, because only M5 may reach the internet from inside the cluster;
   2. computes its sha256;
   3. runs the `model-import` Job and copies the file into the `ft-model-weights` volume, where the Job verifies the checksum;
   4. starts `ft-model` (llama.cpp server, CPU) — its `check-model` initContainer re-verifies the file before the server starts;
   5. sets `FT_MODEL_URL=http://ft-model:8080` and restarts the scorer.

   It ends by printing `/ready`, which should now show `"fine_tuned": "up"`.
4. **Check it.**
   ```bash
   kubectl -n idea-validator port-forward svc/scorer 8014:8000 &
   curl -s localhost:8014/metrics      # scorer_ft_ok grows; scorer_fallbacks stays flat
   ```
5. **Roll back.** Set `FT_MODEL_URL` back to `""` (`kubectl -n idea-validator patch configmap app-config --type merge -p '{"data":{"FT_MODEL_URL":""}}'`), then run `kubectl -n idea-validator rollout restart deploy/scorer`.

## Locally, without Kubernetes
```bash
docker run --rm -p 8080:8080 -v "$PWD/models:/models:ro" \
  ghcr.io/ggml-org/llama.cpp@sha256:274fd90110965ee3c3bf519894745d139eb537c2ea045225c86a9fec8601a21c \
  -m /models/Qwen2.5-1.5B-Instruct.Q4_K_M.gguf --host 0.0.0.0 --port 8080 -c 4096 --alias scorer-lora@v1
cd services/scorer && FT_MODEL_URL=http://localhost:8080 TOOLS_URL=http://localhost:8105 \
  PYTHONPATH=../../services:. uvicorn src.main:app --port 8114
```

Sizing: the 1.5B q4_k_m model needs about 1.3 GB RAM with a 4k context, so the Deployment requests 1.5 Gi. Expect roughly 1–3 s per score on 2 CPU threads.

## Verified locally (2026-12-05)
llama.cpp server plus the scorer with `FT_MODEL_URL=http://localhost:8080` (`/ready` → `"fine_tuned": "up"`). One `POST /score` for demand_pain on the markdown-sync idea, with 5 retrieved evidence chunks:
```json
{"dimension": "demand_pain", "score": 1.0, "confidence": 0.95,
 "evidence_ids": ["card_440394f50790#c0", "card_1212f6d3d194#c2"],
 "reason": "Only one source (card_440394f50790#c0) describes the problem of needing a note-taking application that can sync between Windows, Ubuntu and Android. ...",
 "rubric_version": "demand_pain@v1", "model": "scorer-lora@v1"}
```
`/metrics`: `scorer_ft_ok 1`, `scorer_fallbacks 0`. The JSON is valid and the ids are real. The score is lower than the hosted scorer's (4.0 in run live-013305), which matches the comparison: the fine-tuned model under-scores (see the report).
