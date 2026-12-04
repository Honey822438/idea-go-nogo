from services.kb.src.ingest import chunk, select

ROW = {"id": "card_a1", "name": "NoteFast", "summary": "Fast markdown notes for students",
       "source": "hackernews", "url": "https://x/1", "fetched_at": "2026-12-01",
       "text": "Fast markdown notes for students. Export to PDF is slow. Sync breaks offline."}


def test_dedupe_by_url_and_name():
    dup_url = dict(ROW)
    dup_name = {**ROW, "id": "card_b2", "url": "https://y/2", "source": "github"}
    other = {**ROW, "id": "card_c3", "url": "https://z/3", "name": "Other", "summary": "Budget app"}
    keep, dropped = select([ROW, dup_url, dup_name, other, {"bad": 1}], {})
    assert [c.id for c in keep] == ["card_a1", "card_c3"]
    assert dropped == {"dup_url": 1, "dup_name": 1, "invalid": 1}


def test_rerun_adds_nothing():
    existing = {"notefast": [("card_a1", ROW["summary"])]}
    keep, _ = select([ROW], existing)
    assert keep == []


def test_chunk_ids_keep_card_id():
    from common.schemas import IdeaCard
    ids = [cid for cid, _ in chunk(IdeaCard.model_validate(ROW))]
    assert ids[0] == "card_a1#c0" and all(i.startswith("card_a1#c") for i in ids)
