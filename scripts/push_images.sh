#!/usr/bin/env bash
# Push to REGISTRY when it is set, otherwise load the images into the kind cluster.
set -euo pipefail
cd "$(dirname "$0")/.."
TAG=${1:?usage: push_images.sh TAG}
for dockerfile in services/*/Dockerfile jobs/evaluation/Dockerfile; do
  name=$(basename "$(dirname "$dockerfile")")
  if [ -n "${REGISTRY:-}" ]; then
    docker tag "idea/$name:$TAG" "$REGISTRY/idea/$name:$TAG"
    docker push "$REGISTRY/idea/$name:$TAG"
  else
    kind load docker-image "idea/$name:$TAG" --name "${CLUSTER:-ideas}"
  fi
done
