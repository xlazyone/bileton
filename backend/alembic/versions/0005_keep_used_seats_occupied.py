"""Keep sold seats occupied after ticket validation."""

import sqlalchemy as sa
from alembic import op

revision = "0005_used_seats"
down_revision = "0004_tickets"
branch_labels = None
depends_on = None


def _replace_index(predicate: str) -> None:
    op.drop_index("uq_bookings_active_seat", table_name="bookings")
    op.create_index(
        "uq_bookings_active_seat",
        "bookings",
        ["session_id", "seat_id"],
        unique=True,
        postgresql_where=sa.text(predicate),
        sqlite_where=sa.text(predicate),
    )


def upgrade() -> None:
    _replace_index("status IN ('reserved', 'paid', 'used')")


def downgrade() -> None:
    _replace_index("status IN ('reserved', 'paid')")
