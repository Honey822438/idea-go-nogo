from typing import Literal

from pydantic import Field

from ._base import Schema


class TraceRecord(Schema):
    """Trace record (M13), one per agent step / tool call / LLM call / decision."""

    run_id: str
    step_id: int = Field(ge=0)
    parent_step: int | None = None
    agent: str
    kind: Literal["tool_call", "llm_call", "decision"]
    tool: str | None = None
    input: str = ""
    output: str = ""
    tokens_in: int = Field(default=0, ge=0)
    tokens_out: int = Field(default=0, ge=0)
    cost_usd: float = Field(default=0.0, ge=0)
    latency_ms: float = Field(default=0.0, ge=0)
    retries: int = Field(default=0, ge=0)
    model: str | None = None
    cache_hit: bool = False
    error: str | None = None
    ts: str
