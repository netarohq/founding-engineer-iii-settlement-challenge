import asyncio
from collections.abc import Iterable
from enum import StrEnum
from uuid import UUID


class ProviderResult(StrEnum):
    PAID = "PAID"
    UNPAID = "UNPAID"
    UNAVAILABLE = "UNAVAILABLE"


class ProviderLookup(StrEnum):
    PAID = "PAID"
    UNPAID = "UNPAID"
    PROCESSING = "PROCESSING"
    NOT_FOUND = "NOT_FOUND"
    UNAVAILABLE = "UNAVAILABLE"


class ProviderTimeout(TimeoutError):
    pass


class MockProvider:
    """Deterministic idempotent provider used by the starter and tests."""

    def __init__(
        self,
        results: Iterable[ProviderResult | Exception] | None = None,
        lookups: Iterable[ProviderLookup] | None = None,
    ) -> None:
        self._results = iter(results or (ProviderResult.PAID,))
        self._lookups = iter(lookups or (ProviderLookup.PAID,))
        self.operations: dict[UUID, ProviderResult | Exception] = {}
        self.initiate_calls: list[UUID] = []
        self.lookup_calls: list[UUID] = []
        self.block = asyncio.Event()
        self.block.set()

    async def initiate(self, operation_id: UUID) -> ProviderResult:
        self.initiate_calls.append(operation_id)
        outcome = self.operations.get(operation_id)
        if outcome is None:
            outcome = next(self._results)
            self.operations[operation_id] = outcome
        await self.block.wait()
        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    async def lookup(self, operation_id: UUID) -> ProviderLookup:
        self.lookup_calls.append(operation_id)
        return next(self._lookups)
