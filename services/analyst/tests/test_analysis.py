from datetime import date

import numpy as np

from services.analyst.src.analysis import analyse, kmeans, trend


def test_kmeans_separates_clear_groups():
    x = np.vstack([np.tile([1, 0, 0], (10, 1)), np.tile([0, 1, 0], (10, 1))]) + 0.01
    lab = kmeans(x, 2)
    assert len(set(lab[:10])) == 1 and len(set(lab[10:])) == 1 and lab[0] != lab[10]


def test_trend_sign():
    assert trend([0, 1, 2, 3, 4, 5]) > 0.05 and trend([5, 5, 5, 5]) == 0 and trend([0] * 6) == 0


def test_analyse_names_niches_and_finds_gap():
    cards, emb = [], []
    for i in range(12):
        cards.append({"id": f"card_f{i}", "name": f"Flash{i}", "summary": "flashcards spaced repetition study",
                      "source": "stackexchange" if i < 8 else "github", "url": "u", "stage": "unknown" if i < 8
                      else "launched", "niche_tags": [], "published_at": f"2026-{(i % 12) + 1:02d}-01"})
        emb.append([1, 0.01 * i, 0])
    for i in range(12):
        cards.append({"id": f"card_b{i}", "name": f"Budget{i}", "summary": "budget finance expenses tracker",
                      "source": "github", "url": "u", "stage": "launched", "niche_tags": [], "published_at": None})
        emb.append([0, 1, 0.01 * i])
    res = analyse(cards, np.array(emb, dtype=float), k=2, today=date(2026, 12, 4))
    names = {n["name"] for n in res["niches"]}
    assert any("flashcards" in n or "spaced" in n for n in names)
    top = res["gaps"][0]
    assert top["complaints"] == 8 and top["products"] == 4 and top["evidence"][0]["evidence_id"].endswith("#c0")
    assert len(res["niches"][0]["series"]) == 12
