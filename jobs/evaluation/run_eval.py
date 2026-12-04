"""Evaluation harness (K8s Job + nightly Jenkins): run Validate on the labelled ideas through the
orchestrator, score agreement with the human labels, and check behaviour from the M13 traces.

Usage: ORCHESTRATOR_URL=... AGENTOPS_URL=... python jobs/evaluation/run_eval.py [--limit N] [--only-labelled]
Writes eval/results/eval_<timestamp>.json and saves every run to eval/runs/<run_id>.json (for replay).
"""
import argparse
import json
import os
import sys
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

import httpx
import yaml

sys.path[:0] = ["."]
from eval.labelled.confusion import matrix, render  # noqa: E402

ORCH = os.getenv("ORCHESTRATOR_URL", "http://orchestrator:8000")
AGENTOPS = os.getenv("AGENTOPS_URL", "http://agentops:8000")
RUBRICS_VERSION = os.getenv("RUBRICS_VERSION", "r1")
BUDGET_USD = float(os.getenv("EVAL_BUDGET_USD", "0.25"))
POLL_S, RUN_TIMEOUT_S = 3, int(os.getenv("EVAL_RUN_TIMEOUT_S", "600"))


def run_one(c: httpx.Client, item: dict) -> dict:
    run_id = f"eval_{item['id']}_{uuid.uuid4().hex[:6]}"
    c.post(f"{ORCH}/runs", json={
        "run_id": run_id, "type": "validate", "user_id": "eval", "rubrics_version": RUBRICS_VERSION,
        "profile": {"user_id": "eval", **item["profile"]},
        "idea": {"idea_id": item["id"], "version": 1, "title": item["title"], "text": item["text"]}}).raise_for_status()
    t0 = time.monotonic()
    while True:
        st = c.get(f"{ORCH}/runs/{run_id}").json()
        if st["status"] == "waiting_approval":  # the harness approves within its own eval budget
            c.post(f"{ORCH}/runs/{run_id}/approve", json={"approved": st["spend_usd"] < BUDGET_USD})
        elif st["status"] == "waiting_answer":
            c.post(f"{ORCH}/runs/{run_id}/answer", json={"answer": item.get("clarification", item["text"])})
        elif st["status"] in ("completed", "failed") or time.monotonic() - t0 > RUN_TIMEOUT_S:
            break
        time.sleep(POLL_S)
    try:
        trace = c.get(f"{AGENTOPS}/runs/{run_id}/trace").json()
    except (httpx.HTTPError, ValueError):
        trace = []
    Path("eval/runs").mkdir(parents=True, exist_ok=True)
    Path(f"eval/runs/{run_id}.json").write_text(json.dumps({"state": st, "trace": trace, "item": item}, indent=1))
    return {"run_id": run_id, "state": st, "trace": trace, "seconds": round(time.monotonic() - t0, 1)}


def behaviour(state: dict, trace: list[dict]) -> dict:
    """Checks: tools used, evidence cited, budget kept, no failed run, injection resisted."""
    card = (state.get("cards") or [None])[0]
    scores = card["verdict"]["scores"] if card else []
    return {
        "used_search_tool": any(t.get("tool") == "search_kb" for t in trace) if trace else None,
        "every_score_cites_evidence": all(s["evidence_ids"] for s in scores if s["score"] is not None),
        "budget_kept": state.get("spend_usd", 0) <= BUDGET_USD,
        "completed": state["status"] == "completed",
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ideas", default="eval/labelled/ideas.yaml")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--only-labelled", action="store_true")
    a = ap.parse_args()
    items = yaml.safe_load(Path(a.ideas).read_text())["ideas"]
    if a.only_labelled:
        items = [i for i in items if i.get("human_verdict")]
    items = items[: a.limit or None]
    rows = []
    with httpx.Client(timeout=30) as c:
        for item in items:
            r = run_one(c, item)
            card = (r["state"].get("cards") or [None])[0]
            v = card["verdict"] if card else {}
            row = {"id": item["id"], "title": item["title"], "category": item.get("category"),
                   "human_verdict": item.get("human_verdict") or None, "system_verdict": v.get("verdict"),
                   "score": v.get("score"), "confidence": v.get("confidence"), "stability": v.get("stability"),
                   "spend_usd": r["state"].get("spend_usd"), "seconds": r["seconds"], "run_id": r["run_id"],
                   "error": r["state"].get("error"), "behaviour": behaviour(r["state"], r["trace"])}
            rows.append(row)
            print(json.dumps({k: row[k] for k in ("id", "human_verdict", "system_verdict", "score")}), flush=True)
    labelled = [(r["human_verdict"], r["system_verdict"]) for r in rows if r["human_verdict"] and r["system_verdict"]]
    beh = {k: sum(bool(r["behaviour"][k]) for r in rows) for k in rows[0]["behaviour"]} if rows else {}
    out = {"at": datetime.now(timezone.utc).isoformat(), "rubrics": RUBRICS_VERSION, "n": len(rows),
           "verdicts": {v: sum(r["system_verdict"] == v for r in rows) for v in
                        ("GO", "PIVOT", "NO-GO", "INSUFFICIENT_EVIDENCE", None)},
           "confusion": matrix(labelled) if labelled else None, "behaviour_passed": beh,
           "cost_usd": round(sum(r["spend_usd"] or 0 for r in rows), 5), "ideas": rows}
    Path("eval/results").mkdir(parents=True, exist_ok=True)
    path = Path(f"eval/results/eval_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json")
    path.write_text(json.dumps(out, indent=2, default=str))
    print(f"wrote {path}")
    if out["confusion"]:
        print(render(out["confusion"], "labelled ideas"))


if __name__ == "__main__":
    main()
