"""
WBS 6.2 | Role: [PM / Backend]
Модель электронного билета и его связь с бронью.

Статусная модель и формат QR — docs/requirements/logic-pay-QR.md (пакет 6.1):
* pending — билет создан при инициации оплаты и ждёт ответа шлюза;
* paid — оплачен, QR-код выпущен (qr_token), проход разрешён;
* failed — оплата отклонена; повторная попытка создаёт новый pending-билет;
* used — погашен контроллером при проходе (повторный проход запрещён).

Сеанс и место в tickets не дублируются: они однозначно определяются через
booking_id (booking.session_id / booking.seat_id) и попадают в payload QR.
"""
import enum
import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, Enum, ForeignKey, Text, UniqueConstraint, Uuid, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:  # pragma: no cover
    from app.models.booking import Booking


class TicketStatus(enum.StrEnum):
    """Статусы билета (см. docs/requirements/logic-pay-QR.md, раздел 2)."""

    PENDING = "pending"  # создан при инициации оплаты
    PAID = "paid"  # оплачен, QR выпущен
    FAILED = "failed"  # оплата отклонена
    USED = "used"  # погашен при проходе


class Ticket(Base):
    __tablename__ = "tickets"
    __table_args__ = (
        # Подписанный JWT из QR-кода уникален: по нему контроллер находит билет
        UniqueConstraint("qr_token", name="uq_tickets_qr_token"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    # Билет живёт ровно столько же, сколько его бронь: удаление брони
    # каскадно удаляет и связанные попытки оплаты.
    booking_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("bookings.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    status: Mapped[TicketStatus] = mapped_column(
        Enum(
            TicketStatus,
            name="ticket_status",
            values_callable=lambda items: [item.value for item in items],
        ),
        nullable=False,
        default=TicketStatus.PENDING,
        server_default=TicketStatus.PENDING.value,
    )
    # Строка JWT, которая кодируется в QR (payload: ticket_id, session_id,
    # seat_id, exp). NULL, пока билет не оплачен.
    qr_token: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Срок действия QR (claim exp); как правило — начало сеанса.
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
    paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    booking: Mapped["Booking"] = relationship(back_populates="tickets")
