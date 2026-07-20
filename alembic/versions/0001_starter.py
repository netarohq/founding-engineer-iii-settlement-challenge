"""Create intentionally incomplete interview schema."""

from alembic import op
import sqlalchemy as sa


revision = "0001_starter"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "accounts",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("owner_id", sa.String(length=100), nullable=False),
        sa.Column("currency", sa.String(length=8), nullable=False),
        sa.Column("purpose", sa.String(length=20), nullable=False),
        sa.Column("balance", sa.Numeric(24, 8), nullable=False),
        sa.CheckConstraint("balance >= 0", name="ck_account_nonnegative"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_account_identity",
        "accounts",
        ["owner_id", "currency", "purpose"],
        unique=True,
    )
    op.create_table(
        "settlements",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("owner_id", sa.String(length=100), nullable=False),
        sa.Column("idempotency_key", sa.String(length=200), nullable=False),
        sa.Column("request_fingerprint", sa.String(length=64), nullable=False),
        sa.Column("amount_usd", sa.Numeric(24, 8), nullable=False),
        sa.Column("target_currency", sa.String(length=8), nullable=False),
        sa.Column("quoted_amount", sa.Numeric(32, 8), nullable=False),
        sa.Column("route", sa.String(length=500), nullable=False),
        sa.Column("provider_operation_id", sa.Uuid(), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("amount_usd > 0", name="ck_settlement_positive_amount"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_settlement_owner_key",
        "settlements",
        ["owner_id", "idempotency_key"],
        unique=False,
    )
    op.create_table(
        "journals",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("settlement_id", sa.Uuid(), nullable=True),
        sa.Column("event", sa.String(length=20), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["settlement_id"], ["settlements.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "uq_journal_settlement_event",
        "journals",
        ["settlement_id", "event"],
        unique=True,
    )
    op.create_table(
        "postings",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("journal_id", sa.Uuid(), nullable=False),
        sa.Column("account_id", sa.Uuid(), nullable=False),
        sa.Column("currency", sa.String(length=8), nullable=False),
        sa.Column("side", sa.String(length=8), nullable=False),
        sa.Column("amount", sa.Numeric(24, 8), nullable=False),
        sa.CheckConstraint("amount > 0", name="ck_posting_positive"),
        sa.ForeignKeyConstraint(["account_id"], ["accounts.id"]),
        sa.ForeignKeyConstraint(["journal_id"], ["journals.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_table(
        "payout_attempts",
        sa.Column("settlement_id", sa.Uuid(), nullable=False),
        sa.Column("operation_id", sa.Uuid(), nullable=False),
        sa.Column("state", sa.String(length=24), nullable=False),
        sa.Column("attempt_token", sa.Integer(), nullable=False),
        sa.Column("lease_expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("attempt_token > 0", name="ck_attempt_token_positive"),
        sa.ForeignKeyConstraint(["settlement_id"], ["settlements.id"]),
        sa.PrimaryKeyConstraint("settlement_id"),
        sa.UniqueConstraint("operation_id"),
    )


def downgrade() -> None:
    op.drop_table("payout_attempts")
    op.drop_table("postings")
    op.drop_index("uq_journal_settlement_event", table_name="journals")
    op.drop_table("journals")
    op.drop_index("ix_settlement_owner_key", table_name="settlements")
    op.drop_table("settlements")
    op.drop_index("ix_account_identity", table_name="accounts")
    op.drop_table("accounts")
