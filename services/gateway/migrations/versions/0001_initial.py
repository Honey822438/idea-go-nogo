"""initial application tables

Revision ID: 0001
"""

import sqlalchemy as sa
from alembic import op

revision = "0001"
down_revision = None


def _fk(name: str, target: str, **kwargs: object) -> sa.Column:
    return sa.Column(name, sa.String, sa.ForeignKey(target), nullable=False, **kwargs)


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", sa.String, primary_key=True),
        sa.Column("email", sa.String, nullable=False, unique=True),
        sa.Column("hash", sa.String, nullable=False),
        sa.Column("created_at", sa.DateTime, nullable=False),
    )
    op.create_table(
        "profiles",
        _fk("user_id", "users.id", primary_key=True),
        sa.Column("data", sa.JSON, nullable=False),
        sa.Column("version", sa.Integer, nullable=False),
    )
    op.create_table(
        "ideas",
        sa.Column("id", sa.String, primary_key=True),
        _fk("user_id", "users.id", index=True),
        sa.Column("title", sa.String, nullable=False),
        sa.Column("source", sa.String, nullable=False),
        sa.Column("created_at", sa.DateTime, nullable=False),
    )
    op.create_table(
        "idea_versions",
        _fk("idea_id", "ideas.id", primary_key=True),
        sa.Column("version", sa.Integer, primary_key=True),
        sa.Column("text", sa.String, nullable=False),
        sa.Column("created_at", sa.DateTime, nullable=False),
    )
    op.create_table(
        "verdicts",
        sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
        _fk("idea_id", "ideas.id", index=True),
        sa.Column("version", sa.Integer, nullable=False),
        sa.Column("run_id", sa.String, nullable=False),
        sa.Column("verdict", sa.String, nullable=False),
        sa.Column("score", sa.Float),
        sa.Column("confidence", sa.Float),
        sa.Column("card", sa.JSON, nullable=False),
        sa.UniqueConstraint("run_id", "idea_id", "version"),
    )
    op.create_table(
        "dimension_scores",
        sa.Column("verdict_id", sa.Integer, sa.ForeignKey("verdicts.id"), primary_key=True),
        sa.Column("dimension", sa.String, primary_key=True),
        sa.Column("score", sa.Float),
        sa.Column("conf", sa.Float, nullable=False),
        sa.Column("evidence", sa.JSON, nullable=False),
    )
    op.create_table(
        "runs",
        sa.Column("id", sa.String, primary_key=True),
        _fk("user_id", "users.id", index=True),
        sa.Column("type", sa.String, nullable=False),
        sa.Column("status", sa.String, nullable=False),
        sa.Column("cache_key", sa.String),
        sa.Column("idea_id", sa.String),
        sa.Column("state", sa.JSON, nullable=False),
        sa.Column("created_at", sa.DateTime, nullable=False),
    )
    op.create_table(
        "approvals",
        sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
        _fk("run_id", "runs.id", index=True),
        sa.Column("action", sa.String, nullable=False),
        sa.Column("decision", sa.String, nullable=False),
    )
    op.create_table(
        "traces_index",
        _fk("run_id", "runs.id", primary_key=True),
        sa.Column("cost", sa.Float, nullable=False),
        sa.Column("latency", sa.Float, nullable=False),
        sa.Column("status", sa.String, nullable=False),
    )
    op.create_table(
        "conversations",
        _fk("idea_id", "ideas.id", primary_key=True),
        sa.Column("turns", sa.JSON, nullable=False),
    )


def downgrade() -> None:
    for table in (
        "conversations",
        "traces_index",
        "approvals",
        "runs",
        "dimension_scores",
        "verdicts",
        "idea_versions",
        "ideas",
        "profiles",
        "users",
    ):
        op.drop_table(table)
