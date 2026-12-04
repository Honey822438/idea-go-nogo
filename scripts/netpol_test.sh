#!/usr/bin/env bash
# A pod that is not M5 must fail to reach the internet; a pod labelled as M5 must succeed.
set -euo pipefail
NS=idea-validator
PROBE="import urllib.request as u; u.urlopen('https://example.com', timeout=8); print('reached example.com')"

echo "1. from the verdict pod (expected: blocked)"
if kubectl -n $NS exec deploy/verdict -- python -c "$PROBE" 2>/dev/null; then
  echo "FAIL: a non-M5 pod reached the internet"; exit 1
fi
echo "blocked"

echo "2. from a pod labelled app=tools (expected: allowed)"
image=$(kubectl -n $NS get deploy verdict -o jsonpath='{.spec.template.spec.containers[0].image}')
if kubectl -n $NS get deploy tools >/dev/null 2>&1; then
  kubectl -n $NS exec deploy/tools -- python -c "$PROBE"
else
  echo "(M5 is not deployed yet, using a temporary pod with its label)"
  kubectl -n $NS run netpol-m5 --rm -i --restart=Never --labels=app=tools --image="$image" \
    --command -- python -c "import time; time.sleep(5); $PROBE"
fi
echo "NetworkPolicy test passed"
