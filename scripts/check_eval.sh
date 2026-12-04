#!/usr/bin/env bash
# Run the evaluation job and fail unless it evaluated at least one idea and every run got a verdict.
set -euo pipefail
cd "$(dirname "$0")/.."
TAG=${1:?usage: check_eval.sh TAG}
NS=idea-validator
ARGS=${EVAL_ARGS:-'"--only-labelled"'}

kubectl apply -f k8s/eval.yaml
kubectl -n $NS delete job eval-harness --ignore-not-found
sed -e "s/IMAGE_TAG/$TAG/g" -e "s/\"--only-labelled\"/$ARGS/" k8s/eval-job.yaml | kubectl apply -f -

state=
for _ in $(seq 1 ${EVAL_WAIT_POLLS:-720}); do
  state=$(kubectl -n $NS get job eval-harness -o jsonpath='{.status.conditions[?(@.status=="True")].type}')
  case "$state" in *Complete* | *Failed*) break ;; esac
  sleep 10
done
log=$(kubectl -n $NS logs job/eval-harness)
echo "$log"
case "$state" in
  *Complete*) ;;
  *) echo "evaluation job did not complete: ${state:-timed out}"; exit 1 ;;
esac
if ! grep -q '"system_verdict"' <<<"$log"; then
  echo "nothing was evaluated: label ideas in eval/labelled/ideas.yaml"
  exit 1
fi
if grep -q '"system_verdict": null' <<<"$log"; then
  echo "at least one run produced no verdict"
  exit 1
fi
