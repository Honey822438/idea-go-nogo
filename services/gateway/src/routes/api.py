from typing import Annotated, Any

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from common.schemas import Dimension, RunState, StudentProfile, VerdictCard
from src.deps import IdeasDep, RunsDep, StoreDep, UserDep
from src.services.auth import check_password, hash_password, make_token

router = APIRouter()

EMAIL = r"^[^@\s]+@[^@\s]+\.[^@\s]+$"


class Credentials(BaseModel):
    email: str = Field(pattern=EMAIL, max_length=254)
    password: str = Field(min_length=8, max_length=128)


class Token(BaseModel):
    token: str


class ProfileIn(BaseModel):
    skills: list[str] = Field(default_factory=list, max_length=30)
    hours_per_week: float = Field(ge=0, le=168)
    weeks_available: int = Field(ge=0, le=520)
    team_size: int = Field(ge=1, le=20)
    compute: str = Field(default="laptop", pattern="^(laptop|free_gpu|paid)$")
    goal: str = Field(pattern="^(startup|portfolio|course_project)$")
    interests: list[str] = Field(default_factory=list, max_length=30)


class DiscoverIn(BaseModel):
    niche: str | None = Field(default=None, max_length=200)


class ValidateIn(BaseModel):
    title: str = Field(min_length=3, max_length=120)
    text: str = Field(min_length=20, max_length=4000)
    idea_id: str | None = None


class AnswerIn(BaseModel):
    answer: str = Field(min_length=1, max_length=1000)


class ApproveIn(BaseModel):
    approved: bool


class ChallengeIn(BaseModel):
    dimension: Dimension


class WhatIfIn(BaseModel):
    changes: dict[Dimension, Annotated[float, Field(ge=0, le=5)]] = Field(min_length=1)


def _token(request: Request, user_id: str) -> Token:
    settings = request.app.state.settings
    return Token(token=make_token(user_id, settings.jwt_secret, settings.token_hours))


@router.post("/auth/register", status_code=201)
def register(body: Credentials, request: Request, store: StoreDep) -> Token:
    email = body.email.lower()
    if store.user_by_email(email):
        raise HTTPException(409, "this email is already registered")
    return _token(request, store.add_user(email, hash_password(body.password)).id)


@router.post("/auth/login")
def login(body: Credentials, request: Request, store: StoreDep) -> Token:
    user = store.user_by_email(body.email.lower())
    if user is None or not check_password(body.password, user.hash):
        raise HTTPException(401, "wrong email or password")
    return _token(request, user.id)


@router.get("/profile")
def get_profile(user_id: UserDep, store: StoreDep) -> dict[str, Any]:
    row = store.profile(user_id)
    if row is None:
        raise HTTPException(404, "no profile yet")
    return {**row.data, "user_id": user_id, "version": row.version}


@router.put("/profile")
def put_profile(body: ProfileIn, user_id: UserDep, store: StoreDep) -> dict[str, Any]:
    profile = StudentProfile.model_validate({**body.model_dump(), "user_id": user_id})
    row = store.save_profile(user_id, profile.model_dump(exclude={"user_id"}))
    return {**row.data, "user_id": user_id, "version": row.version}


@router.post("/validate", status_code=202)
def validate(body: ValidateIn, request: Request, user_id: UserDep, runs: RunsDep) -> RunState:
    state = runs.validate(user_id, body.title, body.text, body.idea_id)
    if state.cache_hit:
        request.app.state.cache.hit("metrics:cache_hits", 30 * 24 * 3600)
    return state


@router.post("/discover", status_code=202)
def discover(body: DiscoverIn, user_id: UserDep, runs: RunsDep) -> RunState:
    return runs.discover(user_id, body.niche)


@router.get("/runs/{run_id}")
def get_run(run_id: str, user_id: UserDep, runs: RunsDep) -> RunState:
    return runs.get(user_id, run_id)


@router.get("/runs/{run_id}/events")
def run_events(run_id: str, user_id: UserDep, runs: RunsDep) -> StreamingResponse:
    return StreamingResponse(
        runs.stream(user_id, run_id),
        media_type="text/event-stream",
        headers={"X-Accel-Buffering": "no", "Cache-Control": "no-cache"},
    )


@router.post("/runs/{run_id}/answer", status_code=202)
def answer(run_id: str, body: AnswerIn, user_id: UserDep, runs: RunsDep) -> dict[str, str]:
    runs.answer(user_id, run_id, body.answer)
    return {"status": "accepted"}


@router.post("/runs/{run_id}/approve", status_code=202)
def approve(run_id: str, body: ApproveIn, user_id: UserDep, runs: RunsDep) -> dict[str, str]:
    runs.approve(user_id, run_id, body.approved)
    return {"status": "accepted"}


@router.get("/ideas")
def list_ideas(user_id: UserDep, ideas: IdeasDep) -> list[dict[str, Any]]:
    return ideas.list_ideas(user_id)


@router.get("/ideas/{idea_id}/versions")
def versions(idea_id: str, user_id: UserDep, ideas: IdeasDep) -> list[dict[str, Any]]:
    return ideas.versions(user_id, idea_id)


@router.get("/compare")
def compare(
    user_id: UserDep, ideas: IdeasDep, a: str = Query(), b: str = Query()
) -> dict[str, Any]:
    return ideas.compare(user_id, a, b)


@router.post("/ideas/{idea_id}/challenge")
def challenge(
    idea_id: str, body: ChallengeIn, user_id: UserDep, ideas: IdeasDep
) -> dict[str, Any]:
    return ideas.challenge(user_id, idea_id, body.dimension)


@router.post("/ideas/{idea_id}/whatif")
def whatif(idea_id: str, body: WhatIfIn, user_id: UserDep, ideas: IdeasDep) -> VerdictCard:
    return ideas.what_if(user_id, idea_id, body.changes)
