"""M6i ingestion: normalise -> dedupe (URL + name similarity) -> chunk -> embed -> index.

Idempotent: card id = hash(url), so re-running adds nothing new.
Usage: python -m src.ingest data/raw/cards.jsonl [--snapshot data/snapshot/cards.jsonl.gz]
"""
import argparse
import gzip
import json
import re
import uuid
from collections import Counter
from collections.abc import Callable, Iterable

from pydantic import ValidationError

from common.schemas import IdeaCard

CHUNK_CHARS = 600
MIN_TEXT = 40


def name_key(name: str) -> str:
    return re.sub(r"[^a-z0-9]", "", name.lower())[:60]


def words(s: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]{3,}", s.lower()))


def similar(a: str, b: str) -> bool:
    wa, wb = words(a), words(b)
    return bool(wa and wb) and len(wa & wb) / len(wa | wb) >= 0.8


def chunk(card: IdeaCard) -> list[tuple[str, str]]:
    """Chunk 0 = the card's headline facts; rest = body split on sentence boundaries."""
    head = f"{card.name}. {card.summary}. {card.problem}".strip(". ")
    parts, cur = [head], ""
    body = card.text if not card.text.startswith(card.summary[:40]) else card.text[len(card.summary):]
    for sent in re.split(r"(?<=[.!?])\s+", body):
        if len(cur) + len(sent) > CHUNK_CHARS and cur:
            parts.append(cur.strip())
            cur = ""
        cur += sent + " "
    if len(cur.strip()) >= MIN_TEXT:
        parts.append(cur.strip())
    return [(f"{card.id}#c{i}", t) for i, t in enumerate(parts[:6])]


def select(raw: Iterable[dict], existing: dict[str, list[tuple[str, str]]]) -> tuple[list[IdeaCard], Counter]:
    """Dedupe against existing cards ({name_key: [(id, summary)]}) and within the batch."""
    keep: list[IdeaCard] = []
    dropped: Counter = Counter()
    seen_ids: set[str] = {i for v in existing.values() for i, _ in v}
    for row in raw:
        try:
            c = IdeaCard.model_validate(row)
        except ValidationError:
            dropped["invalid"] += 1
            continue
        if len(c.text) < MIN_TEXT:
            dropped["too_short"] += 1
            continue
        if c.id in seen_ids:
            dropped["dup_url"] += 1
            continue
        k = name_key(c.name)
        if any(similar(c.summary, s) for _, s in existing.get(k, [])):
            dropped["dup_name"] += 1
            continue
        existing.setdefault(k, []).append((c.id, c.summary))
        seen_ids.add(c.id)
        keep.append(c)
    return keep, dropped


def ingest(conn, rows: list[dict], embed: Callable[[list[str]], list[list[float]]]) -> dict:
    existing: dict[str, list[tuple[str, str]]] = {}
    for cid, nk, summ in conn.execute("SELECT id, name_key, summary FROM cards"):
        existing.setdefault(nk, []).append((cid, summ))
    cards, dropped = select(rows, existing)
    for i in range(0, len(cards), 128):
        batch = cards[i:i + 128]
        chunks = [(c, cid, t) for c in batch for cid, t in chunk(c)]
        vecs = embed([t for _, _, t in chunks])
        with conn.transaction():
            for c in batch:
                conn.execute(
                    "INSERT INTO cards (id,name,summary,problem,customer,niche_tags,stage,funding_usd,source,url,"
                    "published_at,fetched_at,text,name_key) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) "
                    "ON CONFLICT DO NOTHING",
                    (c.id, c.name, c.summary, c.problem, c.customer, c.niche_tags, c.stage, c.funding_usd,
                     c.source, c.url, c.published_at, c.fetched_at, c.text, name_key(c.name)))
                conn.execute("INSERT INTO card_sources VALUES (%s,%s,%s,%s) ON CONFLICT DO NOTHING",
                             (c.id, c.source, c.url, c.fetched_at))
            for (c, cid, t), v in zip(chunks, vecs):
                conn.execute("INSERT INTO chunks (chunk_id,card_id,embedding,date,text) VALUES (%s,%s,%s,%s,%s) "
                             "ON CONFLICT DO NOTHING", (cid, c.id, v, c.published_at, t))
    run_id = f"ing_{uuid.uuid4().hex[:8]}"
    conn.execute("INSERT INTO ingestion_runs (run_id, source, added, dropped) VALUES (%s,%s,%s,%s)",
                 (run_id, ",".join(sorted({c.source for c in cards})) or "-", len(cards), sum(dropped.values())))
    return {"run_id": run_id, "added": len(cards), "dropped": dict(dropped),
            "by_source": dict(Counter(c.source for c in cards))}


def snapshot(conn, path: str) -> int:
    cols = list(IdeaCard.model_fields)
    n = 0
    with gzip.open(path, "wt") as f:
        for row in conn.execute(f"SELECT {','.join(cols)} FROM cards ORDER BY id"):
            f.write(json.dumps(dict(zip(cols, row)), default=str) + "\n")
            n += 1
    return n


def main() -> None:
    from .db import connect, migrate
    from .embed import embed

    ap = argparse.ArgumentParser()
    ap.add_argument("inputs", nargs="+", help="JSONL or JSONL.gz files of cards")
    ap.add_argument("--snapshot")
    a = ap.parse_args()
    rows = []
    for p in a.inputs:
        with (gzip.open(p, "rt") if p.endswith(".gz") else open(p)) as f:
            rows += [json.loads(line) for line in f if line.strip()]
    conn = connect()
    migrate(conn)
    print(json.dumps(ingest(conn, rows, embed)))
    if a.snapshot:
        print(json.dumps({"snapshot": a.snapshot, "cards": snapshot(conn, a.snapshot)}))


if __name__ == "__main__":
    main()
