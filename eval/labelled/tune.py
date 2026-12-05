"""One command: before matrix -> tuned thresholds -> after matrix -> false-GO count -> updated config/verdict.yaml.

Needs only the human labels (human_verdict in eval/labelled/ideas.yaml) and the cached system runs
(eval/labelled/run_system.py). Verdicts are recomputed offline with the deterministic M11 engine, so tuning
makes no model calls and is reproducible.

Objective, in order: fewest false GOs (system GO, humans not GO) -> highest agreement -> smallest change from
the current thresholds. Only T_go, T_no and the dimension floor are tuned; weights and gates are not.

Usage: python eval/labelled/tune.py [--write]
Writes eval/results/tuning.json and eval/results/tuning.md; --write also updates config/verdict.yaml.
"""
import argparse
import itertools
import json
import re
import sys
from pathlib import Path

import yaml

sys.path[:0] = [".", "services", "services/verdict"]  # M11 is imported as its own app ("src.*")
from common.schemas.verdict import VerdictRequest  # noqa: E402
from eval.labelled.confusion import matrix, render  # noqa: E402
from src.config import EngineConfig, load_config  # noqa: E402
from common.schemas import DIMENSIONS  # noqa: E402
from src.engine import Case, apply_challenges, decide, evaluate  # noqa: E402

CONFIG = Path("config/verdict.yaml")
CACHE = Path("eval/labelled/system_runs.jsonl")


def labelled_cases() -> list[tuple[str, str, VerdictRequest]]:
    human = {i["id"]: i.get("human_verdict") for i in yaml.safe_load(Path("eval/labelled/ideas.yaml").read_text())["ideas"]}
    out = []
    for r in map(json.loads, CACHE.open()):
        if human.get(r["id"]):
            out.append((r["id"], human[r["id"]], VerdictRequest.model_validate(r["request"])))
    return out


def to_case(req: VerdictRequest, cfg: EngineConfig) -> Case:
    """Same construction as engine.decide; thresholds only affect evaluate(), so the grid search skips the
    sensitivity/what-if work. The before/after verdicts are cross-checked against the full decide()."""
    original = sorted(req.scores, key=lambda s: DIMENSIONS.index(s.dimension))
    adjusted = apply_challenges(original, req.challenges, cfg)
    return Case(raw={s.dimension: s.score for s in original if s.score is not None},
                penalised={s.dimension: s.score for s in adjusted if s.score is not None},
                confidences={s.dimension: s.confidence for s in adjusted}, weights=cfg.weights[req.profile.goal],
                gate_inputs=req.gate_inputs, available_hours=req.profile.available_hours)


def run(cases, cfg: EngineConfig, full: bool = False) -> tuple[dict, list[str], dict[str, str]]:
    if full:
        system = {i: decide(req, cfg).verdict for i, _, req in cases}
    else:
        system = {i: evaluate(case, cfg).verdict for i, _, case in cases}
    res = matrix([(h, system[i]) for i, h, _ in cases])
    false_gos = [i for i, h, _ in cases if system[i] == "GO" and h != "GO"]
    return res, false_gos, system


def with_thresholds(cfg: EngineConfig, t_go: float, t_no: float, floor: float) -> EngineConfig:
    d = cfg.model_dump()
    d["thresholds"] = {"T_go": t_go, "T_no": t_no, "floor": floor}
    return EngineConfig.model_validate(d)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true", help="update config/verdict.yaml with the tuned thresholds")
    a = ap.parse_args()
    cfg = load_config(str(CONFIG))
    cases = labelled_cases()
    if not cases:
        raise SystemExit("No idea has both a human_verdict (ideas.yaml) and a cached system run "
                         "(run eval/labelled/run_system.py, then label the ideas).")
    t = cfg.thresholds
    before, fg_before, _ = run(cases, cfg, full=True)
    fast = [(i, h, to_case(req, cfg)) for i, h, req in cases]

    best = None
    for t_go, t_no, floor in itertools.product(range(55, 91, 1), range(30, 71, 1), (1.0, 1.5, 2.0, 2.5)):
        if t_no > t_go:
            continue
        res, fg, _ = run(fast, with_thresholds(cfg, t_go, t_no, floor))
        key = (len(fg), -res["agreement"], abs(t_go - t.T_go) + abs(t_no - t.T_no) + abs(floor - t.floor))
        if best is None or key < best[0]:
            best = (key, (t_go, t_no, floor))
    t_go, t_no, floor = best[1]
    tuned = with_thresholds(cfg, t_go, t_no, floor)
    after, fg_after, system_after = run(cases, tuned, full=True)
    assert run(fast, tuned)[2] == system_after, "fast path disagrees with engine.decide"

    report = "\n\n".join([
        f"## Threshold tuning on {len(cases)} labelled ideas",
        render(before, f"Before (T_go={t.T_go}, T_no={t.T_no}, floor={t.floor})"),
        "False GOs before: " + (", ".join(fg_before) or "none"),
        render(after, f"After (T_go={t_go}, T_no={t_no}, floor={floor})"),
        "False GOs after: " + (", ".join(fg_after) or "none"),
        f"Note: thresholds tuned and evaluated on the same {len(cases)} ideas (no held-out set), so 'after' is optimistic.",
    ])
    print(report)
    Path("eval/results").mkdir(parents=True, exist_ok=True)
    Path("eval/results/tuning.md").write_text(report + "\n")
    Path("eval/results/tuning.json").write_text(json.dumps({
        "n": len(cases), "before": {"thresholds": t.model_dump(), **before, "false_go_ids": fg_before},
        "after": {"thresholds": {"T_go": t_go, "T_no": t_no, "floor": floor}, **after, "false_go_ids": fg_after},
        "system_after": system_after}, indent=2))
    if a.write:
        text = CONFIG.read_text()
        text = re.sub(r"^thresholds: \{.*\}$", f"thresholds: {{T_go: {t_go}, T_no: {t_no}, floor: {floor}}}",
                      text, count=1, flags=re.M)
        CONFIG.write_text(text)
        load_config(str(CONFIG))  # still valid
        print(f"\nupdated {CONFIG}: T_go={t_go}, T_no={t_no}, floor={floor} (commit it with eval/results/tuning.*)")


if __name__ == "__main__":
    main()
