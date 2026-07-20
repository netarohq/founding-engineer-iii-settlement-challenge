import asyncio
from decimal import Decimal

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import (
    Account,
    AccountPurpose,
    Journal,
    JournalEvent,
    Posting,
    PostingSide,
    Settlement,
)


class InsufficientFunds(Exception):
    pass


async def _accounts(
    session: AsyncSession, keys: tuple[tuple[str, str], ...]
) -> dict[tuple[str, str], Account]:
    """Load accounts used by an entry.

    This starter implementation is intentionally incomplete for concurrent writes.
    """
    conditions = [
        (Account.owner_id == owner_id) & (Account.purpose == purpose)
        for owner_id, purpose in keys
    ]
    rows = (
        await session.scalars(
            select(Account)
            .where(Account.currency == "USD", or_(*conditions))
            .order_by(Account.id)
        )
    ).all()
    result = {(row.owner_id, row.purpose): row for row in rows}
    if set(result) != set(keys):
        raise LookupError("required ledger account is missing")
    return result


async def _post(
    session: AsyncSession,
    settlement: Settlement,
    event: JournalEvent,
    debit_key: tuple[str, str],
    credit_key: tuple[str, str],
) -> None:
    accounts = await _accounts(session, (debit_key, credit_key))
    debit = accounts[debit_key]
    credit = accounts[credit_key]
    amount = settlement.amount_usd
    if debit.balance < amount:
        raise InsufficientFunds

    await asyncio.sleep(0.05)

    journal = Journal(settlement_id=settlement.id, event=event.value)
    session.add(journal)
    await session.flush()
    session.add_all(
        [
            Posting(
                journal_id=journal.id,
                account_id=debit.id,
                currency="USD",
                side=PostingSide.DEBIT.value,
                amount=amount,
            ),
            Posting(
                journal_id=journal.id,
                account_id=credit.id,
                currency="USD",
                side=PostingSide.CREDIT.value,
                amount=amount,
            ),
        ]
    )
    debit.balance -= amount
    credit.balance += amount


async def reserve(session: AsyncSession, settlement: Settlement) -> None:
    await _post(
        session,
        settlement,
        JournalEvent.RESERVE,
        (settlement.owner_id, AccountPurpose.AVAILABLE.value),
        (settlement.owner_id, AccountPurpose.RESERVED.value),
    )


async def consume(session: AsyncSession, settlement: Settlement) -> None:
    await _post(
        session,
        settlement,
        JournalEvent.CONSUME,
        (settlement.owner_id, AccountPurpose.RESERVED.value),
        ("system", AccountPurpose.OMNIBUS.value),
    )


async def release(session: AsyncSession, settlement: Settlement) -> None:
    await _post(
        session,
        settlement,
        JournalEvent.RELEASE,
        (settlement.owner_id, AccountPurpose.RESERVED.value),
        (settlement.owner_id, AccountPurpose.AVAILABLE.value),
    )


def balanced(postings: list[Posting]) -> bool:
    totals: dict[str, dict[str, Decimal]] = {}
    for posting in postings:
        currency = totals.setdefault(
            posting.currency,
            {
                PostingSide.DEBIT.value: Decimal("0"),
                PostingSide.CREDIT.value: Decimal("0"),
            },
        )
        currency[posting.side] += posting.amount
    return all(
        sides[PostingSide.DEBIT.value] == sides[PostingSide.CREDIT.value]
        for sides in totals.values()
    )
