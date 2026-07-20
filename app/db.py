import os

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

DATABASE_URL = os.getenv(
    "DATABASE_URL", "postgresql+asyncpg://netaro:netaro@localhost:5432/netaro"
)

engine = create_async_engine(DATABASE_URL, pool_pre_ping=True)
SessionFactory = async_sessionmaker(engine, expire_on_commit=False)


async def check_database() -> None:
    async with SessionFactory() as session:
        await session.execute(text("SELECT 1"))


SessionMaker = async_sessionmaker[AsyncSession]
