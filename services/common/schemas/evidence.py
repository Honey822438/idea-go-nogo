from pydantic import Field

from ._base import Schema

EVIDENCE_ID_PATTERN = r"^card_[A-Za-z0-9]+#c\d+$"


class EvidenceItem(Schema):
    """2.2 Evidence item (from M6). evidence_id = card_id#cN."""

    evidence_id: str = Field(pattern=EVIDENCE_ID_PATTERN)
    card_id: str
    quote: str
    source: str
    url: str
    retrieved_at: str
