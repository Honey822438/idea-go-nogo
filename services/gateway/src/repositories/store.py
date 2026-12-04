"""All database access for the gateway."""

import uuid
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from common.schemas import VerdictCard
from src.db import (
    Approval,
    DimensionRow,
    Idea,
    IdeaVersion,
    Profile,
    Run,
    TraceIndex,
    User,
    VerdictRow,
)


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:12]}"


class Store:
    def __init__(self, session: Session) -> None:
        self.session = session

    # users and profiles
    def user_by_email(self, email: str) -> User | None:
        return self.session.scalar(select(User).where(User.email == email))

    def user(self, user_id: str) -> User | None:
        return self.session.get(User, user_id)

    def add_user(self, email: str, password_hash: str) -> User:
        user = User(id=new_id("u"), email=email, hash=password_hash)
        self.session.add(user)
        self.session.flush()
        return user

    def profile(self, user_id: str) -> Profile | None:
        return self.session.get(Profile, user_id)

    def save_profile(self, user_id: str, data: dict[str, Any]) -> Profile:
        profile = self.profile(user_id)
        if profile is None:
            profile = Profile(user_id=user_id, data=data, version=1)
            self.session.add(profile)
        elif profile.data != data:
            profile.data = data
            profile.version += 1
        self.session.flush()
        return profile

    # ideas
    def idea(self, user_id: str, idea_id: str) -> Idea | None:
        idea = self.session.get(Idea, idea_id)
        return idea if idea and idea.user_id == user_id else None

    def ideas(self, user_id: str) -> list[Idea]:
        query = select(Idea).where(Idea.user_id == user_id).order_by(Idea.created_at.desc())
        return list(self.session.scalars(query))

    def add_idea(self, user_id: str, title: str, source: str, text: str) -> Idea:
        idea = Idea(id=new_id("idea"), user_id=user_id, title=title, source=source)
        self.session.add(idea)
        self.session.flush()
        self.add_version(idea.id, 1, text)
        return idea

    def add_version(self, idea_id: str, version: int, text: str) -> None:
        self.session.add(IdeaVersion(idea_id=idea_id, version=version, text=text))
        self.session.flush()

    def latest_version(self, idea_id: str) -> IdeaVersion:
        query = (
            select(IdeaVersion)
            .where(IdeaVersion.idea_id == idea_id)
            .order_by(IdeaVersion.version.desc())
        )
        return self.session.scalars(query).first()  # type: ignore[return-value]

    def versions(self, idea_id: str) -> list[IdeaVersion]:
        query = (
            select(IdeaVersion)
            .where(IdeaVersion.idea_id == idea_id)
            .order_by(IdeaVersion.version)
        )
        return list(self.session.scalars(query))

    def idea_with_text(self, user_id: str, text: str) -> Idea | None:
        for idea in self.ideas(user_id):
            if self.latest_version(idea.id).text == text:
                return idea
        return None

    # verdicts
    def save_card(self, card: VerdictCard) -> None:
        verdict = card.verdict
        row = VerdictRow(
            idea_id=verdict.idea_id,
            version=verdict.version,
            run_id=verdict.run_id,
            verdict=verdict.verdict,
            score=verdict.score,
            confidence=verdict.confidence,
            card=card.model_dump(mode="json"),
        )
        self.session.add(row)
        self.session.flush()
        self.session.add_all(
            DimensionRow(
                verdict_id=row.id,
                dimension=s.dimension,
                score=s.score,
                conf=s.confidence,
                evidence=list(s.evidence_ids),
            )
            for s in verdict.scores
        )
        self.session.flush()

    def card(self, idea_id: str, version: int | None = None) -> VerdictCard | None:
        query = select(VerdictRow).where(VerdictRow.idea_id == idea_id)
        if version is not None:
            query = query.where(VerdictRow.version == version)
        row = self.session.scalars(
            query.order_by(VerdictRow.version.desc(), VerdictRow.id.desc())
        ).first()
        return VerdictCard.model_validate(row.card) if row else None

    # runs
    def run(self, user_id: str, run_id: str) -> Run | None:
        run = self.session.get(Run, run_id)
        return run if run and run.user_id == user_id else None

    def add_run(self, run: Run) -> None:
        self.session.add(run)
        self.session.flush()

    def add_approval(self, run_id: str, action: str, decision: str) -> None:
        self.session.add(Approval(run_id=run_id, action=action, decision=decision))

    def index_trace(self, run_id: str, cost: float, latency: float, status: str) -> None:
        self.session.merge(TraceIndex(run_id=run_id, cost=cost, latency=latency, status=status))

    def counts(self) -> dict[str, float]:
        def count(model: type) -> int:
            return self.session.scalar(select(func.count()).select_from(model)) or 0

        return {
            "users": count(User),
            "runs": count(Run),
            "verdicts": count(VerdictRow),
            "approvals": count(Approval),
            "cost_usd": self.session.scalar(select(func.sum(TraceIndex.cost))) or 0.0,
        }
