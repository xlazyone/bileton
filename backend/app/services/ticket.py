"""Имитация оплаты, выпуск QR-билета и одноразовый проход."""

import base64
import io
import uuid
from datetime import UTC, datetime

import jwt
import qrcode
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.time import as_utc
from app.models.booking import Booking, BookingStatus
from app.models.ticket import Ticket, TicketStatus
from app.models.user import User
from app.schemas.ticket import InvalidTicketResponse, TicketQRResponse, ValidTicketResponse


def _ticket_qr(ticket: Ticket) -> TicketQRResponse:
    image = qrcode.make(ticket.qr_token)
    with io.BytesIO() as buffer:
        image.save(buffer, format="PNG")
        encoded = base64.b64encode(buffer.getvalue()).decode("ascii")
    return TicketQRResponse(ticket_id=ticket.id, qr_code_base64=f"data:image/png;base64,{encoded}")


def pay_for_booking(
    db: Session, user: User, booking_id: uuid.UUID, *, simulate_failure: bool
) -> TicketQRResponse:
    booking = db.scalar(select(Booking).where(Booking.id == booking_id).with_for_update())
    if booking is None:
        raise HTTPException(status_code=404, detail="Бронь не найдена")
    if booking.user_id != user.id:
        raise HTTPException(status_code=403, detail="Это не ваша бронь")

    if booking.status in (BookingStatus.PAID, BookingStatus.USED):
        ticket = db.scalar(
            select(Ticket).where(
                Ticket.booking_id == booking.id,
                Ticket.status.in_((TicketStatus.PAID, TicketStatus.USED)),
                Ticket.qr_token.is_not(None),
            )
        )
        if ticket is None:
            raise HTTPException(status_code=409, detail="У оплаченной брони нет QR-билета")
        return _ticket_qr(ticket)

    if booking.status != BookingStatus.RESERVED:
        raise HTTPException(status_code=400, detail="Бронь неактивна")
    starts_at = as_utc(booking.session.starts_at)
    now = datetime.now(UTC)
    if booking.expires_at is not None and as_utc(booking.expires_at) <= now:
        raise HTTPException(status_code=400, detail="Срок брони истёк")
    if int(starts_at.timestamp()) <= now.timestamp():
        raise HTTPException(status_code=400, detail="Сеанс уже начался")

    ticket = Ticket(booking_id=booking.id, status=TicketStatus.PENDING)
    db.add(ticket)
    db.flush()
    if simulate_failure:
        ticket.status = TicketStatus.FAILED
        db.commit()
        raise HTTPException(status_code=402, detail="Симуляция отказа оплаты")

    ticket.qr_token = jwt.encode(
        {
            "ticket_id": str(ticket.id),
            "session_id": str(booking.session_id),
            "seat_id": booking.seat_id,
            "exp": starts_at,
        },
        settings.jwt_secret_key,
        algorithm=settings.jwt_algorithm,
    )
    ticket.status = TicketStatus.PAID
    ticket.paid_at = now
    ticket.expires_at = starts_at
    booking.status = BookingStatus.PAID
    booking.expires_at = None

    response = _ticket_qr(ticket)
    db.commit()
    return response


def validate_ticket_qr(db: Session, qr_token: str) -> ValidTicketResponse | InvalidTicketResponse:
    try:
        jwt.decode(
            qr_token,
            settings.jwt_secret_key,
            algorithms=[settings.jwt_algorithm],
            options={"require": ["ticket_id", "session_id", "seat_id", "exp"]},
        )
    except jwt.ExpiredSignatureError:
        return InvalidTicketResponse(reason="expired")
    except jwt.InvalidTokenError:
        return InvalidTicketResponse(reason="fake")

    ticket = db.scalar(select(Ticket).where(Ticket.qr_token == qr_token).with_for_update())
    if ticket is None:
        return InvalidTicketResponse(reason="fake")

    now = datetime.now(UTC)
    if (
        ticket.expires_at is not None
        and int(as_utc(ticket.expires_at).timestamp()) <= now.timestamp()
    ):
        return InvalidTicketResponse(reason="expired")
    if ticket.status == TicketStatus.USED:
        return InvalidTicketResponse(reason="already_used")
    if ticket.status != TicketStatus.PAID or ticket.booking.status != BookingStatus.PAID:
        return InvalidTicketResponse(reason="fake")

    booking = ticket.booking
    seat = booking.seat
    starts_at = as_utc(booking.session.starts_at)
    response = ValidTicketResponse(
        seat=f"Ряд {seat.row_number}, Место {seat.seat_number}",
        session_time=starts_at.strftime("%H:%M"),
        starts_at=starts_at,
        movie_title=booking.session.movie.title,
    )
    ticket.status = TicketStatus.USED
    ticket.used_at = now
    booking.status = BookingStatus.USED
    db.commit()
    return response
