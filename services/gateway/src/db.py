from datetime import UTC, datetime
from typing import Any

from sqlalchemy import JSON, ForeignKey, UniqueConstraint, create_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker


def now() -> datetime:
    return datetime.now(UTC)


class Base(DeclarativeBase):
    type_annotation_map = {dict[str, Any]: JSON, list[Any]: JSON}


class User(Base):
    __tablename__ = "users"
    id: Mapped[str] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(unique=True)
    hash: Mapped[str]
    created_at: Mapped[datetime] = mapped_column(default=now)


class Profile(Base):
    __tablename__ = "profiles"
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), primary_key=True)
    data: Mapped[dict[str, Any]]
    version: Mapped[int] = mapped_column(default=1)


class Idea(Base):
    __tablename__ = "ideas"
    id: Mapped[str] = mapped_column(primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    title: Mapped[str]
    source: Mapped[str]
    created_at: Mapped[datetime] = mapped_column(default=now)


class IdeaVersion(Base):
    __tablename__ = "idea_versions"
    idea_id: Mapped[str] = mapped_column(ForeignKey("ideas.id"), primary_key=True)
    version: Mapped[int] = mapped_column(primary_key=True)
    text: Mapped[str]
    created_at: Mapped[datetime] = mapped_column(default=now)


class VerdictRow(Base):
    __tablename__ = "verdicts"
    __table_args__ = (UniqueConstraint("run_id", "idea_id", "version"),)
    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    idea_id: Mapped[str] = mapped_column(ForeignKey("ideas.id"), index=True)
    version: Mapped[int]
    run_id: Mapped[str]
    verdict: Mapped[str]
    score: Mapped[float | None]
    confidence: Mapped[float | None]
    card: Mapped[dict[str, Any]]


class DimensionRow(Base):
    __tablename__ = "dimension_scores"
    verdict_id: Mapped[int] = mapped_column(ForeignKey("verdicts.id"), primary_key=True)
    dimension: Mapped[str] = mapped_column(primary_key=True)
    score: Mapped[float | None]
    conf: Mapped[float]
    evidence: Mapped[list[Any]]


class Run(Base):
    __tablename__ = "runs"
    id: Mapped[str] = mapped_column(primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    type: Mapped[str]
    status: Mapped[str]
    cache_key: Mapped[str | None]
    idea_id: Mapped[str | None]
    state: Mapped[dict[str, Any]]
    created_at: Mapped[datetime] = mapped_column(default=now)


class Approval(Base):
    __tablename__ = "approvals"
    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    run_id: Mapped[str] = mapped_column(ForeignKey("runs.id"), index=True)
    action: Mapped[str]
    decision: Mapped[str]


class TraceIndex(Base):
    __tablename__ = "traces_index"
    run_id: Mapped[str] = mapped_column(ForeignKey("runs.id"), primary_key=True)
    cost: Mapped[float]
    latency: Mapped[float]
    status: Mapped[str]


class Conversation(Base):
    __tablename__ = "conversations"
    idea_id: Mapped[str] = mapped_column(ForeignKey("ideas.id"), primary_key=True)
    turns: Mapped[list[Any]]


def make_sessions(url: str) -> sessionmaker[Session]:
    args = {"check_same_thread": False} if url.startswith("sqlite") else {}
    engine = create_engine(url, connect_args=args, pool_pre_ping=True)
    return sessionmaker(engine, expire_on_commit=False)
