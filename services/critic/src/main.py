import os

from fastapi import FastAPI
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, Field

from common.schemas import EvidenceItem
from src.guard import check_claim, find_injections, input_rail, sanitise

app = FastAPI(title="M12 Critic and Guardrails")
MIN_OVERLAP = float(os.environ.get("CRITIC_MIN_OVERLAP") or 0.35)
COUNTERS = {"claims_checked": 0, "claims_rejected": 0, "injections_blocked": 0, "inputs_rejected": 0}


class Claim(BaseModel):
    claim: str = Field(max_length=4000)
    evidence_ids: list[str] = Field(default_factory=list)
    evidence: list[EvidenceItem] = Field(default_factory=list)


class CheckIn(BaseModel):
    claims: list[Claim] = Field(min_length=1, max_length=50)


class ClaimResult(BaseModel):
    claim: str
    supported: bool
    why: str


class CheckOut(BaseModel):
    results: list[ClaimResult]


class TextIn(BaseModel):
    text: str = Field(max_length=100_000)


class ScanOut(BaseModel):
    clean_text: str
    blocked: list[str]


class RailOut(BaseModel):
    allowed: bool
    reason: str


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/ready")
def ready() -> dict[str, str]:
    return {"status": "ready"}


@app.get("/metrics", response_class=PlainTextResponse)
def metrics() -> str:
    return "".join(f"critic_{name} {value}\n" for name, value in COUNTERS.items())


@app.post("/check")
def check(body: CheckIn) -> CheckOut:
    results = []
    for item in body.claims:
        quotes = {e.evidence_id: e.quote for e in item.evidence}
        supported, why = check_claim(item.claim, item.evidence_ids, quotes, MIN_OVERLAP)
        COUNTERS["claims_checked"] += 1
        COUNTERS["claims_rejected"] += not supported
        results.append(ClaimResult(claim=item.claim, supported=supported, why=why))
    return CheckOut(results=results)


@app.post("/scan")
def scan(body: TextIn) -> ScanOut:
    blocked = find_injections(body.text)
    COUNTERS["injections_blocked"] += len(blocked)
    return ScanOut(clean_text=sanitise(body.text), blocked=blocked)


@app.post("/input-rail")
def rail(body: TextIn) -> RailOut:
    allowed, reason = input_rail(body.text)
    COUNTERS["inputs_rejected"] += not allowed
    return RailOut(allowed=allowed, reason=reason)
