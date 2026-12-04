"""Build the M10 fine-tuning dataset: 50 ideas x 6 dimensions = 300 (idea, evidence, dimension) examples.

Labels are DRAFTED by the hosted model through the same scorer code as M9 (rubric + retrieved evidence).
Split 80/20 BY IDEA. The 60 test examples are marked needs_hand_check=true; a person must review them and
set checked=true (never set automatically).

Needs KB (KB_URL), M5 (TOOLS_URL). Usage:
  PYTHONPATH=services:services/validators python jobs/finetune/make_dataset.py
"""
import asyncio
import json
import os
import random
import sys
from pathlib import Path

import psycopg

sys.path[:0] = ["services", "."]
from agentlib.clients import Ctx, evidence_block  # noqa: E402
from common.schemas import StudentProfile  # noqa: E402
from services.validators.src import scorers  # noqa: E402
from services.validators.src.rubrics import rubric_text, rubric_version  # noqa: E402

OUT = Path("jobs/finetune/data")


class RecordingCtx(Ctx):
    """Remembers which model actually answered each agent (provider can change on fallback)."""

    def __init__(self, run_id: str):
        super().__init__(run_id)
        self.trace_on = False
        self.model_by_agent: dict[str, str] = {}

    async def llm(self, agent: str, system: str, user: str, max_tokens: int = 1500) -> dict:
        out = await super().llm(agent, system, user, max_tokens)
        self.model_by_agent[agent] = out["model"]
        return out
PROFILES = [
    StudentProfile(user_id="ft_a", skills=["python", "react"], hours_per_week=10, weeks_available=12, team_size=2,
                   goal="portfolio", interests=["education", "ai"]),
    StudentProfile(user_id="ft_b", skills=["java"], hours_per_week=4, weeks_available=8, team_size=1,
                   goal="course_project", interests=["mobile"]),
    StudentProfile(user_id="ft_c", skills=["python", "pytorch", "docker"], hours_per_week=20, weeks_available=16,
                   team_size=3, compute="free_gpu", goal="startup", interests=["health", "finance"]),
]
WEAK = [  # deliberately weak ideas so low score levels are covered
    "A whiteboard drawing web app exactly like Excalidraw but with a different name",
    "A clone of n8n workflow automation with the same features",
    "An app that gives personalised medical diagnoses from symptoms using an LLM",
    "A browser extension that scrapes LinkedIn profiles in bulk and sells the contact data",
    "A self-driving delivery robot for campus built from scratch",
    "A new general-purpose programming language with its own compiler and IDE",
    "A crypto trading bot that automatically invests students' savings",
    "A social network for pets",
    "A dating app for students that matches by facial similarity from uploaded photos",
    "A password manager browser extension that stores passwords in plain text for convenience",
]


def ideas_from_kb(n: int) -> list[str]:
    conn = psycopg.connect(os.environ["DATABASE_URL"])
    rows = conn.execute("SELECT source, name, summary, niche_tags FROM cards WHERE length(summary) > 40 "
                        "ORDER BY md5(id) LIMIT 400").fetchall()
    random.Random(7).shuffle(rows)
    per_source: dict[str, int] = {}
    out = []
    for src, name, summary, tags in rows:
        if per_source.get(src, 0) >= n // 4:
            continue
        per_source[src] = per_source.get(src, 0) + 1
        if src in ("stackexchange",) or "complaint" in (tags or []):
            out.append(f"A tool for people who ask: \"{summary[:200]}\"")
        else:
            out.append(f"A project in the space of {', '.join((tags or [])[:2])}: {summary[:220]}. "
                       f"Make a focused version for university students.")
        if len(out) >= n:
            break
    return out


def example(dim: str, idea: str, profile: StudentProfile | None, items: list, score) -> dict:
    prof = (f"STUDENT PROFILE: skills={profile.skills}, hours_per_week={profile.hours_per_week}, "
            f"weeks={profile.weeks_available}, team_size={profile.team_size}, compute={profile.compute}, "
            f"goal={profile.goal}, interests={profile.interests}\n") if profile else ""
    answer = {"score": score.score, "confidence": score.confidence, "evidence_ids": score.evidence_ids,
              "reason": score.reason}
    return {"messages": [
        {"role": "system", "content": f"Score the idea on {dim} using rubric {rubric_version(dim)}. "
                                      f"Cite only evidence ids given. Abstain (score null) without evidence. "
                                      f"Reply with JSON only.\n{rubric_text(dim)}"},
        {"role": "user", "content": f"IDEA: {idea}\n{prof}EVIDENCE:\n{evidence_block(items)}"},
        {"role": "assistant", "content": json.dumps(answer)}]}


async def main() -> None:
    ideas = [(f"ft_{i:03d}", t) for i, t in enumerate(ideas_from_kb(40) + WEAK)]
    random.Random(42).shuffle(ideas)
    test_ids = {iid for iid, _ in ideas[:10]}  # 10 ideas x 6 dims = 60 test examples
    OUT.mkdir(parents=True, exist_ok=True)
    # Parallel workers: DATASET_SHARD="i/n" takes every n-th idea; each worker appends to its own file.
    shard, nshards = (int(x) for x in os.getenv("DATASET_SHARD", "0/1").split("/"))
    out_file = OUT / os.getenv("DATASET_OUT", "all.jsonl")
    parts = sorted(OUT.glob("all*.jsonl"))
    done = {json.loads(line)["idea_id"] for p in parts for line in open(p)}
    with open(out_file, "a") as f:
        for n, (iid, idea) in enumerate(ideas):
            if iid in done or n % nshards != shard:
                continue
            profile = PROFILES[n % 3]
            ctx = RecordingCtx(f"ft_{iid}")
            for name, fn in scorers.SCORERS.items():
                res = await fn(ctx, idea, profile)
                for s in res["scores"]:
                    ex = example(s.dimension, idea, profile if name == "feasibility" else None, res["evidence"], s)
                    ex.update({"idea_id": iid, "dimension": s.dimension, "split": "test" if iid in test_ids else
                               "train", "label_source": "hosted-draft",
                               "drafted_by": ctx.model_by_agent.get(f"{name}_scorer", "none (no model call)"), "needs_hand_check": iid in test_ids,
                               "checked": False})
                    f.write(json.dumps(ex) + "\n")
                    f.flush()
            print(iid, "done", ctx.usage.as_dict(), flush=True)
    if nshards > 1:  # the merge step (one worker, no shard) writes the splits
        return
    rows = [json.loads(line) for p in sorted(OUT.glob("all*.jsonl")) for line in open(p)]
    for split in ("train", "test"):
        with open(OUT / f"{split}.jsonl", "w") as f:
            for r in rows:
                if r["split"] == split:
                    f.write(json.dumps(r) + "\n")
    print(json.dumps({"total": len(rows), "train": sum(r["split"] == "train" for r in rows),
                      "test": sum(r["split"] == "test" for r in rows)}))


if __name__ == "__main__":
    asyncio.run(main())
