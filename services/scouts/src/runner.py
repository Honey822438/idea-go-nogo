"""Run scouts with per-source failure isolation. Used by the API and by the CronJob entry point."""
import argparse
import asyncio
import json
import os
from pathlib import Path
from typing import Any

import httpx

from common.schemas import IdeaCard

from .sources import SOURCES

TOOLS_URL = os.getenv("TOOLS_URL", "http://tools:8000")


def m5_fetch(client: httpx.AsyncClient, run_id: str):
    async def fetch(url: str, params: dict[str, Any]) -> Any:
        r = await client.post(f"{TOOLS_URL}/fetch", json={"url": url, "params": params, "run_id": run_id},
                              timeout=60)
        r.raise_for_status()
        return r.json()["body"]
    return fetch


async def run(sources: list[str], limit: int, run_id: str = "scout",
              client: httpx.AsyncClient | None = None) -> tuple[list[IdeaCard], dict[str, Any]]:
    client = client or httpx.AsyncClient()
    fetch = m5_fetch(client, run_id)

    async def one(name: str) -> tuple[str, list[IdeaCard] | Exception]:
        try:
            return name, await SOURCES[name](fetch, limit)
        except Exception as e:  # one source down must not fail the run
            return name, e

    results = await asyncio.gather(*(one(s) for s in sources if s in SOURCES))
    cards: list[IdeaCard] = []
    report: dict[str, Any] = {}
    for name, res in results:
        if isinstance(res, Exception):
            report[name] = {"status": "failed", "error": f"{type(res).__name__}: {res}"[:200], "cards": 0}
        else:
            cards += res
            report[name] = {"status": "ok", "cards": len(res)}
    return cards, report


def main() -> None:
    ap = argparse.ArgumentParser(description="Run scouts (CronJob entry point)")
    ap.add_argument("--sources", default=",".join(SOURCES))
    ap.add_argument("--limit", type=int, default=600)
    ap.add_argument("--out", default="data/raw/cards.jsonl")
    a = ap.parse_args()
    cards, report = asyncio.run(run(a.sources.split(","), a.limit))
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    with open(a.out, "a") as f:
        for c in cards:
            f.write(c.model_dump_json() + "\n")
    print(json.dumps(report))


if __name__ == "__main__":
    main()
