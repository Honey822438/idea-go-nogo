"""Write eval_*.json files from the cached labelled runs (eval/labelled/system_runs.jsonl), with no model calls.

Two files, so the drift report can show a verdict shift:
  1. as run: the verdicts the system returned when the ideas were run (thresholds at that time)
  2. current config: the same verdict requests recomputed by the deterministic M11 engine with config/verdict.yaml

Usage: PYTHONPATH=.:services python jobs/evaluation/from_cache.py
"""
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import yaml

sys.path[:0] = [".", "services", "services/verdict"]
from common.schemas.verdict import VerdictRequest  # noqa: E402
from eval.labelled.confusion import matrix  # noqa: E402
from src.config import load_config  # noqa: E402
from src.engine import decide  # noqa: E402

VERDICTS = ("GO", "PIVOT", "NO-GO", "INSUFFICIENT_EVIDENCE")


def write(rows: list[dict], at: datetime, source: str, config: dict | None) -> Path:
    out = {"at": at.isoformat(), "source": source, "config_thresholds": config, "n": len(rows),
           "verdicts": {v: sum(r["system_verdict"] == v for r in rows) for v in VERDICTS},
           "confusion": matrix([(r["human_verdict"], r["system_verdict"]) for r in rows if r["human_verdict"]]),
           "cost_usd": 0.0, "ideas": rows}
    path = Path(f"eval/results/eval_{at.strftime('%Y%m%d_%H%M%S')}.json")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(out, indent=2))
    print(f"wrote {path}: {out['verdicts']}")
    return path


def main() -> None:
    human = {i["id"]: i.get("human_verdict") or None
             for i in yaml.safe_load(Path("eval/labelled/ideas.yaml").read_text())["ideas"]}
    cache = [json.loads(line) for line in open("eval/labelled/system_runs.jsonl")]
    cfg = load_config("config/verdict.yaml")
    now = datetime.now(timezone.utc).replace(microsecond=0)
    as_run = [{"id": r["id"], "human_verdict": human.get(r["id"]), "system_verdict": r["verdict"],
               "score": r["score"], "run_id": r["run_id"]} for r in cache]
    write(as_run, now - timedelta(seconds=1), "eval/labelled/system_runs.jsonl (as run)", None)
    current = []
    for r in cache:
        v = decide(VerdictRequest.model_validate(r["request"]), cfg)
        current.append({"id": r["id"], "human_verdict": human.get(r["id"]), "system_verdict": v.verdict,
                        "score": v.score, "run_id": r["run_id"]})
    write(current, now, "system_runs.jsonl recomputed with config/verdict.yaml", cfg.thresholds.model_dump())


if __name__ == "__main__":
    main()
