import asyncio
import os
from decimal import Decimal

from sqlalchemy import func, select

from app.db import SessionFactory
from app.models import (
    Account,
    AccountPurpose,
    Journal,
    JournalEvent,
    Posting,
    PostingSide,
)


async def seed(owner_id: str, amount: Decimal) -> None:
    async with SessionFactory() as session:
        async with session.begin():
            count = await session.scalar(select(func.count()).select_from(Account))
            if count:
                return
            omnibus = Account(
                owner_id="system",
                currency="USD",
                purpose=AccountPurpose.OMNIBUS.value,
                balance=amount,
            )
            available = Account(
                owner_id=owner_id,
                currency="USD",
                purpose=AccountPurpose.AVAILABLE.value,
                balance=amount,
            )
            reserved = Account(
                owner_id=owner_id,
                currency="USD",
                purpose=AccountPurpose.RESERVED.value,
                balance=Decimal("0"),
            )
            session.add_all((omnibus, available, reserved))
            await session.flush()
            opening = Journal(settlement_id=None, event=JournalEvent.OPENING.value)
            session.add(opening)
            await session.flush()
            session.add_all(
                (
                    Posting(
                        journal_id=opening.id,
                        account_id=omnibus.id,
                        currency="USD",
                        side=PostingSide.DEBIT.value,
                        amount=amount,
                    ),
                    Posting(
                        journal_id=opening.id,
                        account_id=available.id,
                        currency="USD",
                        side=PostingSide.CREDIT.value,
                        amount=amount,
                    ),
                )
            )


async def main() -> None:
    await seed(
        os.getenv("DEMO_OWNER_ID", "demo-customer"),
        Decimal(os.getenv("DEMO_BALANCE_USD", "100000.00")),
    )


if __name__ == "__main__":
    asyncio.run(main())
