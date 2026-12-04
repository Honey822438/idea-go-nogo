"""M7: cluster cards into named niches, monthly series + trend, and gaps (complaints with few products)."""
import re
from collections import Counter
from datetime import date
from typing import Any

import numpy as np

STOP = set("""a an the and or for to of in on with by from your you my our is are be this that it its as at
into using use used build built made make app apps tool tools based open source free simple new best way how
what why can not no any all more most than via just get like i we me show hn ask project software alternative
looking need web online was were been about actually building have has had would could should there their them they then also only really some much many very one two first after before over out up down here when where which who will just even still every into lot thing things want know think got going been being does did done using user users post article year years day days time""".split())
COMPLAINT_SOURCES = {"stackexchange"}


def kmeans(x: np.ndarray, k: int, iters: int = 25, seed: int = 0) -> np.ndarray:
    rng = np.random.default_rng(seed)
    x = x / np.linalg.norm(x, axis=1, keepdims=True)
    centers = x[rng.choice(len(x), size=k, replace=False)]
    labels = np.zeros(len(x), dtype=int)
    for _ in range(iters):
        new = np.argmax(x @ centers.T, axis=1)  # cosine
        if np.array_equal(new, labels) and _:
            break
        labels = new
        for j in range(k):
            m = x[labels == j]
            if len(m):
                c = m.mean(axis=0)
                centers[j] = c / np.linalg.norm(c)
    return labels


def words(s: str) -> list[str]:
    return [w for w in re.findall(r"[a-z][a-z0-9+#-]{2,}", s.lower()) if w not in STOP]


def name_clusters(texts: list[str], labels: np.ndarray, top: int = 3) -> dict[int, list[str]]:
    overall = Counter(w for t in texts for w in set(words(t)))
    n = len(texts)
    names = {}
    for j in sorted(set(labels.tolist())):
        idx = np.where(labels == j)[0]
        c = Counter(w for i in idx for w in set(words(texts[i])))
        score = {w: (cnt / len(idx)) * np.log(n / overall[w]) for w, cnt in c.items() if cnt >= 2}
        names[j] = [w for w, _ in sorted(score.items(), key=lambda t: -t[1])[:top]] or ["misc"]
    return names


def is_complaint(card: dict[str, Any]) -> bool:
    return card["source"] in COMPLAINT_SOURCES or "complaint" in (card.get("niche_tags") or [])


def is_launch(card: dict[str, Any]) -> bool:
    return card.get("stage") == "launched"


def months_back(today: date, n: int) -> list[str]:
    y, m = today.year, today.month
    out = []
    for _ in range(n):
        out.append(f"{y:04d}-{m:02d}")
        m -= 1
        if m == 0:
            y, m = y - 1, 12
    return out[::-1]


def trend(series: list[int]) -> float:
    """Least-squares slope over the series, relative to its mean (share per month)."""
    y = np.array(series, dtype=float)
    if y.sum() == 0:
        return 0.0
    x = np.arange(len(y))
    slope = np.polyfit(x, y, 1)[0]
    return float(round(slope / max(y.mean(), 1e-9), 3))


def analyse(cards: list[dict[str, Any]], emb: np.ndarray, k: int = 24, today: date | None = None) -> dict[str, Any]:
    today = today or date.today()
    labels = kmeans(emb, min(k, len(cards)))
    names = name_clusters([f"{c['name']} {c['summary']}" for c in cards], labels)
    months = months_back(today, 12)
    sizes = Counter(labels.tolist())
    median = float(np.median(list(sizes.values())))
    niches, gaps = [], []
    for j, kw in names.items():
        members = [c for c, lab in zip(cards, labels) if lab == j]
        by_month = Counter((c["published_at"] or "")[:7] for c in members)
        launches_m = Counter((c["published_at"] or "")[:7] for c in members if is_launch(c))
        mentions = [by_month.get(m, 0) for m in months]
        slope = trend(mentions)
        n_launch = sum(is_launch(c) for c in members)
        complaints = [c for c in members if is_complaint(c)]
        status = "rising" if slope > 0.05 else (
            "saturated" if len(members) > 1.5 * median and n_launch > len(complaints) else "flat")
        nid = f"niche_{j:02d}"
        niche = {"id": nid, "name": " / ".join(kw), "keywords": kw, "size": len(members), "launches": n_launch,
                 "complaints": len(complaints), "trend_slope": slope, "status": status,
                 "series": [{"month": m, "mentions": by_month.get(m, 0), "launches": launches_m.get(m, 0)}
                            for m in months],
                 "sources": dict(Counter(c["source"] for c in members))}
        niches.append(niche)
        if complaints:
            gaps.append({"niche_id": nid, "niche": niche["name"], "gap_score": round(len(complaints) / (n_launch + 1), 2),
                         "complaints": len(complaints), "products": n_launch,
                         "examples": [c["summary"][:160] for c in complaints[:3]],
                         "evidence": [{"evidence_id": f"{c['id']}#c0", "card_id": c["id"], "quote": c["summary"][:300],
                                       "source": c["source"], "url": c["url"], "retrieved_at": today.isoformat()}
                                      for c in complaints[:4]]})
    niches.sort(key=lambda n: -n["size"])
    gaps.sort(key=lambda g: (-g["gap_score"], -g["complaints"]))
    return {"niches": niches, "gaps": gaps, "computed_at": today.isoformat(), "k": len(names)}


def matches(niche_name: str, keywords: list[str], query: str) -> bool:
    q = set(words(query))
    return not q or bool(q & set(keywords)) or query.lower() in niche_name.lower()
