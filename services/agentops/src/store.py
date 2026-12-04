"""Trace storage (JSON lines on a volume) and budget accounting."""

import json
import re
import threading
from pathlib import Path

import yaml
from pydantic import BaseModel, Field

from common.schemas import TraceRecord

RUN_ID = re.compile(r"^[A-Za-z0-9_\-]{1,64}$")


class Limits(BaseModel):
    tokens: int = Field(gt=0)
    pages: int = Field(gt=0)
    steps: int = Field(gt=0)
    cost_usd: float = Field(gt=0)
    approval_increase: float = Field(gt=0)
    max_approvals: int = Field(ge=0)


class Usage(BaseModel):
    tokens: int = Field(default=0, ge=0)
    pages: int = Field(default=0, ge=0)
    steps: int = Field(default=0, ge=0)
    cost_usd: float = Field(default=0, ge=0)


class BudgetState(BaseModel):
    allowed: bool
    needs_approval: bool
    exceeded: list[str]
    usage: Usage
    limits: Usage
    approvals: int


def load_limits(path: Path) -> Limits:
    return Limits.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))


class TraceStore:
    def __init__(self, directory: Path) -> None:
        self.directory = directory
        self.directory.mkdir(parents=True, exist_ok=True)
        self.lock = threading.Lock()

    def _path(self, name: str) -> Path:
        if not RUN_ID.match(name):
            raise ValueError("invalid run id")
        return self.directory / f"{name}.jsonl"

    def add(self, record: TraceRecord) -> None:
        line = record.model_dump_json()
        with self.lock, self._path(record.run_id).open("a", encoding="utf-8") as handle:
            handle.write(line + "\n")
        print(line, flush=True)

    def read(self, run_id: str) -> list[TraceRecord]:
        path = self._path(run_id)
        if not path.exists():
            return []
        lines = path.read_text(encoding="utf-8").splitlines()
        return [TraceRecord.model_validate_json(line) for line in lines if line]

    def run_ids(self) -> list[str]:
        return sorted(p.stem for p in self.directory.glob("*.jsonl"))


class Budgets:
    def __init__(self, directory: Path, limits: Limits) -> None:
        self.path = directory / "budgets.json"
        self.limits = limits
        self.lock = threading.Lock()
        self.runs: dict[str, dict[str, object]] = (
            json.loads(self.path.read_text(encoding="utf-8")) if self.path.exists() else {}
        )

    def _entry(self, run_id: str) -> tuple[Usage, int]:
        entry = self.runs.get(run_id, {})
        return Usage.model_validate(entry.get("usage", {})), int(str(entry.get("approvals", 0)))

    def _state(self, usage: Usage, approvals: int) -> BudgetState:
        factor = 1 + approvals * self.limits.approval_increase
        limits = Usage(
            tokens=int(self.limits.tokens * factor),
            pages=int(self.limits.pages * factor),
            steps=int(self.limits.steps * factor),
            cost_usd=round(self.limits.cost_usd * factor, 6),
        )
        exceeded = [n for n in Usage.model_fields if getattr(usage, n) > getattr(limits, n)]
        return BudgetState(
            allowed=not exceeded,
            needs_approval=bool(exceeded) and approvals < self.limits.max_approvals,
            exceeded=exceeded,
            usage=usage,
            limits=limits,
            approvals=approvals,
        )

    def _save(self, run_id: str, usage: Usage, approvals: int) -> None:
        self.runs[run_id] = {"usage": usage.model_dump(), "approvals": approvals}
        self.path.write_text(json.dumps(self.runs), encoding="utf-8")

    def spend(self, run_id: str, extra: Usage) -> BudgetState:
        """Ask before spending: refused spend is not recorded."""
        with self.lock:
            usage, approvals = self._entry(run_id)
            total = Usage(
                **{n: getattr(usage, n) + getattr(extra, n) for n in Usage.model_fields}
            )
            state = self._state(total, approvals)
            if state.allowed:
                self._save(run_id, total, approvals)
            return state

    def approve(self, run_id: str) -> BudgetState:
        with self.lock:
            usage, approvals = self._entry(run_id)
            approvals = min(approvals + 1, self.limits.max_approvals)
            self._save(run_id, usage, approvals)
            return self._state(usage, approvals)

    def approval_count(self) -> int:
        return sum(int(str(e.get("approvals", 0))) for e in self.runs.values())
