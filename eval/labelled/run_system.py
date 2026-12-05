"""Run the full system (orchestrator -> scorers -> critic -> M11) on every labelled idea and cache the result.

Resumable and rate-limit friendly: one idea at a time, a pause between ideas, and an idea is kept only if no
scorer failed for infrastructure reasons (those are retried on the next run). The cache stores each verdict
request (scores + gate inputs + challenges), so thresholds can be re-tuned offline with the deterministic M11
engine and no model calls (eval/labelled/tune.py).

Usage: ORCHESTRATOR_URL=http://localhost:8110 AGENTOPS_URL=http://localhost:8113 python eval/labelled/run_system.py
"""
import argparse
import json
import sys
import time
from pathlib import Path

import httpx
import yaml

sys.path[:0] = ["."]
from jobs.evaluation.run_eval import run_one  # noqa: E402

CACHE = Path("eval/labelled/system_runs.jsonl")
INFRA = ("model unavailable", "invalid twice", "scorer failed", "scorer demand failed", "scorer risk failed")


def infra_failure(card: dict | None) -> str:
    if not card:
        return "no verdict card"
    for s in card["request"]["scores"]:
        if s["score"] is None and any(w in (s.get("reason") or "") for w in INFRA):
            return f"{s['dimension']}: {s['reason'][:80]}"
    return ""


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ideas", default="eval/labelled/ideas.yaml")
    ap.add_argument("--pause", type=float, default=20, help="seconds between ideas (per-minute token caps)")
    ap.add_argument("--max-attempts", type=int, default=3)
    a = ap.parse_args()
    items = yaml.safe_load(Path(a.ideas).read_text())["ideas"]
    done = {r["id"] for r in map(json.loads, CACHE.open())} if CACHE.exists() else set()
    todo = [i for i in items if i["id"] not in done]
    print(f"{len(done)} cached, {len(todo)} to run", flush=True)
    with httpx.Client(timeout=30) as c:
        for item in todo:
            for attempt in range(a.max_attempts):
                r = run_one(c, item)
                card = (r["state"].get("cards") or [None])[0]
                why = infra_failure(card) or (r["state"].get("error") or "")
                if not why:
                    break
                print(f"{item['id']} attempt {attempt + 1} not usable ({why}); retrying after a pause", flush=True)
                time.sleep(a.pause * 3)
            else:
                print(f"{item['id']} skipped for now; re-run to retry", flush=True)
                continue
            v = card["verdict"]
            with CACHE.open("a") as f:
                f.write(json.dumps({"id": item["id"], "run_id": r["run_id"], "verdict": v["verdict"],
                                    "score": v["score"], "confidence": v["confidence"],
                                    "spend_usd": r["state"].get("spend_usd"), "seconds": r["seconds"],
                                    "request": card["request"]}) + "\n")
            print(json.dumps({"id": item["id"], "verdict": v["verdict"], "score": v["score"]}), flush=True)
            time.sleep(a.pause)


if __name__ == "__main__":
    main()
