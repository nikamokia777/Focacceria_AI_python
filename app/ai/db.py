"""The assistant's own tables. They are not in Base, so the rest of the app and its tests don't depend on them.

AiBase: chats, saved answers, costs, approvals. They work on PostgreSQL and on SQLite (tests).
ai_documents and ai_chunks (texts with vectors) need PostgreSQL with pgvector; app/ai/rag uses them with plain SQL.
All of them are made by Alembic (0004 – 0007).
"""

from datetime import UTC, datetime
from decimal import Decimal
from uuid import uuid4

from sqlalchemy import DateTime, ForeignKey, Index, Integer, Numeric, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from sqlalchemy.types import JSON

Json = JSON().with_variant(JSONB(), "postgresql")


def new_id() -> str:
    return uuid4().hex


def now() -> datetime:
    return datetime.now(UTC)


def utc(at: datetime) -> datetime:
    """SQLite gives back times without a zone."""
    return at if at.tzinfo else at.replace(tzinfo=UTC)


class AiBase(DeclarativeBase):
    pass


def _created(index: bool = False) -> Mapped[datetime]:
    return mapped_column(DateTime(timezone=True), default=now, server_default=func.now(), index=index)


class Thread(AiBase):
    """One chat of one person. Deleted by the person, or 90 days after its last message."""

    __tablename__ = "ai_threads"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    user_id: Mapped[int] = mapped_column(Integer, index=True)
    title: Mapped[str] = mapped_column(String(200))
    updated_at: Mapped[datetime] = _created(index=True)


class Message(AiBase):
    """What the panel shows again when an earlier chat is opened."""

    __tablename__ = "ai_messages"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    thread_id: Mapped[str] = mapped_column(ForeignKey("ai_threads.id", ondelete="CASCADE"), index=True)
    role: Mapped[str] = mapped_column(String(10))  # user | assistant
    text: Mapped[str] = mapped_column(Text)
    extra: Mapped[dict] = mapped_column(Json, default=dict)  # {places, sources, actions: [id], files: [what the panel shows]}
    rating: Mapped[int | None] = mapped_column(Integer, nullable=True)  # 1 or -1
    comment: Mapped[str] = mapped_column(String(500), default="")
    created_at: Mapped[datetime] = _created()


class File(AiBase):
    """What a file for download holds (app/ai/files.py writes it as Excel, Word or PDF). Only for the person who asked; goes with its chat."""

    __tablename__ = "ai_files"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    user_id: Mapped[int] = mapped_column(Integer)
    thread_id: Mapped[str | None] = mapped_column(ForeignKey("ai_threads.id", ondelete="CASCADE"), nullable=True, index=True)  # empty until the answer is kept
    content: Mapped[dict] = mapped_column(Json)
    created_at: Mapped[datetime] = _created()


class Upload(AiBase):
    """What was read from a photo, PDF or Excel the person attached (app/ai/uploads.py). The file itself is never kept. Goes with its chat."""

    __tablename__ = "ai_uploads"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    user_id: Mapped[int] = mapped_column(Integer)
    thread_id: Mapped[str | None] = mapped_column(ForeignKey("ai_threads.id", ondelete="CASCADE"), nullable=True, index=True)  # empty until it is asked about
    name: Mapped[str] = mapped_column(String(120))
    kind: Mapped[str] = mapped_column(String(10))  # photo | pdf | excel | csv
    reading: Mapped[dict] = mapped_column(Json)
    created_at: Mapped[datetime] = _created()


class Answer(AiBase):
    """A finished answer, used again for the same question while its data is unchanged (app/ai/cache.py)."""

    __tablename__ = "ai_answers"

    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    answer: Mapped[dict] = mapped_column(Json)
    depends: Mapped[list] = mapped_column(Json, default=list)  # the kv keys it was made from …
    stamp: Mapped[str] = mapped_column(String(32), default="")  # … and what kv.stamp() said then
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    created_at: Mapped[datetime] = _created()


class Usage(AiBase):
    """One call of a model (or a question answered without one): who, what, how much. Never the text."""

    __tablename__ = "ai_usage"
    __table_args__ = (Index("ix_ai_usage_day", "day", "kind"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    day: Mapped[str] = mapped_column(String(10))  # the Tbilisi date, 2026-12-25
    kind: Mapped[str] = mapped_column(String(10))  # question | call | embed
    user_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    agent: Mapped[str] = mapped_column(String(30), default="")
    model: Mapped[str] = mapped_column(String(80), default="")
    input_tokens: Mapped[int] = mapped_column(Integer, default=0)
    cached_tokens: Mapped[int] = mapped_column(Integer, default=0)
    output_tokens: Mapped[int] = mapped_column(Integer, default=0)
    usd: Mapped[Decimal] = mapped_column(Numeric(12, 6), default=Decimal(0))
    ms: Mapped[int] = mapped_column(Integer, default=0)
    cache_hit: Mapped[bool] = mapped_column(default=False)
    backup: Mapped[bool] = mapped_column(default=False)  # the other provider answered, because the first was down
    created_at: Mapped[datetime] = _created()


class Action(AiBase):
    """Something the assistant prepared and a person decides (app/ai/actions.py)."""

    __tablename__ = "ai_actions"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    type: Mapped[str] = mapped_column(String(30))
    payload: Mapped[dict] = mapped_column(Json)
    summary_ka: Mapped[str] = mapped_column(String(300))
    summary_en: Mapped[str] = mapped_column(String(300))
    rows: Mapped[list] = mapped_column(Json, default=list)  # the lines of the card: [{label_ka, label_en, before?, after}]
    before: Mapped[dict | None] = mapped_column(Json, nullable=True)  # what the data was when it was proposed
    required_role: Mapped[str] = mapped_column(String(20))
    status: Mapped[str] = mapped_column(String(10), default="pending", index=True)
    created_by: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[datetime] = _created()
    decided_by: Mapped[int | None] = mapped_column(Integer, nullable=True)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    result: Mapped[dict | None] = mapped_column(Json, nullable=True)
    idempotency_key: Mapped[str] = mapped_column(String(64), unique=True)


class Audit(AiBase):
    """Every step of every action. The database refuses to change or delete these rows."""

    __tablename__ = "ai_audit"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    action_id: Mapped[str] = mapped_column(String(32), index=True)
    event: Mapped[str] = mapped_column(String(20))  # proposed | approved | rejected | done | failed | expired | changed
    user_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    detail: Mapped[dict] = mapped_column(Json, default=dict)
    created_at: Mapped[datetime] = _created()
