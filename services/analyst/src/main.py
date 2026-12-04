"""M7 Niche and Trend Analyst API. Recomputes from the KB on start and on POST /recompute (after ingestion)."""
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

import numpy as np
import psycopg
from fastapi import FastAPI, HTTPException
from pgvector.psycopg import register_vector

from .analysis import analyse, matches

STATE: dict[str, Any] = {}
TABLES = """
CREATE TABLE IF NOT EXISTS niches (id text PRIMARY KEY, name text, size int, trend_slope double precision,
  status text, keywords text[]);
CREATE TABLE IF NOT EXISTS niche_stats (niche_id text, month text, launches int, mentions int,
  PRIMARY KEY (niche_id, month));
"""


def load() -> tuple[list[dict[str, Any]], np.ndarray]:
    with psycopg.connect(os.environ["DATABASE_URL"]) as conn:
        register_vector(conn)
        rows = conn.execute(
            "SELECT k.id, k.name, k.summary, k.source, k.url, k.stage, k.niche_tags, k.published_at::text, "
            "c.embedding FROM cards k JOIN chunks c ON c.chunk_id = k.id || '#c0'").fetchall()
    cols = ["id", "name", "summary", "source", "url", "stage", "niche_tags", "published_at"]
    return [dict(zip(cols, r[:8])) for r in rows], np.array([np.asarray(r[8]) for r in rows])


def recompute() -> dict[str, Any]:
    cards, emb = load()
    if len(cards) < 30:
        raise HTTPException(503, "not enough cards to analyse")
    res = analyse(cards, emb, k=int(os.getenv("N_NICHES", "24")))
    with psycopg.connect(os.environ["DATABASE_URL"], autocommit=True) as conn:
        conn.execute(TABLES)
        with conn.transaction():
            conn.execute("DELETE FROM niche_stats")
            conn.execute("DELETE FROM niches")
            for n in res["niches"]:
                conn.execute("INSERT INTO niches VALUES (%s,%s,%s,%s,%s,%s)",
                             (n["id"], n["name"], n["size"], n["trend_slope"], n["status"], n["keywords"]))
                for s in n["series"]:
                    conn.execute("INSERT INTO niche_stats VALUES (%s,%s,%s,%s)",
                                 (n["id"], s["month"], s["launches"], s["mentions"]))
    STATE.update(res)
    return {"niches": len(res["niches"]), "gaps": len(res["gaps"])}


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    try:
        recompute()
    except Exception:  # noqa: BLE001 - start anyway; /ready reports not ready
        pass
    yield


app = FastAPI(title="analyst (M7)", lifespan=lifespan)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/ready")
def ready() -> dict[str, Any]:
    if not STATE:
        raise HTTPException(503, "analysis not computed yet")
    return {"status": "ready", "niches": len(STATE["niches"])}


@app.post("/recompute")
def do_recompute() -> dict[str, Any]:
    return recompute()


@app.get("/niches")
def niches(q: str = "", status: str = "") -> dict[str, Any]:
    out = [n for n in STATE.get("niches", []) if matches(n["name"], n["keywords"], q)
           and (not status or n["status"] == status)]
    return {"niches": out, "computed_at": STATE.get("computed_at")}


@app.get("/gaps")
def gaps(niche: str = "", limit: int = 10) -> dict[str, Any]:
    out = [g for g in STATE.get("gaps", []) if matches(g["niche"], g["niche"].split(" / "), niche)]
    return {"gaps": out[:max(1, min(limit, 50))]}
