from datetime import date

from pydantic import Field

from ._base import Schema


class IdeaCard(Schema):
    """2.1 Idea card (M6)."""

    id: str = Field(pattern=r"^card_[A-Za-z0-9]+$")
    name: str
    summary: str
    problem: str = ""
    customer: str = ""
    niche_tags: list[str] = []
    stage: str = "unknown"
    funding_usd: float | None = Field(default=None, ge=0)
    source: str
    url: str
    published_at: date | None = None
    fetched_at: date
    text: str
