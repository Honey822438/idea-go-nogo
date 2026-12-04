"""Drift report after each ingestion: data freshness, niche coverage, verdict distribution shift.

Usage: DATABASE_URL=... python jobs/evaluation/drift.py
Writes eval/results/drift_<date>.json and .md; compares with the previous drift report and the last two eval runs.
"""
import json
import os
from datetime import date, datetime
from pathlib import Path
from typing import Any

import psycopg

OUT = Path("eval/results")


def freshness(conn) -> dict[str, Any]:
    rows = conn.execute("""
        SELECT source, count(*),
          count(*) FILTER (WHERE published_at > now() - interval '30 days'),
          count(*) FILTER (WHERE published_at > now() - interval '180 days'),
          percentile_cont(0.5) WITHIN GROUP (ORDER BY (current_date - published_at)),
          max(fetched_at)
        FROM cards GROUP BY source ORDER BY source""").fetchall()
    last = conn.execute("SELECT run_id, source, added, dropped, at FROM ingestion_runs ORDER BY at DESC LIMIT 1"
                        ).fetchone()
    return {"by_source": {r[0]: {"cards": r[1], "last_30d": r[2], "last_180d": r[3],
                                 "median_age_days": None if r[4] is None else int(r[4]), "last_fetched": str(r[5])}
                          for r in rows},
            "total_cards": sum(r[1] for r in rows),
            "last_ingestion": None if not last else {"run_id": last[0], "sources": last[1], "added": last[2],
                                                     "dropped": last[3], "at": str(last[4])}}


def coverage(conn) -> dict[str, Any]:
    try:
        niches = conn.execute("SELECT name, size, status, trend_slope FROM niches ORDER BY size DESC").fetchall()
    except psycopg.errors.UndefinedTable:
        conn.rollback()
        niches = []
    status = {}
    for _, _, s, _ in niches:
        status[s] = status.get(s, 0) + 1
    thin = [n[0] for n in niches if n[1] < 20]
    return {"niches": len(niches), "by_status": status, "thin_niches_lt20_cards": thin,
            "top": [{"name": n[0], "cards": n[1], "status": n[2], "slope": n[3]} for n in niches[:10]]}


def verdict_shift() -> dict[str, Any]:
    runs = sorted(OUT.glob("eval_*.json"))
    if not runs:
        return {"note": "no eval runs yet"}
    cur = json.loads(runs[-1].read_text())["verdicts"]
    if len(runs) < 2:
        return {"current": cur, "previous": None, "file": runs[-1].name}
    prev = json.loads(runs[-2].read_text())["verdicts"]
    n_c, n_p = sum(cur.values()) or 1, sum(prev.values()) or 1
    shift = {k: round(cur.get(k, 0) / n_c - prev.get(k, 0) / n_p, 3) for k in set(cur) | set(prev)}
    return {"current": cur, "previous": prev, "share_change": shift,
            "max_abs_shift": max(abs(v) for v in shift.values()), "files": [runs[-2].name, runs[-1].name]}


def previous_cards() -> dict[str, int] | None:
    old = sorted(OUT.glob("drift_*.json"))
    if not old:
        return None
    return {s: v["cards"] for s, v in json.loads(old[-1].read_text())["freshness"]["by_source"].items()}


def to_md(r: dict[str, Any]) -> str:
    f, c, v = r["freshness"], r["coverage"], r["verdicts"]
    lines = [f"# Drift report {r['date']}", "", f"Total cards: **{f['total_cards']}**", "",
             "| source | cards | change | last 30d | last 180d | median age (days) | last fetched |",
             "|---|---|---|---|---|---|---|"]
    for s, x in f["by_source"].items():
        lines.append(f"| {s} | {x['cards']} | {r['card_change'].get(s, 'n/a')} | {x['last_30d']} | {x['last_180d']} "
                     f"| {x['median_age_days']} | {x['last_fetched']} |")
    lines += ["", f"Niches: {c['niches']} ({c['by_status']}); thin niches (<20 cards): {len(c['thin_niches_lt20_cards'])}",
              "", "## Verdict distribution", "```", json.dumps(v, indent=1), "```"]
    if v.get("max_abs_shift", 0) > 0.15:
        lines.append("**Warning: verdict share moved more than 15 points since the previous eval run.**")
    return "\n".join(lines)


def main() -> None:
    with psycopg.connect(os.environ["DATABASE_URL"]) as conn:
        r: dict[str, Any] = {"date": date.today().isoformat(), "generated_at": datetime.now().isoformat(),
                             "freshness": freshness(conn), "coverage": coverage(conn), "verdicts": verdict_shift()}
    prev = previous_cards()
    r["card_change"] = {s: (x["cards"] - prev.get(s, 0)) if prev else "n/a"
                        for s, x in r["freshness"]["by_source"].items()}
    OUT.mkdir(parents=True, exist_ok=True)
    stem = OUT / f"drift_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
    stem.with_suffix(".json").write_text(json.dumps(r, indent=2, default=str))
    stem.with_suffix(".md").write_text(to_md(r))
    print(to_md(r))


if __name__ == "__main__":
    main()
