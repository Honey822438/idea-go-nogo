"""Base vs fine-tuned vs hosted on the hand-checked test set -> one table (spec 04).

Inputs: jobs/finetune/data/test.jsonl (labels; only rows with checked=true count as human labels)
        eval/finetune/preds_<model>.jsonl  ({idea_id, dimension, output, latency_ms, cost_usd?})
Usage: python eval/finetune/compare.py [base finetuned hosted] [--provisional]
Models whose preds file does not exist yet are skipped. --provisional scores against the unchecked drafts
(only for a dry run before the hand-check; the report must use checked labels).
"""
import json
import re
import sys
from pathlib import Path

TEST = Path("jobs/finetune/data/test.jsonl")


def load_labels(provisional: bool = False) -> dict:
    out = {}
    for line in TEST.open():
        r = json.loads(line)
        if not (r.get("checked") or provisional):
            continue
        ans = json.loads(r["messages"][2]["content"])
        allowed = set(re.findall(r"\[(card_[^\]]+)\]", r["messages"][1]["content"]))
        out[(r["idea_id"], r["dimension"])] = (ans, allowed)
    return out


def metrics(name: str, labels: dict) -> dict:
    p = Path(f"eval/finetune/preds_{name}.jsonl")
    errs, within, valid, real_ids, total_ids, lat, cost, n = [], 0, 0, 0, 0, [], 0.0, 0
    abstain_agree = 0
    for line in p.open():
        r = json.loads(line)
        key = (r["idea_id"], r["dimension"])
        if key not in labels:
            continue
        n += 1
        lat.append(r.get("latency_ms", 0))
        cost += r.get("cost_usd", 0.0)
        gold, allowed = labels[key]
        try:
            m = re.search(r"\{.*\}", r["output"], re.S)
            pred = json.loads(m.group(0)) if m else None
            assert isinstance(pred, dict) and "score" in pred
        except (ValueError, AssertionError):
            continue
        valid += 1
        ids = pred.get("evidence_ids") or []
        total_ids += len(ids)
        real_ids += sum(i in allowed for i in ids)
        abstain_agree += (gold["score"] is None) == (pred["score"] is None)
        if gold["score"] is not None and pred["score"] is not None:
            e = abs(float(pred["score"]) - float(gold["score"]))
            errs.append(e)
            within += e <= 1
    return {"model": name, "n": n, "MAE": round(sum(errs) / len(errs), 2) if errs else None,
            "within_1": round(within / len(errs), 2) if errs else None, "valid_json": round(valid / n, 2) if n else None,
            "abstain_agreement": round(abstain_agree / valid, 2) if valid else None,
            "real_evidence_ids": round(real_ids / total_ids, 2) if total_ids else None,
            "latency_ms_p50": round(sorted(lat)[len(lat) // 2]) if lat else None,
            "cost_per_score_usd": round(cost / n, 6) if n else None}


def main() -> None:
    provisional = "--provisional" in sys.argv
    labels = load_labels(provisional)
    if not labels:
        sys.exit("No hand-checked rows (checked=true) in test.jsonl yet - run jobs/finetune/handcheck.py apply first.")
    names = [a for a in sys.argv[1:] if not a.startswith("--")] or ["base", "finetuned", "hosted"]
    names = [m for m in names if Path(f"eval/finetune/preds_{m}.jsonl").exists() or print(f"skip {m}: no preds yet")]
    rows = [metrics(m, labels) for m in names]
    print(f"labels: {len(labels)} rows ({'PROVISIONAL drafts' if provisional else 'hand-checked'})")
    cols = list(rows[0])
    print("| " + " | ".join(cols) + " |\n|" + "---|" * len(cols))
    for r in rows:
        print("| " + " | ".join(str(r[c]) for c in cols) + " |")
    Path("eval/results").mkdir(parents=True, exist_ok=True)
    Path("eval/results/finetune_comparison.json").write_text(json.dumps({"provisional": provisional, "rows": rows}, indent=2))


if __name__ == "__main__":
    main()
