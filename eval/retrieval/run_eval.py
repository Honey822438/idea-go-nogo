"""Retrieval quality: recall@5 and MRR over eval/retrieval/queries.yaml.

Usage (DATABASE_URL set, KB ingested): PYTHONPATH=services:services/kb python eval/retrieval/run_eval.py
"""
import json
import sys
from pathlib import Path

import yaml

HERE = Path(__file__).parent


def evaluate(search_fn, queries: list[dict], k: int = 5) -> dict:
    recalls, rrs, rows = [], [], []
    for q in queries:
        got = [it["card_id"] for it in search_fn(q["q"], 10)]
        exp = set(q["expected"])
        recall = len(exp & set(got[:k])) / len(exp)
        rr = next((1 / (i + 1) for i, c in enumerate(got) if c in exp), 0.0)
        recalls.append(recall)
        rrs.append(rr)
        rows.append({"q": q["q"], "recall@5": round(recall, 2), "rr": round(rr, 2)})
    return {"recall@5": round(sum(recalls) / len(recalls), 3), "mrr": round(sum(rrs) / len(rrs), 3),
            "n": len(queries), "per_query": rows}


def main() -> None:
    sys.path[:0] = ["services", "services/kb"]
    from src import embed
    from src.db import connect
    from src.search import search

    conn = connect()
    queries = yaml.safe_load((HERE / "queries.yaml").read_text())["queries"]
    res = {}
    for name, rr in (("hybrid+rerank", embed.rerank), ("hybrid", None)):
        res[name] = evaluate(lambda q, k: search(conn, q, k, {}, embed.embed_query, rr), queries)
    out = Path("eval/results/retrieval.json")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(res, indent=2))
    print(json.dumps({k: {m: v[m] for m in ("recall@5", "mrr")} for k, v in res.items()}))


if __name__ == "__main__":
    main()
