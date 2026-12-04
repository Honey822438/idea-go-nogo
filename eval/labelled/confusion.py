"""Confusion matrix of system verdicts vs human labels; false GOs reported separately.

Usage: python eval/labelled/confusion.py eval/results/eval_<ts>.json [--before other.json]
"""
import argparse
import json
from collections import Counter
from pathlib import Path

LABELS = ["GO", "PIVOT", "NO-GO", "INSUFFICIENT_EVIDENCE"]


def matrix(pairs: list[tuple[str, str]]) -> dict:
    """pairs = [(human, system)]. Returns counts, agreement and the false-GO list (system GO, human not GO)."""
    m = Counter(pairs)
    n = len(pairs)
    agree = sum(v for (h, s), v in m.items() if h == s)
    return {"n": n, "agreement": round(agree / n, 3) if n else None,
            "matrix": {h: {s: m.get((h, s), 0) for s in LABELS} for h in LABELS},
            "false_go": sum(v for (h, s), v in m.items() if s == "GO" and h != "GO"),
            "false_no_go": sum(v for (h, s), v in m.items() if s == "NO-GO" and h == "GO")}


def render(res: dict, title: str) -> str:
    w = max(len(x) for x in LABELS)
    lines = [f"### {title}", f"n={res['n']}  agreement={res['agreement']}  **false GO={res['false_go']}**"
             f"  false NO-GO={res['false_no_go']}", "", "| human \\ system | " + " | ".join(LABELS) + " |",
             "|" + "---|" * (len(LABELS) + 1)]
    for h in LABELS:
        lines.append(f"| {h:<{w}} | " + " | ".join(str(res["matrix"][h][s]) for s in LABELS) + " |")
    return "\n".join(lines)


def from_results(path: str) -> tuple[dict, list[dict]]:
    rows = json.loads(Path(path).read_text())["ideas"]
    done = [r for r in rows if r.get("human_verdict") and r.get("system_verdict")]
    res = matrix([(r["human_verdict"], r["system_verdict"]) for r in done])
    false_gos = [{"id": r["id"], "title": r["title"], "human": r["human_verdict"], "score": r.get("score")}
                 for r in done if r["system_verdict"] == "GO" and r["human_verdict"] != "GO"]
    return res, false_gos


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("after")
    ap.add_argument("--before")
    a = ap.parse_args()
    out = []
    for name, path in (("before", a.before), ("after", a.after)):
        if not path:
            continue
        res, fg = from_results(path)
        out.append(render(res, f"{name}: {path}"))
        out.append("False GOs (system said GO, humans did not):\n" +
                   ("\n".join(f"- {f['id']} {f['title']} (human {f['human']}, score {f['score']})" for f in fg)
                    or "- none"))
    print("\n\n".join(out))


if __name__ == "__main__":
    main()
