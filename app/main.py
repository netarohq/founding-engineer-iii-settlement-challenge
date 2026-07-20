from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated
from uuid import UUID

from fastapi import FastAPI, Header, Request, Response
from fastapi.responses import JSONResponse

from app.db import SessionFactory, check_database
from app.ledger import InsufficientFunds
from app.provider import MockProvider
from app.routing import RateBook
from app.schemas import SettlementCreate, SettlementRead
from app.service import IdempotencyConflict, SettlementNotFound, SettlementService

rates = RateBook()
provider = MockProvider()
service = SettlementService(SessionFactory, rates, provider)


@asynccontextmanager
async def lifespan(application: FastAPI) -> AsyncIterator[None]:
    await service.run_reconciliation_once()
    yield


app = FastAPI(title="Netaro Atomic Settlement Interview", lifespan=lifespan)


@app.exception_handler(IdempotencyConflict)
async def idempotency_conflict_handler(
    request: Request, error: IdempotencyConflict
) -> JSONResponse:
    return JSONResponse(status_code=409, content={"detail": "idempotency conflict"})


@app.exception_handler(InsufficientFunds)
async def insufficient_funds_handler(
    request: Request, error: InsufficientFunds
) -> JSONResponse:
    return JSONResponse(status_code=409, content={"detail": "insufficient funds"})


@app.exception_handler(SettlementNotFound)
async def settlement_not_found_handler(
    request: Request, error: SettlementNotFound
) -> JSONResponse:
    return JSONResponse(status_code=404, content={"detail": "settlement not found"})


@app.get("/health")
async def health() -> dict[str, str]:
    await check_database()
    return {"status": "ok"}


@app.post("/settlements", response_model=SettlementRead)
async def create_settlement(
    command: SettlementCreate,
    response: Response,
    idempotency_key: Annotated[str, Header(alias="Idempotency-Key")],
    owner_id: Annotated[str, Header(alias="X-Owner-ID")],
) -> SettlementRead:
    result = await service.create(owner_id, idempotency_key, command)
    if result.status == "PENDING_RECONCILIATION":
        response.status_code = 202
    return result


@app.get("/settlements/{settlement_id}", response_model=SettlementRead)
async def get_settlement(settlement_id: UUID) -> SettlementRead:
    return await service.get(settlement_id)


@app.post("/settlements/{settlement_id}/reconcile", response_model=SettlementRead)
async def reconcile_settlement(
    settlement_id: UUID, response: Response
) -> SettlementRead:
    result = await service.reconcile(settlement_id)
    if result.status == "PENDING_RECONCILIATION":
        response.status_code = 202
    return result
