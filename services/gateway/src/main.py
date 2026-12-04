from collections.abc import Awaitable, Callable
from typing import Any

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import JSONResponse, PlainTextResponse
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from src.db import make_sessions
from src.deps import StoreDep
from src.routes.api import router
from src.services.cache import Cache, MemoryCache, RedisCache
from src.services.upstream import Upstream
from src.settings import Settings

OPEN_PATHS = ("/health", "/ready", "/metrics")


def create_app(
    settings: Settings | None = None,
    cache: Cache | None = None,
    upstream: Upstream | None = None,
) -> FastAPI:
    settings = settings or Settings()
    app = FastAPI(title="M1 Gateway + M2 Profile, Session and Cache")
    app.state.settings = settings
    app.state.sessions = make_sessions(settings.database_url)
    app.state.cache = cache or (
        RedisCache(settings.redis_url) if settings.redis_url else MemoryCache()
    )
    app.state.upstream = upstream or Upstream(settings)

    @app.middleware("http")
    async def rate_limit(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        if request.url.path not in OPEN_PATHS:
            client = request.headers.get("x-real-ip") or (
                request.client.host if request.client else "unknown"
            )
            # login and registration get a tighter limit against password guessing
            auth = request.url.path.startswith("/auth/")
            limit = settings.rate_limit_per_minute // (6 if auth else 1)
            if app.state.cache.hit(f"rate:{'auth' if auth else 'api'}:{client}", 60) > limit:
                return JSONResponse({"detail": "too many requests"}, status_code=429)
        return await call_next(request)

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/ready")
    def ready() -> dict[str, str]:
        if not settings.jwt_secret:
            raise HTTPException(503, "JWT_SECRET is not set")
        try:
            with app.state.sessions() as session:
                session.execute(text("select 1 from users limit 1"))
        except SQLAlchemyError as error:
            raise HTTPException(503, "database is not ready") from error
        if not app.state.cache.ping():
            raise HTTPException(503, "cache is not reachable")
        return {"status": "ready"}

    @app.get("/metrics", response_class=PlainTextResponse)
    def metrics(store: StoreDep) -> str:
        values: dict[str, Any] = store.counts()
        values["cache_hits"] = int(app.state.cache.get("metrics:cache_hits") or 0)
        return "".join(f"gateway_{name} {value}\n" for name, value in values.items())

    app.include_router(router)
    if not settings.jwt_secret:
        raise RuntimeError("JWT_SECRET must be set")
    return app


def __getattr__(name: str) -> FastAPI:
    """Build the app only when uvicorn asks for it, so tests can import this module."""
    if name == "app":
        globals()["app"] = create_app()
        return globals()["app"]
    raise AttributeError(name)
