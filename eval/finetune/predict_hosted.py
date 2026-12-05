"""Hosted-model predictions on the 60 test rows -> eval/finetune/preds_hosted.jsonl (resumable).

Same prompt as training/serving (messages[0:2] of each row), sent through M5 /llm (DDR-004).
Usage: TOOLS_URL=http://localhost:8105 python eval/finetune/predict_hosted.py
"""
import json
import os
import time
from pathlib import Path

import httpx

from services.scorer.src.model import SHAPE  # same zero-shot contract as the production fallback

TEST = Path("jobs/finetune/data/test.jsonl")
OUT = Path("eval/finetune/preds_hosted.jsonl")
TOOLS_URL = os.getenv("TOOLS_URL", "http://localhost:8105")


def main() -> None:
    done = {(r["idea_id"], r["dimension"]) for r in map(json.loads, OUT.open())} if OUT.exists() else set()
    rows = [json.loads(line) for line in TEST.open()]
    with httpx.Client(timeout=200) as c, OUT.open("a") as f:
        for r in rows:
            key = (r["idea_id"], r["dimension"])
            if key in done:
                continue
            t = time.monotonic()
            try:
                resp = c.post(f"{TOOLS_URL}/llm", json={"messages": [{"role": "system", "content": r["messages"][0]["content"] + SHAPE}, r["messages"][1]], "max_tokens": 1200,
                                                        "json": True, "agent": "eval_hosted"})
                resp.raise_for_status()
                d = resp.json()
            except httpx.HTTPError as e:  # stop; a re-run resumes from here
                print(f"stopped at {key}: {type(e).__name__} {getattr(e, 'response', None) and e.response.text[:200]}")
                return
            f.write(json.dumps({"idea_id": key[0], "dimension": key[1], "output": d["content"],
                                "model": d["model"], "latency_ms": round((time.monotonic() - t) * 1000),
                                "cost_usd": d.get("cost_usd", 0.0)}) + "\n")
            f.flush()
            print(*key, d["model"], flush=True)


if __name__ == "__main__":
    main()
