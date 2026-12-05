#!/usr/bin/env bash
# Import the fine-tuned GGUF into the cluster and switch the scorer to it.
#   MODEL_SOURCE=<https URL of a release asset | hf:<repo>/<file> | local path> scripts/import_model.sh
# The download happens on this machine, not inside the cluster (only M5 may reach the internet).
set -euo pipefail
NS=idea-validator
SRC="${MODEL_SOURCE:?set MODEL_SOURCE to a release-asset URL, hf:<repo>/<file>, or a local .gguf path}"
TMP=$(mktemp -d); trap 'rm -rf "$TMP"' EXIT
case "$SRC" in
  hf:*) p=${SRC#hf:}; curl -fL --retry 3 -o "$TMP/scorer.gguf" "https://huggingface.co/${p%/*}/resolve/main/${p##*/}" ;;
  http*) curl -fL --retry 3 -o "$TMP/scorer.gguf" "$SRC" ;;
  *) cp "$SRC" "$TMP/scorer.gguf" ;;
esac
(cd "$TMP" && sha256sum scorer.gguf > scorer.gguf.sha256 && cat scorer.gguf.sha256)

kubectl -n $NS delete job model-import --ignore-not-found
kubectl apply -f k8s/ft-model.yaml
kubectl -n $NS scale deploy/ft-model --replicas=0
kubectl -n $NS wait --for=condition=Ready pod -l app=model-import --timeout=180s
POD=$(kubectl -n $NS get pod -l app=model-import -o jsonpath='{.items[0].metadata.name}')
kubectl -n $NS cp "$TMP/scorer.gguf" "$POD:/models/scorer.gguf"
kubectl -n $NS cp "$TMP/scorer.gguf.sha256" "$POD:/models/scorer.gguf.sha256"
kubectl -n $NS exec "$POD" -- touch /models/.upload-done
kubectl -n $NS wait --for=condition=complete job/model-import --timeout=300s

kubectl -n $NS scale deploy/ft-model --replicas=1
kubectl -n $NS rollout status deploy/ft-model --timeout=300s
kubectl -n $NS patch configmap app-config --type merge -p '{"data":{"FT_MODEL_URL":"http://ft-model:8080"}}'
kubectl -n $NS rollout restart deploy/scorer && kubectl -n $NS rollout status deploy/scorer --timeout=180s
kubectl -n $NS exec deploy/scorer -- python -c "import urllib.request;print(urllib.request.urlopen('http://localhost:8000/ready').read().decode())"
