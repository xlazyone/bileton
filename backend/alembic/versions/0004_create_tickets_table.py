"""create tickets table

Revision ID: 0004_tickets
Revises: 0003_seats_bookings
Create Date: 2026-12-02 12:00:00

WBS 6.2: таблица tickets и связь с bookings.
Статусная модель и формат QR — docs/requirements/logic-pay-QR.md (пакет 6.1).
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0004_tickets"
down_revision: str | None = "0003_seats_bookings"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TICKET_STATUS_VALUES = ("pending", "paid", "failed", "used")


def upgrade() -> None:
    op.create_table(
        "tickets",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("booking_id", sa.Uuid(), nullable=False),
        sa.Column(
            "status",
            sa.Enum(*TICKET_STATUS_VALUES, name="ticket_status"),
            server_default="pending",
            nullable=False,
        ),
        sa.Column("qr_token", sa.Text(), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column("paid_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["booking_id"], ["bookings.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("qr_token", name="uq_tickets_qr_token"),
    )
    op.create_index(op.f("ix_tickets_booking_id"), "tickets", ["booking_id"])


def downgrade() -> None:
    op.drop_index(op.f("ix_tickets_booking_id"), table_name="tickets")
    op.drop_table("tickets")
    if op.get_bind().dialect.name == "postgresql":
        sa.Enum(name="ticket_status").drop(op.get_bind(), checkfirst=True)
