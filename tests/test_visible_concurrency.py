import asyncio
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import uuid4

from sqlalchemy import func, select

from app.ledger import InsufficientFunds, reserve
from app.models import (
    Account,
    AccountPurpose,
    Journal,
    JournalEvent,
    PayoutAttempt,
    Settlement,
    SettlementStatus,
)
from app.provider import MockProvider, ProviderLookup
from app.routing import RateBook
from app.service import SettlementService


def settlement(key: str, amount: Decimal) -> Settlement:
    settlement_id = uuid4()
    return Settlement(
        id=settlement_id,
        owner_id="customer",
        idempotency_key=key,
        request_fingerprint=f"fingerprint-{key}",
        amount_usd=amount,
        target_currency="PHP",
        quoted_amount=amount * Decimal("55.1"),
        route="USD>USDC>PHP",
        provider_operation_id=settlement_id,
        status=SettlementStatus.RESERVED.value,
    )


async def test_concurrent_reservations_cannot_overspend(
    seeded_accounts, session_factory
) -> None:
    async def reserve_once(index: int):
        async with session_factory() as session:
            candidate = settlement(f"spend-{index}", Decimal("20"))
            try:
                async with session.begin():
                    session.add(candidate)
                    await session.flush()
                    await reserve(session, candidate)
                return "reserved"
            except InsufficientFunds:
                return "rejected"

    results = await asyncio.gather(*(reserve_once(index) for index in range(10)))

    assert results.count("reserved") == 5
    assert results.count("rejected") == 5
    async with session_factory() as session:
        available = await session.scalar(
            select(Account.balance).where(
                Account.owner_id == "customer",
                Account.purpose == AccountPurpose.AVAILABLE.value,
            )
        )
        reserved = await session.scalar(
            select(Account.balance).where(
                Account.owner_id == "customer",
                Account.purpose == AccountPurpose.RESERVED.value,
            )
        )
        reserve_journals = await session.scalar(
            select(func.count())
            .select_from(Journal)
            .where(Journal.event == JournalEvent.RESERVE.value)
        )
    assert available == Decimal("0")
    assert reserved == Decimal("100")
    assert reserve_journals == 5


async def test_expired_claim_is_recovered_automatically(
    seeded_accounts, session_factory
) -> None:
    candidate = settlement("expired-claim", Decimal("20"))
    async with session_factory() as session:
        async with session.begin():
            session.add(candidate)
            await session.flush()
            await reserve(session, candidate)
            candidate.status = SettlementStatus.PENDING_RECONCILIATION.value
            session.add(
                PayoutAttempt(
                    settlement_id=candidate.id,
                    operation_id=candidate.provider_operation_id,
                    state="CLAIMED",
                    attempt_token=4,
                    lease_expires_at=datetime.now(UTC) - timedelta(seconds=1),
                )
            )

    provider = MockProvider(lookups=(ProviderLookup.PAID,))
    service = SettlementService(session_factory, RateBook(), provider)

    claimed = await service.run_reconciliation_once()

    assert claimed == 1
    assert (await service.get(candidate.id)).status == SettlementStatus.SUCCESS.value
    assert provider.lookup_calls == [candidate.id]
