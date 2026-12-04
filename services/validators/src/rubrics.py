import os
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

RUBRICS_DIR = Path(os.getenv("RUBRICS_DIR", "rubrics"))


@lru_cache
def rubric(dim: str) -> dict[str, Any]:
    return yaml.safe_load((RUBRICS_DIR / f"{dim}.yaml").read_text())


def rubric_version(dim: str) -> str:
    return f"{dim}@v{rubric(dim)['version']}"


def bundle_version() -> str:
    p = RUBRICS_DIR / "VERSION"
    return p.read_text().strip() if p.exists() else "r1"


def rubric_text(dim: str) -> str:
    r = rubric(dim)
    anchors = "\n".join(f"  {k}: {v}" for k, v in sorted(r["anchors"].items(), reverse=True))
    rules = "\n".join(f"  - {x}" for x in r.get("rules", []))
    return (f"RUBRIC {dim}@v{r['version']} (0-5, higher is better for the student)\n"
            f"Question: {r.get('question', '')}\nAnchors:\n{anchors}\n" + (f"Rules:\n{rules}\n" if rules else ""))
