from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request

from common.schemas import Verdict, VerdictRequest, WhatIfRequest
from src.config import EngineConfig, load_config
from src.engine import decide, what_if


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    app.state.config = load_config()  # invalid rules stop the service at startup
    yield


app = FastAPI(title="M11 Verdict Engine", lifespan=lifespan)


def _config(request: Request) -> EngineConfig:
    config: EngineConfig | None = getattr(request.app.state, "config", None)
    if config is None:
        raise HTTPException(status_code=503, detail="rules not loaded")
    return config


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/ready")
def ready(request: Request) -> dict[str, str]:
    config = _config(request)
    return {
        "status": "ready",
        "engine": config.engine_version,
        "weights": config.weights_version,
    }


@app.post("/verdict", response_model=Verdict)
def verdict(body: VerdictRequest, request: Request) -> Verdict:
    return decide(body, _config(request))


@app.post("/whatif", response_model=Verdict)
def whatif(body: WhatIfRequest, request: Request) -> Verdict:
    return what_if(body, _config(request))
