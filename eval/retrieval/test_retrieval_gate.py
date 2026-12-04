"""CI gate: fails if retrieval quality drops below the stored baseline."""
import json
import os
from pathlib import Path

import pytest
import yaml

HERE = Path(__file__).parent

pytestmark = pytest.mark.skipif(not os.getenv("DATABASE_URL"), reason="needs an ingested KB")


def test_retrieval_not_below_baseline():
    from eval.retrieval.run_eval import evaluate
    from src import embed
    from src.db import connect
    from src.search import search

    conn = connect()
    queries = yaml.safe_load((HERE / "queries.yaml").read_text())["queries"]
    assert len(queries) >= 20
    res = evaluate(lambda q, k: search(conn, q, k, {}, embed.embed_query, embed.rerank), queries)
    base = json.loads((HERE / "baseline.json").read_text())
    print(res["recall@5"], res["mrr"])
    assert res["recall@5"] >= base["recall@5"], res
    assert res["mrr"] >= base["mrr"], res
