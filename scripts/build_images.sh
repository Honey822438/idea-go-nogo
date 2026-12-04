#!/usr/bin/env bash
# Build one image per module, tagged by commit SHA.
set -euo pipefail
cd "$(dirname "$0")/.."
TAG=${1:-$(git rev-parse --short=7 HEAD)}
for dockerfile in services/*/Dockerfile jobs/evaluation/Dockerfile; do
  name=$(basename "$(dirname "$dockerfile")")
  docker build -f "$dockerfile" -t "idea/$name:$TAG" .
done
