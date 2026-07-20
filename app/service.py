import asyncio
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.ledger import consume, release, reserve
from app.models import PayoutAttempt, Settlement, SettlementStatus
from app.provider import MockProvider, ProviderLookup, ProviderResult
from app.routing import RateBook
from app.schemas import SettlementCreate, SettlementRead, fingerprint


class IdempotencyConflict(Exception):
    pass


class SettlementNotFound(Exception):
    pass


class StaleAttempt(Exception):
    pass


@dataclass(frozen=True)
class Claim:
    settlement_id: UUID
    operation_id: UUID
    attempt_token: int


class SettlementService:
    def __init__(
        self,
        sessions: async_sessionmaker[AsyncSession],
        rates: RateBook,
        provider: MockProvider,
        *,
        lease_seconds: float = 5,
    ) -> None:
        self.sessions = sessions
        self.rates = rates
        self.provider = provider
        self.lease_seconds = lease_seconds

    async def create(
        self, owner_id: str, idempotency_key: str, command: SettlementCreate
    ) -> SettlementRead:
        request_hash = fingerprint(owner_id, command)

        existing = await self._find_by_key(owner_id, idempotency_key)
        if existing is not None:
            if existing.request_fingerprint != request_hash:
                raise IdempotencyConflict
            return self._read(existing)

        quote = self.rates.quote(command.target_currency)
        settlement_id = uuid4()
        settlement = Settlement(
            id=settlement_id,
            owner_id=owner_id,
            idempotency_key=idempotency_key,
            request_fingerprint=request_hash,
            amount_usd=command.amount_usd,
            target_currency=command.target_currency,
            quoted_amount=command.amount_usd * quote.aggregate_rate,
            route=">".join(quote.route),
            provider_operation_id=settlement_id,
            status=SettlementStatus.RESERVED.value,
        )
        async with self.sessions() as session:
            async with session.begin():
                session.add(settlement)
                await session.flush()
                await reserve(session, settlement)

        claim = await self._claim_reserved(settlement_id)
        if claim is None:
            return await self.get(settlement_id)

        result: ProviderResult | None
        try:
            # Correct boundary: no session/transaction is held during provider I/O.
            result = await self.provider.initiate(claim.operation_id)
        except Exception:
            result = None
        return await self._finalize(claim, result)

    async def get(self, settlement_id: UUID) -> SettlementRead:
        async with self.sessions() as session:
            settlement = await session.get(Settlement, settlement_id)
            if settlement is None:
                raise SettlementNotFound
            return self._read(settlement)

    async def reconcile(self, settlement_id: UUID) -> SettlementRead:
        claim = await self._claim_one(settlement_id)
        if claim is None:
            return await self.get(settlement_id)
        lookup = await self.provider.lookup(claim.operation_id)
        if lookup == ProviderLookup.PAID:
            result: ProviderResult | None = ProviderResult.PAID
        elif lookup == ProviderLookup.UNPAID:
            result = ProviderResult.UNPAID
        elif lookup == ProviderLookup.NOT_FOUND:
            result = await self.provider.initiate(claim.operation_id)
        else:
            result = None
        return await self._finalize(claim, result)

    async def run_reconciliation_once(self, limit: int = 50) -> int:
        claims = await self._claim_due_batch(limit)
        await asyncio.gather(*(self._reconcile_claim(claim) for claim in claims))
        return len(claims)

    async def _reconcile_claim(self, claim: Claim) -> None:
        lookup = await self.provider.lookup(claim.operation_id)
        result = {
            ProviderLookup.PAID: ProviderResult.PAID,
            ProviderLookup.UNPAID: ProviderResult.UNPAID,
        }.get(lookup)
        await self._finalize(claim, result)

    async def _find_by_key(
        self, owner_id: str, idempotency_key: str
    ) -> Settlement | None:
        async with self.sessions() as session:
            settlement: Settlement | None = await session.scalar(
                select(Settlement).where(
                    Settlement.owner_id == owner_id,
                    Settlement.idempotency_key == idempotency_key,
                )
            )
            return settlement

    async def _claim_reserved(self, settlement_id: UUID) -> Claim | None:
        async with self.sessions() as session:
            async with session.begin():
                settlement = await session.scalar(
                    select(Settlement)
                    .where(Settlement.id == settlement_id)
                    .with_for_update()
                )
                if settlement is None:
                    raise SettlementNotFound
                if settlement.status != SettlementStatus.RESERVED.value:
                    return None
                settlement.status = SettlementStatus.PAYOUT_IN_PROGRESS.value
                attempt = PayoutAttempt(
                    settlement_id=settlement.id,
                    operation_id=settlement.provider_operation_id,
                    state="SUBMITTING",
                    attempt_token=1,
                    lease_expires_at=self._deadline(),
                )
                session.add(attempt)
                return Claim(settlement.id, settlement.provider_operation_id, 1)

    async def _claim_one(self, settlement_id: UUID) -> Claim | None:
        now = datetime.now(UTC)
        async with self.sessions() as session:
            async with session.begin():
                settlement = await session.scalar(
                    select(Settlement)
                    .where(Settlement.id == settlement_id)
                    .with_for_update()
                )
                if settlement is None:
                    raise SettlementNotFound
                if settlement.status not in {
                    SettlementStatus.PAYOUT_IN_PROGRESS.value,
                    SettlementStatus.PENDING_RECONCILIATION.value,
                }:
                    return None
                attempt = await session.get(
                    PayoutAttempt, settlement_id, with_for_update=True
                )
                if attempt is None:
                    raise SettlementNotFound
                if attempt.state == "CLAIMED" and attempt.lease_expires_at > now:
                    return None
                attempt.attempt_token += 1
                attempt.state = "CLAIMED"
                attempt.lease_expires_at = self._deadline()
                return Claim(
                    settlement.id,
                    settlement.provider_operation_id,
                    attempt.attempt_token,
                )

    async def _claim_due_batch(self, limit: int) -> tuple[Claim, ...]:
        now = datetime.now(UTC)
        async with self.sessions() as session:
            async with session.begin():
                rows = (
                    await session.execute(
                        select(Settlement, PayoutAttempt)
                        .join(
                            PayoutAttempt,
                            PayoutAttempt.settlement_id == Settlement.id,
                        )
                        .where(
                            Settlement.status.in_(
                                (
                                    SettlementStatus.PAYOUT_IN_PROGRESS.value,
                                    SettlementStatus.PENDING_RECONCILIATION.value,
                                )
                            ),
                            PayoutAttempt.lease_expires_at <= now,
                            PayoutAttempt.state.in_(("SUBMITTING", "RECONCILING")),
                        )
                        .order_by(PayoutAttempt.lease_expires_at)
                        .limit(limit)
                        .with_for_update(skip_locked=True)
                    )
                ).all()
                claims: list[Claim] = []
                for settlement, attempt in rows:
                    attempt.attempt_token += 1
                    attempt.state = "CLAIMED"
                    attempt.lease_expires_at = self._deadline()
                    claims.append(
                        Claim(
                            settlement.id,
                            settlement.provider_operation_id,
                            attempt.attempt_token,
                        )
                    )
                return tuple(claims)

    async def _finalize(
        self, claim: Claim, result: ProviderResult | None
    ) -> SettlementRead:
        async with self.sessions() as session:
            async with session.begin():
                settlement = await session.scalar(
                    select(Settlement)
                    .where(Settlement.id == claim.settlement_id)
                    .with_for_update()
                )
                attempt = await session.get(
                    PayoutAttempt, claim.settlement_id, with_for_update=True
                )
                if settlement is None or attempt is None:
                    raise SettlementNotFound
                if attempt.attempt_token != claim.attempt_token:
                    raise StaleAttempt
                if settlement.status in {
                    SettlementStatus.SUCCESS.value,
                    SettlementStatus.FAILED.value,
                }:
                    return self._read(settlement)

                if result == ProviderResult.PAID:
                    await consume(session, settlement)
                    settlement.status = SettlementStatus.SUCCESS.value
                    attempt.state = "COMPLETED"
                else:
                    await release(session, settlement)
                    settlement.status = SettlementStatus.FAILED.value
                    attempt.state = "COMPLETED"
                return self._read(settlement)

    def _deadline(self) -> datetime:
        return datetime.now(UTC) + timedelta(seconds=self.lease_seconds)

    @staticmethod
    def _read(settlement: Settlement) -> SettlementRead:
        return SettlementRead(
            id=settlement.id,
            status=settlement.status,
            amount_usd=settlement.amount_usd,
            target_currency=settlement.target_currency,
            quoted_amount=settlement.quoted_amount,
            route=tuple(settlement.route.split(">")),
        )


def money(value: str) -> Decimal:
    return Decimal(value)
