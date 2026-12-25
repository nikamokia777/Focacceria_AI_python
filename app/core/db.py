"""The database connection and the tables: `kv`, where everything is kept for now, and `users`.

`kv` holds the same keys and values the Cloudflare KV store had (orders, products, debts, …), so live data can be
imported 1:1 and every page gets exactly the answers it got before. Each change runs in a locked transaction
(see kv.py), so two people saving at the same moment no longer overwrite each other.
"""

from datetime import UTC, datetime

from sqlalchemy import Boolean, CheckConstraint, DateTime, Index, Integer, LargeBinary, String, func, text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from sqlalchemy.types import JSON


class Base(DeclarativeBase):
    pass


class KvEntry(Base):
    __tablename__ = "kv"

    key: Mapped[str] = mapped_column(String(512), primary_key=True)
    value: Mapped[bytes] = mapped_column(LargeBinary)
    meta: Mapped[dict | None] = mapped_column(JSON, nullable=True)  # e.g. an uploaded file's { name, size, at }
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, index=True)
    # when it was last written: the assistant's saved answers are only used while the data under them is unchanged
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(UTC), server_default=func.now())


class User(Base):
    """A person who can log in (app/services/auth.py). People are switched off, never deleted."""

    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint("role IN ('ceo', 'manager')", name="ck_users_role"),
        # one active CEO and one active manager
        Index("uq_users_active_role", "role", unique=True, postgresql_where=text("active"), sqlite_where=text("active")),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(80))
    role: Mapped[str] = mapped_column(String(20))
    password_hash: Mapped[str] = mapped_column(String(300))
    must_change: Mapped[bool] = mapped_column(Boolean, default=False)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    session_version: Mapped[int] = mapped_column(Integer, default=1)  # goes up → all of this person's sessions end
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(UTC), server_default=func.now())


class Database:
    def __init__(self, url: str):
        self.url = url
        self.is_postgres = url.startswith("postgresql")
        self.engine: AsyncEngine = create_async_engine(url, pool_pre_ping=self.is_postgres)
        self.sessions = async_sessionmaker(self.engine, expire_on_commit=False, class_=AsyncSession)

    async def create_tables(self) -> None:
        """Used by tests and the first local run; real upgrades go through Alembic."""
        async with self.engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

    async def close(self) -> None:
        await self.engine.dispose()
