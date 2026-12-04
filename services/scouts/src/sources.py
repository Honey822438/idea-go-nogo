"""Scouts: turn official API responses into idea cards. All HTTP goes through M5 /fetch."""
import hashlib
from collections.abc import Awaitable, Callable
from datetime import date, datetime, timezone
from typing import Any

from common.schemas import IdeaCard

Fetch = Callable[[str, dict[str, Any]], Awaitable[Any]]

TOPICS = ["devtools", "education", "productivity", "health", "finance", "ai", "developer-tools",
          "accessibility", "climate", "students", "privacy", "analytics", "automation", "open-source",
          "nocode", "chatbot", "data", "security", "music", "travel"]


def card_id(url: str) -> str:
    return "card_" + hashlib.sha1(url.encode()).hexdigest()[:12]


def _day(v: Any) -> date | None:
    try:
        if isinstance(v, (int, float)):
            return datetime.fromtimestamp(v, tz=timezone.utc).date()
        return datetime.fromisoformat(str(v).replace("Z", "+00:00")).date()
    except (ValueError, TypeError, OSError):
        return None


def make_card(*, name: str, summary: str, source: str, url: str, published: Any,
              text: str, tags: list[str], problem: str = "", customer: str = "",
              stage: str = "unknown") -> IdeaCard:
    return IdeaCard(id=card_id(url), name=name.strip()[:120] or "untitled", summary=summary.strip()[:300],
                    problem=problem[:500], customer=customer, niche_tags=[t.lower() for t in tags if t][:8],
                    stage=stage, source=source, url=url, published_at=_day(published),
                    fetched_at=date.today(), text=text.strip()[:4000])


async def hackernews(fetch: Fetch, limit: int) -> list[IdeaCard]:
    """Show HN = launched products; Ask HN = complaints / unmet needs."""
    out: dict[str, IdeaCard] = {}
    for tag, kind in (("show_hn", "launch"), ("ask_hn", "complaint")):
        for topic in TOPICS:
            if len(out) >= limit:
                return list(out.values())
            body = await fetch("https://hn.algolia.com/api/v1/search",
                               {"tags": tag, "query": topic.replace("-", " "), "hitsPerPage": 50})
            for h in body.get("hits", []):
                title = (h.get("title") or "").strip()
                if not title:
                    continue
                url = f"https://news.ycombinator.com/item?id={h['objectID']}"
                text = h.get("story_text") or ""
                name = title.split(":", 1)[-1].split(" – ")[0].split(" - ")[0].strip()
                out[url] = make_card(
                    name=name, summary=title, source="hackernews", url=url, published=h.get("created_at"),
                    text=f"{title}. {text}", tags=[topic, kind],
                    problem=text[:500] if kind == "complaint" else "",
                    stage="launched" if kind == "launch" else "unknown")
    return list(out.values())


async def github(fetch: Fetch, limit: int) -> list[IdeaCard]:
    out: dict[str, IdeaCard] = {}
    for topic in TOPICS:
        if len(out) >= limit:
            break
        body = await fetch("https://api.github.com/search/repositories",
                           {"q": f"topic:{topic} stars:>20", "sort": "updated", "per_page": 100})
        for r in body.get("items", []):
            desc = r.get("description") or ""
            if not desc:
                continue
            out[r["html_url"]] = make_card(
                name=r["name"], summary=desc, source="github", url=r["html_url"],
                published=r.get("created_at"),
                text=f"{r['full_name']}: {desc}. Topics: {', '.join(r.get('topics', []))}. "
                     f"Stars: {r.get('stargazers_count', 0)}. Open issues: {r.get('open_issues_count', 0)}.",
                tags=[topic, *r.get("topics", [])[:4]], stage="launched")
    return list(out.values())[:limit]


async def devto(fetch: Fetch, limit: int) -> list[IdeaCard]:
    out: dict[str, IdeaCard] = {}
    for topic in TOPICS:
        if len(out) >= limit:
            break
        body = await fetch("https://dev.to/api/articles", {"tag": topic.replace("-", ""), "per_page": 60, "top": 365})
        for a in body if isinstance(body, list) else []:
            desc = a.get("description") or ""
            out[a["url"]] = make_card(
                name=a.get("title", ""), summary=desc or a.get("title", ""), source="devto", url=a["url"],
                published=a.get("published_at"), text=f"{a.get('title', '')}. {desc}",
                tags=[topic, *a.get("tag_list", [])[:4]])
    return list(out.values())[:limit]


async def stackexchange(fetch: Fetch, limit: int) -> list[IdeaCard]:
    out: dict[str, IdeaCard] = {}
    for page in range(1, 6):
        if len(out) >= limit:
            break
        body = await fetch("https://api.stackexchange.com/2.3/questions",
                           {"site": "softwarerecs", "pagesize": 100, "page": page, "sort": "votes",
                            "filter": "withbody"})
        for q in body.get("items", []):
            out[q["link"]] = make_card(
                name=q["title"], summary=q["title"], source="stackexchange", url=q["link"],
                published=q.get("creation_date"), text=f"{q['title']}. {q.get('body', '')[:1500]}",
                tags=["software-request", *q.get("tags", [])[:4]], problem=q.get("body", "")[:500])
    return list(out.values())[:limit]


SOURCES = {"hackernews": hackernews, "github": github, "devto": devto, "stackexchange": stackexchange}
