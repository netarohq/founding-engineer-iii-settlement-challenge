import asyncio
import os
from decimal import Decimal
from uuid import uuid4

import pytest_asyncio
from alembic.config import Config
from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from alembic import command
from app.models import (
    Account,
    AccountPurpose,
    Journal,
    JournalEvent,
    Posting,
    PostingSide,
)

DATABASE_URL = os.getenv(
    "DATABASE_URL", "postgresql+asyncpg://netaro:netaro@localhost:5432/netaro_test"
)
ADMIN_DATABASE_URL = os.getenv(
    "ADMIN_DATABASE_URL", "postgresql+asyncpg://netaro:netaro@localhost:5432/netaro"
)


@pytest_asyncio.fixture(scope="session")
async def session_factory():
    admin = create_async_engine(
        ADMIN_DATABASE_URL, isolation_level="AUTOCOMMIT", poolclass=NullPool
    )
    async with admin.connect() as connection:
        await connection.execute(
            text("DROP DATABASE IF EXISTS netaro_test WITH (FORCE)")
        )
        await connection.execute(text("CREATE DATABASE netaro_test"))
    await admin.dispose()

    def migrate() -> None:
        config = Config("alembic.ini")
        config.set_main_option("sqlalchemy.url", DATABASE_URL)
        command.upgrade(config, "head")

    await asyncio.to_thread(migrate)
    engine = create_async_engine(DATABASE_URL, poolclass=NullPool)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    yield factory
    await engine.dispose()

    admin = create_async_engine(
        ADMIN_DATABASE_URL, isolation_level="AUTOCOMMIT", poolclass=NullPool
    )
    async with admin.connect() as connection:
        await connection.execute(
            text("DROP DATABASE IF EXISTS netaro_test WITH (FORCE)")
        )
    await admin.dispose()


@pytest_asyncio.fixture
async def clean_database(session_factory):
    async with session_factory() as session:
        await session.execute(
            text(
                "TRUNCATE payout_attempts, postings, journals, settlements, accounts "
                "RESTART IDENTITY CASCADE"
            )
        )
        await session.commit()
    yield


@pytest_asyncio.fixture
async def seeded_accounts(clean_database, session_factory):
    async with session_factory() as session:
        async with session.begin():
            omnibus = Account(
                id=uuid4(),
                owner_id="system",
                currency="USD",
                purpose=AccountPurpose.OMNIBUS.value,
                balance=Decimal("100"),
            )
            available = Account(
                id=uuid4(),
                owner_id="customer",
                currency="USD",
                purpose=AccountPurpose.AVAILABLE.value,
                balance=Decimal("100"),
            )
            reserved = Account(
                id=uuid4(),
                owner_id="customer",
                currency="USD",
                purpose=AccountPurpose.RESERVED.value,
                balance=Decimal("0"),
            )
            session.add_all((omnibus, available, reserved))
            await session.flush()
            opening = Journal(event=JournalEvent.OPENING.value, settlement_id=None)
            session.add(opening)
            await session.flush()
            session.add_all(
                (
                    Posting(
                        journal_id=opening.id,
                        account_id=omnibus.id,
                        currency="USD",
                        side=PostingSide.DEBIT.value,
                        amount=Decimal("100"),
                    ),
                    Posting(
                        journal_id=opening.id,
                        account_id=available.id,
                        currency="USD",
                        side=PostingSide.CREDIT.value,
                        amount=Decimal("100"),
                    ),
                )
            )
