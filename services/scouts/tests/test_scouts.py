import httpx
import pytest

from services.scouts.src.runner import run


def m5(handler):
    def h(req: httpx.Request) -> httpx.Response:
        import json
        body = json.loads(req.content)
        return handler(body["url"], body["params"])
    return httpx.AsyncClient(transport=httpx.MockTransport(h))


@pytest.mark.asyncio
async def test_one_source_down_does_not_fail_run():
    def handler(url, params):
        if "github" in url:
            return httpx.Response(504, json={"detail": "upstream error"})
        if "algolia" in url:
            return httpx.Response(200, json={"body": {"hits": [
                {"objectID": "1", "title": "Show HN: Foo – fast notes", "created_at": "2026-01-02T00:00:00Z"}]}})
        return httpx.Response(200, json={"body": []})
    cards, report = await run(["hackernews", "github", "devto"], 5, client=m5(handler))
    assert report["github"]["status"] == "failed"
    assert report["hackernews"]["status"] == "ok" and cards[0].name == "Foo"
    assert cards[0].id.startswith("card_") and cards[0].source == "hackernews"


@pytest.mark.asyncio
async def test_empty_source_gives_zero_cards():
    cards, report = await run(["devto"], 5, client=m5(lambda u, p: httpx.Response(200, json={"body": []})))
    assert cards == [] and report["devto"] == {"status": "ok", "cards": 0}


@pytest.mark.asyncio
async def test_all_requests_go_to_m5():
    seen = []

    def h(req):
        seen.append(req.url.path)
        return httpx.Response(200, json={"body": {"items": []}})
    await run(["github", "stackexchange"], 5, client=httpx.AsyncClient(transport=httpx.MockTransport(h)))
    assert seen and set(seen) == {"/fetch"}
