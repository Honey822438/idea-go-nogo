"""M3 orchestrator API (contract: docs/orchestrator-contract.md)."""
import asyncio
import json
from collections.abc import AsyncIterator
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from common.schemas.run import RunState, StartRun

from .workflow import Run

app = FastAPI(title="orchestrator (M3)")
RUNS: dict[str, Run] = {}
TASKS: set[asyncio.Task[None]] = set()
WAITING = ("waiting_answer", "waiting_approval", "completed", "failed")


class Answer(BaseModel):
    answer: str


class Approve(BaseModel):
    approved: bool


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/ready")
def ready() -> dict[str, Any]:
    return {"status": "ready", "active_runs": sum(r.state.status == "running" for r in RUNS.values())}


@app.post("/runs", status_code=202)
async def start(req: StartRun) -> dict[str, str]:
    if req.run_id in RUNS:
        raise HTTPException(409, "run exists")
    if req.type == "validate" and req.idea is None:
        raise HTTPException(422, "validate needs an idea")
    run = Run(req)
    RUNS[req.run_id] = run
    t = asyncio.create_task(run.run())
    TASKS.add(t)
    t.add_done_callback(TASKS.discard)
    return {"run_id": req.run_id, "status": "queued"}


def _run(run_id: str) -> Run:
    if run_id not in RUNS:
        raise HTTPException(404, "no such run")
    return RUNS[run_id]


@app.get("/runs/{run_id}")
def get_run(run_id: str) -> RunState:
    return _run(run_id).state


@app.get("/runs/{run_id}/events")
async def events(run_id: str) -> StreamingResponse:
    run = _run(run_id)

    async def stream() -> AsyncIterator[str]:
        i = 0
        while True:
            async with run.changed:
                if i >= len(run.events):
                    try:
                        await asyncio.wait_for(run.changed.wait(), 15)
                    except asyncio.TimeoutError:
                        yield ": keep-alive\n\n"
                        continue
                new, i = run.events[i:], len(run.events)
            for ev in new:
                yield f"data: {json.dumps(ev)}\n\n"
            if new and new[-1]["status"] in WAITING:
                return

    return StreamingResponse(stream(), media_type="text/event-stream")


@app.post("/runs/{run_id}/answer")
def answer(run_id: str, body: Answer) -> dict[str, str]:
    run = _run(run_id)
    if run.state.status != "waiting_answer" or run.answer is None or run.answer.done():
        raise HTTPException(409, "run is not waiting for an answer")
    run.answer.set_result(body.answer[:2000])
    return {"status": "running"}


@app.post("/runs/{run_id}/approve")
def approve(run_id: str, body: Approve) -> dict[str, str]:
    run = _run(run_id)
    if run.state.status != "waiting_approval" or run.approval is None or run.approval.done():
        raise HTTPException(409, "run is not waiting for approval")
    run.approval.set_result(body.approved)
    return {"status": "running" if body.approved else "failed"}
