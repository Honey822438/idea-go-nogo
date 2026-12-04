import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, PlainTextResponse
from pydantic import BaseModel

from common.schemas import TraceRecord
from src.report import dashboard, prometheus, registry, summarise
from src.store import Budgets, BudgetState, TraceStore, Usage, load_limits


def _path(name: str, default: str) -> Path:
    return Path(os.environ.get(name) or default)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    directory = _path("TRACE_DIR", "traces")
    app.state.traces = TraceStore(directory)
    app.state.budgets = Budgets(directory, load_limits(_path("BUDGETS_PATH", "config/budgets.yaml")))
    app.state.registry_dirs = [_path("RUBRICS_DIR", "rubrics"), _path("PROMPTS_DIR", "prompts")]
    yield


app = FastAPI(title="M13 AgenticOps", lifespan=lifespan)


class SpendIn(BaseModel):
    run_id: str
    usage: Usage


class ApproveIn(BaseModel):
    run_id: str


def _summary(request: Request) -> dict[str, object]:
    return summarise(request.app.state.traces, request.app.state.budgets.approval_count())


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/ready")
def ready(request: Request) -> dict[str, str]:
    if not os.access(request.app.state.traces.directory, os.W_OK):
        raise HTTPException(503, "trace volume is not writable")
    return {"status": "ready"}


@app.post("/trace", status_code=201)
def add_trace(record: TraceRecord, request: Request) -> dict[str, str]:
    try:
        request.app.state.traces.add(record)
    except ValueError as error:
        raise HTTPException(422, str(error)) from error
    return {"status": "stored"}


@app.get("/runs/{run_id}/trace")
def read_trace(run_id: str, request: Request) -> list[TraceRecord]:
    try:
        records: list[TraceRecord] = request.app.state.traces.read(run_id)
    except ValueError as error:
        raise HTTPException(422, str(error)) from error
    return records


@app.post("/budget/check")
def budget_check(body: SpendIn, request: Request) -> BudgetState:
    state: BudgetState = request.app.state.budgets.spend(body.run_id, body.usage)
    return state


@app.post("/budget/approve")
def budget_approve(body: ApproveIn, request: Request) -> BudgetState:
    state: BudgetState = request.app.state.budgets.approve(body.run_id)
    return state


@app.get("/registry")
def get_registry(request: Request) -> list[dict[str, object]]:
    return registry(request.app.state.registry_dirs)


@app.get("/metrics", response_class=PlainTextResponse)
def metrics(request: Request) -> str:
    return prometheus(_summary(request))


@app.get("/dashboard", response_class=HTMLResponse)
def page(request: Request) -> str:
    return dashboard(_summary(request))
