#!/usr/bin/env bash
# Apply all manifests with the given image tag. Secrets are generated once and never stored in git.
set -euo pipefail
cd "$(dirname "$0")/.."
TAG=${1:?usage: deploy.sh TAG}
NS=idea-validator
kubectl apply -f k8s/namespace.yaml

if ! kubectl -n $NS get secret app-secrets >/dev/null 2>&1; then
  password=${POSTGRES_PASSWORD:-$(openssl rand -hex 16)}
  jwt=${JWT_SECRET:-$(openssl rand -hex 32)}
  kubectl -n $NS create secret generic db-secret --from-literal=POSTGRES_PASSWORD="$password"
  kubectl -n $NS create secret generic app-secrets \
    --from-literal=JWT_SECRET="$jwt" \
    --from-literal=DATABASE_URL="postgresql+psycopg://ideas:$password@postgres:5432/ideas"
fi

rules() {
  kubectl -n $NS create configmap "$1" --from-file="$2" --dry-run=client -o yaml | kubectl apply -f -
}
rules verdict-rules config/verdict.yaml
rules budget-rules config/budgets.yaml
rules tools-rules config/tools.yaml
rules rubric-files rubrics

# keys for the tool layer come from the environment or the untracked .env file
setting() { { [ -f .env ] && grep -E "^$1=" .env | head -1 | cut -d= -f2- | tr -d '\r"'; } || true; }
args=()
for key in LLM_API_KEY LLM_MODEL LLM_PROVIDER GITHUB_TOKEN; do
  value=${!key:-$(setting $key)}
  if [ -n "$value" ]; then args+=(--from-literal=$key="$value"); fi
done
if [ ${#args[@]} -gt 0 ]; then
  kubectl -n $NS create secret generic tools-secrets "${args[@]}" --dry-run=client -o yaml | kubectl apply -f -
else
  echo "warning: no LLM_API_KEY, scorers will abstain"
fi

password=$(kubectl -n $NS get secret db-secret -o jsonpath='{.data.POSTGRES_PASSWORD}' | base64 -d)
kubectl -n $NS create secret generic kb-secrets \
  --from-literal=DATABASE_URL="postgresql://ideas:$password@postgres:5432/ideas" \
  --dry-run=client -o yaml | kubectl apply -f -

for file in config postgres redis networkpolicy ingress; do
  kubectl apply -f "k8s/$file.yaml"
done
kubectl -n $NS rollout status statefulset/postgres --timeout=300s
bash scripts/load_kb.sh
sed "s/IMAGE_TAG/$TAG/g" k8s/eval.yaml | kubectl apply -f -
for name in verdict critic agentops tools kb analyst validators scorer ideation orchestrator scouts gateway ui; do
  sed "s/IMAGE_TAG/$TAG/g" "k8s/$name.yaml" | kubectl apply -f -
done
for name in verdict critic agentops tools kb analyst validators scorer ideation orchestrator scouts gateway ui; do
  kubectl -n $NS rollout status "deployment/$name" --timeout=420s
done
