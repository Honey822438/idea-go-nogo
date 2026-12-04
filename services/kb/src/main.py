"""M6 knowledge base: hybrid search with filters and rerank; freshness/coverage."""
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import date
from typing import Any

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from common.schemas import EvidenceItem

from . import embed
from .db import connect, migrate
from .search import coverage, search

@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    embed.warm_up()
    yield


app = FastAPI(title="kb (M6)", lifespan=lifespan)
_conn = None


def conn():
    global _conn
    if _conn is None or _conn.closed:
        _conn = connect()
        migrate(_conn)
    return _conn


class SearchRequest(BaseModel):
    query: str = Field(min_length=2, max_length=500)
    k: int = Field(default=8, ge=1, le=30)
    source: list[str] | None = None
    niche: list[str] | None = None
    date_from: date | None = None
    date_to: date | None = None
    rerank: bool = True


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/ready")
def ready() -> dict[str, str]:
    try:
        conn().execute("SELECT 1")
    except Exception as e:
        raise HTTPException(503, "database not reachable") from e
    return {"status": "ready"}


@app.post("/search")
def do_search(req: SearchRequest) -> dict[str, Any]:
    items = search(conn(), req.query, req.k, req.model_dump(include={"source", "niche", "date_from", "date_to"}),
                   embed.embed_query, embed.rerank if req.rerank else None)
    for it in items:
        EvidenceItem.model_validate(it)  # contract check
    return {"items": items}


@app.get("/cards/{card_id}")
def card(card_id: str) -> dict[str, Any]:
    row = conn().execute("SELECT id, name, summary, source, url, published_at, niche_tags FROM cards "
                         "WHERE id = %s", [card_id]).fetchone()
    if not row:
        raise HTTPException(404, "no such card")
    return dict(zip(["id", "name", "summary", "source", "url", "published_at", "niche_tags"], row))


@app.get("/evidence/{evidence_id}")
def evidence(evidence_id: str) -> dict[str, Any]:
    """Used by scorers/critic to check that a cited id exists."""
    row = conn().execute("SELECT c.chunk_id, c.card_id, c.text, k.source, k.url FROM chunks c JOIN cards k "
                         "ON k.id = c.card_id WHERE c.chunk_id = %s", [evidence_id]).fetchone()
    if not row:
        raise HTTPException(404, "no such evidence id")
    return {"evidence_id": row[0], "card_id": row[1], "quote": row[2], "source": row[3], "url": row[4]}


@app.get("/coverage")
def get_coverage() -> dict[str, Any]:
    return coverage(conn())
