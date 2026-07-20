import hashlib
from decimal import Decimal
from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, Field, field_validator

from app.routing import SUPPORTED_TARGETS


class SettlementCreate(BaseModel):
    amount_usd: Annotated[Decimal, Field(gt=0, max_digits=24, decimal_places=8)]
    target_currency: str

    @field_validator("target_currency")
    @classmethod
    def validate_target(cls, value: str) -> str:
        if value not in SUPPORTED_TARGETS:
            raise ValueError("unsupported target currency")
        return value


def fingerprint(owner_id: str, command: SettlementCreate) -> str:
    canonical = f"{owner_id}|{command.amount_usd.normalize()}|{command.target_currency}"
    return hashlib.sha256(canonical.encode()).hexdigest()


class SettlementRead(BaseModel):
    id: UUID
    status: str
    amount_usd: Decimal
    target_currency: str
    quoted_amount: Decimal
    route: tuple[str, ...]
