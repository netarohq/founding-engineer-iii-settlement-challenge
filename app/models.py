from datetime import datetime
from decimal import Decimal
from enum import StrEnum
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Numeric,
    String,
    Uuid,
    func,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class AccountPurpose(StrEnum):
    AVAILABLE = "AVAILABLE"
    RESERVED = "RESERVED"
    OMNIBUS = "OMNIBUS"


class SettlementStatus(StrEnum):
    RESERVED = "RESERVED"
    PAYOUT_IN_PROGRESS = "PAYOUT_IN_PROGRESS"
    PENDING_RECONCILIATION = "PENDING_RECONCILIATION"
    SUCCESS = "SUCCESS"
    FAILED = "FAILED"


class JournalEvent(StrEnum):
    OPENING = "OPENING"
    RESERVE = "RESERVE"
    CONSUME = "CONSUME"
    RELEASE = "RELEASE"


class PostingSide(StrEnum):
    DEBIT = "DEBIT"
    CREDIT = "CREDIT"


class Base(DeclarativeBase):
    pass


class Account(Base):
    __tablename__ = "accounts"
    __table_args__ = (
        CheckConstraint("balance >= 0", name="ck_account_nonnegative"),
        Index("ix_account_identity", "owner_id", "currency", "purpose", unique=True),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    owner_id: Mapped[str] = mapped_column(String(100), nullable=False)
    currency: Mapped[str] = mapped_column(String(8), nullable=False)
    purpose: Mapped[str] = mapped_column(String(20), nullable=False)
    balance: Mapped[Decimal] = mapped_column(Numeric(24, 8), nullable=False)


class Settlement(Base):
    __tablename__ = "settlements"
    __table_args__ = (
        CheckConstraint("amount_usd > 0", name="ck_settlement_positive_amount"),
        Index("ix_settlement_owner_key", "owner_id", "idempotency_key"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    owner_id: Mapped[str] = mapped_column(String(100), nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(200), nullable=False)
    request_fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
    amount_usd: Mapped[Decimal] = mapped_column(Numeric(24, 8), nullable=False)
    target_currency: Mapped[str] = mapped_column(String(8), nullable=False)
    quoted_amount: Mapped[Decimal] = mapped_column(Numeric(32, 8), nullable=False)
    route: Mapped[str] = mapped_column(String(500), nullable=False)
    provider_operation_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )


class Journal(Base):
    __tablename__ = "journals"
    __table_args__ = (
        Index(
            "uq_journal_settlement_event",
            "settlement_id",
            "event",
            unique=True,
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    settlement_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("settlements.id"), nullable=True
    )
    event: Mapped[str] = mapped_column(String(20), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class Posting(Base):
    __tablename__ = "postings"
    __table_args__ = (CheckConstraint("amount > 0", name="ck_posting_positive"),)

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    journal_id: Mapped[UUID] = mapped_column(ForeignKey("journals.id"), nullable=False)
    account_id: Mapped[UUID] = mapped_column(ForeignKey("accounts.id"), nullable=False)
    currency: Mapped[str] = mapped_column(String(8), nullable=False)
    side: Mapped[str] = mapped_column(String(8), nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(24, 8), nullable=False)


class PayoutAttempt(Base):
    __tablename__ = "payout_attempts"
    __table_args__ = (
        CheckConstraint("attempt_token > 0", name="ck_attempt_token_positive"),
    )

    settlement_id: Mapped[UUID] = mapped_column(
        ForeignKey("settlements.id"), primary_key=True
    )
    operation_id: Mapped[UUID] = mapped_column(Uuid, unique=True, nullable=False)
    state: Mapped[str] = mapped_column(String(24), nullable=False)
    attempt_token: Mapped[int] = mapped_column(nullable=False)
    lease_expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
