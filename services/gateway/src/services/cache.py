"""Redis cache and rate-limit counters, with an in-memory stand-in for tests."""

import hashlib
import time
from typing import Protocol

import redis


class Cache(Protocol):
    def get(self, key: str) -> str | None: ...
    def set(self, key: str, value: str, ttl: int) -> None: ...
    def hit(self, key: str, window: int) -> int: ...
    def ping(self) -> bool: ...


class MemoryCache:
    def __init__(self) -> None:
        self.values: dict[str, tuple[str, float]] = {}

    def get(self, key: str) -> str | None:
        value, expires = self.values.get(key, ("", 0.0))
        return value if expires > time.time() else None

    def set(self, key: str, value: str, ttl: int) -> None:
        self.values[key] = (value, time.time() + ttl)

    def hit(self, key: str, window: int) -> int:
        count = int(self.get(key) or 0) + 1
        expires = self.values[key][1] if count > 1 else time.time() + window
        self.values[key] = (str(count), expires)
        return count

    def ping(self) -> bool:
        return True


class RedisCache:
    def __init__(self, url: str) -> None:
        self.client = redis.Redis.from_url(url, decode_responses=True, socket_timeout=2)

    def get(self, key: str) -> str | None:
        value = self.client.get(key)
        return None if value is None else str(value)

    def set(self, key: str, value: str, ttl: int) -> None:
        self.client.set(key, value, ex=ttl)

    def hit(self, key: str, window: int) -> int:
        pipe = self.client.pipeline()
        pipe.set(key, 0, ex=window, nx=True)
        pipe.incr(key)
        return int(pipe.execute()[1])

    def ping(self) -> bool:
        try:
            return bool(self.client.ping())
        except redis.RedisError:
            return False


def verdict_key(
    idea_id: str,
    idea_version: int,
    profile_version: int,
    rubric_version: str,
    engine_version: str,
    weights_version: str,
) -> str:
    """Every input that can change a verdict is part of the key."""
    parts = (idea_id, idea_version, profile_version, rubric_version, engine_version, weights_version)
    return "verdict:" + hashlib.sha256("|".join(map(str, parts)).encode()).hexdigest()
