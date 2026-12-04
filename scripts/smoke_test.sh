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
  -d '{"hours_per_week":10,"weeks_available":12,"team_size":2,"goal":"portfolio","skills":["python","react"]}' "$BASE/api/profile"; echo
call -H "Authorization: Bearer $token" "$BASE/api/ideas"; echo
kubectl -n idea-validator exec deploy/gateway -- python -c \
  "import urllib.request as u; [print(u.urlopen(f'http://{s}:8000/ready', timeout=5).read()) for s in ('verdict','critic','agentops','tools','kb','analyst','validators','ideation','orchestrator')]"
# a full Validate run through gateway, orchestrator, scorers, knowledge base and verdict engine
run=$(call -H "Authorization: Bearer $token" \
  -d '{"title":"Study planner","text":"A planner that helps university students schedule revision around deadlines and warns them early when they fall behind."}' \
  "$BASE/api/validate" | sed 's/.*"run_id":"\([^"]*\)".*/\1/')
for _ in $(seq 1 90); do
  state=$(call -H "Authorization: Bearer $token" "$BASE/api/runs/$run")
  case "$state" in
    *'"status":"completed"'*) echo "$state" | grep -o '"verdict":"[A-Z_-]*"' | head -1; echo "smoke test passed"; exit 0 ;;
    *'"status":"failed"'*) echo "$state"; exit 1 ;;
  esac
  sleep 5
done
echo "run did not finish: $state"; exit 1
