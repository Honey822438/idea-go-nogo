"""Metrics, prompt/rubric registry and the dashboard page."""

import hashlib
from collections import defaultdict
from html import escape
from pathlib import Path

import yaml

from src.store import TraceStore


def summarise(store: TraceStore, approvals: int) -> dict[str, object]:
    runs = store.run_ids()
    latency: dict[str, list[int]] = defaultdict(list)
    cost = 0.0
    steps = cache_hits = fallbacks = blocked = errors = 0
    for run_id in runs:
        for record in store.read(run_id):
            steps += 1
            cost += record.cost_usd
            latency[record.agent].append(record.latency_ms)
            cache_hits += record.cache_hit
            errors += record.error is not None
            fallbacks += record.tool == "scorer_fallback"
            blocked += record.tool == "injection_blocked"
    return {
        "runs": len(runs),
        "steps": steps,
        "cost_usd": round(cost, 6),
        "cost_per_run_usd": round(cost / len(runs), 6) if runs else 0,
        "cache_hit_rate": round(cache_hits / steps, 4) if steps else 0,
        "fallbacks": fallbacks,
        "approvals": approvals,
        "blocked_injections": blocked,
        "errors": errors,
        "latency_ms_by_agent": {a: round(sum(v) / len(v)) for a, v in sorted(latency.items())},
    }


def prometheus(summary: dict[str, object]) -> str:
    lines = []
    for name, value in summary.items():
        if isinstance(value, dict):
            lines += [f'agentops_latency_ms{{agent="{a}"}} {v}' for a, v in value.items()]
        else:
            lines.append(f"agentops_{name} {value}")
    return "\n".join(lines) + "\n"


def registry(directories: list[Path]) -> list[dict[str, object]]:
    """Versioned rubric and prompt files, each with a content hash."""
    entries = []
    for directory in directories:
        for path in sorted(directory.glob("*.yaml")) if directory.is_dir() else []:
            content = path.read_bytes()
            data = yaml.safe_load(content) or {}
            entries.append(
                {
                    "kind": directory.name,
                    "name": path.stem,
                    "version": data.get("version"),
                    "sha256": hashlib.sha256(content).hexdigest()[:12],
                }
            )
    return entries


def dashboard(summary: dict[str, object]) -> str:
    def table(title: str, rows: dict[str, object]) -> str:
        body = "".join(
            f"<tr><th>{escape(str(k))}</th><td>{escape(str(v))}</td></tr>" for k, v in rows.items()
        )
        return f"<h2>{title}</h2><table>{body or '<tr><td>no data yet</td></tr>'}</table>"

    totals = {k: v for k, v in summary.items() if not isinstance(v, dict)}
    latency = summary["latency_ms_by_agent"]
    assert isinstance(latency, dict)
    return (
        "<!doctype html><meta charset='utf-8'><meta http-equiv='refresh' content='10'>"
        "<title>AgenticOps dashboard</title><style>body{font-family:system-ui;margin:2rem}"
        "table{border-collapse:collapse}th,td{border:1px solid #ccc;padding:.4rem .8rem;"
        "text-align:left}</style><h1>AgenticOps dashboard</h1>"
        + table("Totals", totals)
        + table("Mean latency per agent (ms)", latency)
    )
