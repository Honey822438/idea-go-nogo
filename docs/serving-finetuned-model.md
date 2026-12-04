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
2. **Publish it.** Never commit it to git. Pick one:
   - GitHub release asset:
     ```bash
     gh release create scorer-lora-v1 --title "scorer-lora@v1" --notes "QLoRA Qwen2.5-1.5B, q4_k_m"
     gh release upload scorer-lora-v1 scorer-gguf/unsloth.Q4_K_M.gguf#scorer.gguf
     ```
   - Hugging Face: `huggingface-cli upload <you>/idea-scorer-lora scorer-gguf/unsloth.Q4_K_M.gguf scorer.gguf`
3. **Import it into the cluster and switch the scorer over.** One command does it all:
   ```bash
   MODEL_SOURCE=https://github.com/Honey822438/idea-go-nogo/releases/download/scorer-lora-v1/scorer.gguf \
     scripts/import_model.sh
   # or MODEL_SOURCE=hf:<you>/idea-scorer-lora/scorer.gguf, or MODEL_SOURCE=./scorer.gguf
   ```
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
docker run --rm -p 8080:8080 -v "$PWD/scorer-gguf:/models:ro" \
  ghcr.io/ggml-org/llama.cpp@sha256:274fd90110965ee3c3bf519894745d139eb537c2ea045225c86a9fec8601a21c \
  -m /models/unsloth.Q4_K_M.gguf --host 0.0.0.0 --port 8080 -c 4096 --alias scorer-lora@v1
cd services/scorer && FT_MODEL_URL=http://localhost:8080 TOOLS_URL=http://localhost:8105 \
  PYTHONPATH=../../services:. uvicorn src.main:app --port 8114
```

Sizing: the 1.5B q4_k_m model needs about 1.3 GB RAM with a 4k context, so the Deployment requests 1.5 Gi. Expect roughly 1–3 s per score on 2 CPU threads.
