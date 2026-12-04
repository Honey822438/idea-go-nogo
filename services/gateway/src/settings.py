import os
from dataclasses import dataclass, field


def _env(name: str, default: str) -> str:
    return os.environ.get(name) or default


@dataclass(frozen=True)
class Settings:
    database_url: str = field(default_factory=lambda: _env("DATABASE_URL", "sqlite:///./dev.db"))
    redis_url: str = field(default_factory=lambda: _env("REDIS_URL", ""))
    jwt_secret: str = field(default_factory=lambda: _env("JWT_SECRET", ""))
    orchestrator_url: str = field(
        default_factory=lambda: _env("ORCHESTRATOR_URL", "http://orchestrator:8000")
    )
    verdict_url: str = field(default_factory=lambda: _env("VERDICT_URL", "http://verdict:8000"))
    critic_url: str = field(default_factory=lambda: _env("CRITIC_URL", "http://critic:8000"))
    rubrics_version: str = field(default_factory=lambda: _env("RUBRICS_VERSION", "r1"))
    cache_ttl_seconds: int = field(default_factory=lambda: int(_env("CACHE_TTL_SECONDS", "3600")))
    rate_limit_per_minute: int = field(
        default_factory=lambda: int(_env("RATE_LIMIT_PER_MINUTE", "120"))
    )
    token_hours: int = 12
