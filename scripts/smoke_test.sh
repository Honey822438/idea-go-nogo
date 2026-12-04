#!/usr/bin/env bash
# Exercise the system through its single entrance.
set -euo pipefail
BASE=${BASE:-http://localhost:8088}
call() { curl -fsS --max-time 20 -H 'Content-Type: application/json' "$@"; }
call "$BASE/health" >/dev/null
call "$BASE/api/ready"; echo
email="smoke-$(date +%s)@example.com"
token=$(call -d "{\"email\":\"$email\",\"password\":\"smoke-password\"}" "$BASE/api/auth/register" \
  | sed 's/.*"token":"\([^"]*\)".*/\1/')
call -X PUT -H "Authorization: Bearer $token" \
  -d '{"hours_per_week":10,"weeks_available":12,"team_size":2,"goal":"portfolio"}' "$BASE/api/profile"; echo
call -H "Authorization: Bearer $token" "$BASE/api/ideas"; echo
kubectl -n idea-validator exec deploy/gateway -- python -c \
  "import urllib.request as u; [print(u.urlopen(f'http://{s}:8000/ready', timeout=5).read()) for s in ('verdict','critic','agentops')]"
echo "smoke test passed"
