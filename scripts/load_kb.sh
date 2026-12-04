#!/usr/bin/env bash
# Restore the knowledge base snapshot into Postgres, once.
set -euo pipefail
cd "$(dirname "$0")/.."
NS=idea-validator
SNAPSHOT=${SNAPSHOT:-kb-snapshot-2026-12-04}
sql() { kubectl -n $NS exec -i postgres-0 -- psql -U ideas -d ideas "$@"; }

count=$(sql -tAc "select count(*) from cards" 2>/dev/null || echo 0)
if [ "${count:-0}" -gt 0 ]; then echo "knowledge base already has $count cards"; exit 0; fi

mkdir -p data/snapshot
[ -f data/snapshot/kb.sql.gz ] || gh release download "$SNAPSHOT" -p kb.sql.gz -D data/snapshot
sql -qc "CREATE EXTENSION IF NOT EXISTS vector"
gunzip -c data/snapshot/kb.sql.gz | sql -q >/dev/null
echo "restored $(sql -tAc 'select count(*) from cards') cards"
