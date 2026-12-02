"""WBS 6.2: структура таблицы tickets и её связь с bookings.

Статусная модель билета и формат QR — docs/requirements/logic-pay-QR.md (пакет 6.1).
API оплаты и генерация QR — пакет 6.3, здесь их нет.
"""

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy.exc import IntegrityError, OperationalError

from app.models import (
    Booking,
    BookingStatus,
    Hall,
    Movie,
    Seat,
    Session,
    Ticket,
    TicketStatus,
    User,
)


def make_user(email: str = "viewer@example.com") -> User:
    return User(email=email, password_hash="hash")


def make_movie(title: str = "Интерстеллар") -> Movie:
    return Movie(
        title=title,
        genres=["фантастика"],
        duration_minutes=169,
        age_rating="12+",
    )


def make_hall(name: str = "Зал 1", rows: int = 2, per_row: int = 3) -> Hall:
    return Hall(name=name, rows_count=rows, seats_per_row=per_row)


def make_seat(hall: Hall, row: int = 1, number: int = 1) -> Seat:
    return Seat(hall=hall, row_number=row, seat_number=number)


def make_session(movie: Movie, hall: Hall) -> Session:
    return Session(
        movie=movie,
        hall=hall,
        starts_at=datetime.now(UTC) + timedelta(days=1),
        price=450,
    )


def make_booking(
    session: Session,
    seat: Seat,
    user: User,
    status: BookingStatus = BookingStatus.RESERVED,
    expires_in: timedelta | None = timedelta(minutes=15),
) -> Booking:
    return Booking(
        session=session,
        seat=seat,
        user=user,
        status=status,
        expires_at=None if expires_in is None else datetime.now(UTC) + expires_in,
    )


def seed_booking(db) -> Booking:
    """Создаёт минимальный граф «фильм → зал → место → сеанс → бронь»."""
    hall = make_hall()
    movie = make_movie()
    user = make_user()
    seat = make_seat(hall)
    screening = make_session(movie, hall)
    booking = make_booking(screening, seat, user)
    db.add_all([hall, movie, user, booking])
    db.commit()
    return booking


# --- структура таблицы ------------------------------------------------------


def test_tickets_table_has_required_columns() -> None:
    columns = set(Ticket.__table__.columns.keys())
    assert {
        "id",
        "booking_id",
        "status",
        "qr_token",
        "expires_at",
        "created_at",
        "paid_at",
        "used_at",
    } <= columns


def test_ticket_status_values() -> None:
    assert [status.value for status in TicketStatus] == [
        "pending",
        "paid",
        "failed",
        "used",
    ]


def test_ticket_defaults_to_pending_and_links_booking(session_factory) -> None:
    with session_factory() as db:
        booking = seed_booking(db)
        ticket = Ticket(booking_id=booking.id)
        db.add(ticket)
        db.commit()

        assert ticket.status is TicketStatus.PENDING
        assert ticket.booking_id == booking.id
        assert ticket.qr_token is None
        assert ticket.created_at is not None
        assert ticket.paid_at is None
        assert ticket.used_at is None


# --- связь с бронью ---------------------------------------------------------


def test_booking_tickets_relationship(session_factory) -> None:
    with session_factory() as db:
        booking = seed_booking(db)
        paid = Ticket(booking_id=booking.id, status=TicketStatus.PAID, qr_token="jwt.paid")
        failed = Ticket(booking_id=booking.id, status=TicketStatus.FAILED)
        db.add_all([paid, failed])
        db.commit()

        db.expire_all()
        stored = db.get(Booking, booking.id)
        assert {ticket.id for ticket in stored.tickets} == {paid.id, failed.id}


def test_retry_creates_second_ticket_for_same_booking(session_factory) -> None:
    """Сценарий B: после сбоя оплаты создаётся новый pending-билет."""
    with session_factory() as db:
        booking = seed_booking(db)
        db.add_all(
            [
                Ticket(booking_id=booking.id, status=TicketStatus.FAILED),
                Ticket(booking_id=booking.id, status=TicketStatus.PENDING),
            ]
        )
        db.commit()

        assert db.query(Ticket).filter(Ticket.booking_id == booking.id).count() == 2


def test_qr_token_is_unique(session_factory) -> None:
    with session_factory() as db:
        hall_1, hall_2 = make_hall("Зал 1"), make_hall("Зал 2")
        movie_1, movie_2 = make_movie("Интерстеллар"), make_movie("Дюна")
        user_1, user_2 = make_user("first@example.com"), make_user("second@example.com")
        first = make_booking(
            make_session(movie_1, hall_1), make_seat(hall_1), user_1
        )
        second = make_booking(
            make_session(movie_2, hall_2), make_seat(hall_2), user_2
        )
        db.add_all([hall_1, hall_2, movie_1, movie_2, user_1, user_2, first, second])
        db.commit()

        db.add_all(
            [
                Ticket(booking_id=first.id, status=TicketStatus.PAID, qr_token="same.jwt"),
                Ticket(booking_id=second.id, status=TicketStatus.PAID, qr_token="same.jwt"),
            ]
        )
        with pytest.raises(IntegrityError):
            db.commit()


# --- ограничения целостности ------------------------------------------------


def test_ticket_requires_existing_booking(session_factory) -> None:
    with session_factory() as db:
        # SQLite сообщает об этом при INSERT (OperationalError),
        # на PostgreSQL это IntegrityError.
        db.add(Ticket(booking_id=uuid.uuid4()))
        with pytest.raises((IntegrityError, OperationalError)):
            db.commit()


def test_deleting_booking_cascades_to_tickets(session_factory) -> None:
    with session_factory() as db:
        booking = seed_booking(db)
        db.add(Ticket(booking_id=booking.id))
        db.commit()

        # Удаление через SQL: ORM-каскад здесь не участвует,
        # работает именно ON DELETE CASCADE из схемы БД.
        db.execute(Booking.__table__.delete().where(Booking.id == booking.id))
        db.commit()

        assert db.query(Ticket).count() == 0
