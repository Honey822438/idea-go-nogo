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
if [ -n "${GITHUB_TOKEN:-}" ]; then
  kubectl -n $NS create secret generic tools-secrets --from-literal=GITHUB_TOKEN="$GITHUB_TOKEN"     --dry-run=client -o yaml | kubectl apply -f -
fi

for file in config postgres redis networkpolicy ingress; do
  kubectl apply -f "k8s/$file.yaml"
done
kubectl -n $NS rollout status statefulset/postgres --timeout=240s
for name in verdict critic agentops tools scouts gateway ui; do
  sed "s/IMAGE_TAG/$TAG/g" "k8s/$name.yaml" | kubectl apply -f -
done
for name in verdict critic agentops tools scouts gateway ui; do
  kubectl -n $NS rollout status "deployment/$name" --timeout=240s
done
