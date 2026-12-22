"""The database connection and the one table everything is kept in for now.

`kv` holds the same keys and values the Cloudflare KV store had (orders, products, debts, …), so live data can be
imported 1:1 and every page gets exactly the answers it got before. Each change runs in a locked transaction
(see kv.py), so two people saving at the same moment no longer overwrite each other.
"""

from datetime import datetime

from sqlalchemy import DateTime, LargeBinary, String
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
