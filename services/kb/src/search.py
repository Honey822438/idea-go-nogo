"""Hybrid search: pgvector cosine + Postgres full-text, merged by reciprocal rank fusion, then reranked."""
from collections.abc import Callable
from datetime import date, datetime, timezone
from typing import Any

RRF_K = 60
POOL = 40


def rrf(*rankings: list[str], k: int = RRF_K) -> list[str]:
    score: dict[str, float] = {}
    for ranking in rankings:
        for i, cid in enumerate(ranking):
            score[cid] = score.get(cid, 0.0) + 1.0 / (k + i + 1)
    return sorted(score, key=lambda c: -score[c])


def _filters(f: dict[str, Any]) -> tuple[str, list[Any]]:
    sql, args = [], []
    if f.get("source"):
        sql.append("k.source = ANY(%s)")
        args.append(f["source"] if isinstance(f["source"], list) else [f["source"]])
    if f.get("niche"):
        sql.append("k.niche_tags && %s")
        args.append(f["niche"] if isinstance(f["niche"], list) else [f["niche"]])
    if f.get("date_from"):
        sql.append("c.date >= %s")
        args.append(f["date_from"])
    if f.get("date_to"):
        sql.append("c.date <= %s")
        args.append(f["date_to"])
    return (" AND " + " AND ".join(sql)) if sql else "", args


def search(conn, query: str, k: int, filters: dict[str, Any], embed_query: Callable[[str], list[float]],
           rerank: Callable[[str, list[str]], list[float]] | None) -> list[dict[str, Any]]:
    where, args = _filters(filters)
    base = "FROM chunks c JOIN cards k ON k.id = c.card_id WHERE TRUE" + where
    vec = [r[0] for r in conn.execute(
        f"SELECT c.chunk_id {base} ORDER BY c.embedding <=> %s::vector LIMIT {POOL}",
        [*args, embed_query(query)])]
    fts = [r[0] for r in conn.execute(
        f"SELECT c.chunk_id {base} AND c.tsv @@ websearch_to_tsquery('english', %s) "
        f"ORDER BY ts_rank_cd(c.tsv, websearch_to_tsquery('english', %s)) DESC LIMIT {POOL}",
        [*args, query, query])]
    fused = rrf(vec, fts)[:POOL]
    if not fused:
        return []
    rows = {r[0]: r for r in conn.execute(
        "SELECT c.chunk_id, c.card_id, c.text, k.source, k.url, k.name, c.date FROM chunks c "
        "JOIN cards k ON k.id = c.card_id WHERE c.chunk_id = ANY(%s)", [fused])}
    order = [cid for cid in fused if cid in rows]
    if rerank:
        scores = rerank(query, [rows[c][2] for c in order])
        order = [c for _, c in sorted(zip(scores, order), key=lambda t: -t[0])]
    out, seen_cards = [], set()
    now = datetime.now(timezone.utc).isoformat()
    for cid in order:
        r = rows[cid]
        if r[1] in seen_cards:  # one evidence item per card keeps sources independent
            continue
        seen_cards.add(r[1])
        out.append({"evidence_id": r[0], "card_id": r[1], "quote": r[2][:400], "source": r[3],
                    "url": r[4], "retrieved_at": now, "name": r[5],
                    "date": r[6].isoformat() if isinstance(r[6], date) else None})
        if len(out) >= k:
            break
    return out


def coverage(conn) -> dict[str, Any]:
    by_source = dict(conn.execute("SELECT source, count(*) FROM cards GROUP BY source").fetchall())
    ages = conn.execute(
        "SELECT count(*) FILTER (WHERE published_at > now() - interval '90 days'),"
        " count(*) FILTER (WHERE published_at > now() - interval '365 days'), count(*),"
        " max(fetched_at) FROM cards").fetchone()
    niches = conn.execute("SELECT t, count(*) FROM cards, unnest(niche_tags) t GROUP BY t "
                          "ORDER BY 2 DESC LIMIT 25").fetchall()
    return {"cards": ages[2], "by_source": by_source, "published_last_90d": ages[0],
            "published_last_365d": ages[1], "last_fetched": str(ages[3]), "top_niches": dict(niches)}
