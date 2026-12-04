"""Export the test rows for hand-checking, and fold the checked labels back in.

  python jobs/finetune/handcheck.py export   # -> data/handcheck_person_a.jsonl, data/handcheck_person_b.jsonl
  python jobs/finetune/handcheck.py apply    # checked labels -> data/test.jsonl (gold labels for the eval)

The 10 test ideas are split by idea: the first 5 (sorted by idea_id) go to Person A, the last 5 to Person B,
so each person checks 30 rows (5 ideas x 6 dimensions). See docs/finetune-handcheck.md.
"""
import json
import sys
from pathlib import Path

DATA = Path(__file__).parent / "data"
WHO = {"a": "person_a", "b": "person_b"}


def all_rows() -> list[dict]:
    return [json.loads(line) for p in sorted(DATA.glob("all*.jsonl")) for line in open(p)]


def export() -> None:
    test = [r for r in all_rows() if r["split"] == "test"]
    ids = sorted({r["idea_id"] for r in test})
    owner = {iid: ("a" if n < 5 else "b") for n, iid in enumerate(ids)}
    for who, name in WHO.items():
        path = DATA / f"handcheck_{name}.jsonl"
        old = {(r["idea_id"], r["dimension"]): r for r in map(json.loads, open(path))} if path.exists() else {}
        rows = []
        for r in sorted(test, key=lambda r: (r["idea_id"], r["dimension"])):
            if owner[r["idea_id"]] != who:
                continue
            key = (r["idea_id"], r["dimension"])
            if key in old and old[key].get("checked"):  # never overwrite work already checked
                rows.append(old[key])
                continue
            draft = json.loads(r["messages"][2]["content"])
            rows.append({"idea_id": r["idea_id"], "dimension": r["dimension"], "drafted_by": r["drafted_by"],
                         "idea_and_evidence": r["messages"][1]["content"], "draft": draft, "label": draft,
                         "checked": False, "checked_by": "", "note": ""})
        path.write_text("".join(json.dumps(r, indent=None) + "\n" for r in rows))
        print(f"{path.name}: {len(rows)} rows, ideas {sorted({r['idea_id'] for r in rows})}")


def apply() -> None:
    labels = {}
    for name in WHO.values():
        path = DATA / f"handcheck_{name}.jsonl"
        for r in map(json.loads, open(path)) if path.exists() else []:
            if r.get("checked"):
                labels[(r["idea_id"], r["dimension"])] = r
    out, n = [], 0
    for r in all_rows():
        if r["split"] != "test":
            continue
        h = labels.get((r["idea_id"], r["dimension"]))
        if h:
            r["messages"][2]["content"] = json.dumps(h["label"])
            r.update(checked=True, checked_by=h["checked_by"], label_source="hand-checked")
            n += 1
        out.append(r)
    (DATA / "test.jsonl").write_text("".join(json.dumps(r) + "\n" for r in out))
    print(f"test.jsonl: {len(out)} rows, {n} hand-checked")


if __name__ == "__main__":
    {"export": export, "apply": apply}[sys.argv[1] if len(sys.argv) > 1 else "export"]()
