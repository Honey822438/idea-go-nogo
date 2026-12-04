from typing import Annotated

from pydantic import BaseModel, StringConstraints

EVIDENCE_ID_PATTERN = r"^[A-Za-z0-9_\-]+#[A-Za-z0-9_\-]+$"
EvidenceId = Annotated[str, StringConstraints(pattern=EVIDENCE_ID_PATTERN)]


class EvidenceItem(BaseModel):
    evidence_id: EvidenceId
    card_id: str
    quote: str
    source: str
    url: str
    retrieved_at: str
