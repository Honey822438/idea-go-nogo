import re
from pathlib import Path

import yaml

DIMS = ["demand_pain", "competition", "differentiation", "feasibility", "risk", "learning"]
ROOT = Path(__file__).parents[1] / "rubrics"


def test_six_rubrics_with_anchors_and_examples():
    for d in DIMS:
        r = yaml.safe_load((ROOT / f"{d}.yaml").read_text())
        assert r["dimension"] == d and isinstance(r["version"], int)
        assert sorted(r["anchors"]) == [0, 1, 2, 3, 4, 5]
        levels = {e["expected"]["score"] for e in r["examples"]}
        assert len(r["examples"]) >= 6 and len(levels) >= 5, d
        for e in r["examples"]:
            for eid in e["expected"]["evidence_ids"]:
                assert re.match(r"^card_[0-9a-f]+#c\d+$", eid)
