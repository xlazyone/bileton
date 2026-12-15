"""Сквозные проверки API оплаты и прохода по QR."""

import base64
import io
import uuid
from datetime import UTC, datetime, timedelta

import jwt
import pytest
from PIL import Image
from sqlalchemy import select

from app.core.config import settings
from app.models.booking import Booking, BookingStatus
from app.models.ticket import Ticket, TicketStatus
from app.models.user import UserRole
from tests.conftest import bearer
from tests.test_seat_map_api import seed_hall_session

VALIDATE_URL = "/api/tickets/validate"
HISTORY_URL = "/api/tickets/mine"


@pytest.fixture
def reservation(client, db, token_for):
    movie_session, seats = seed_hall_session(db, rows=1, per_row=1)
    headers = bearer(token_for("owner@test.ru"))
    booking_data = {"session_id": str(movie_session.id), "seat_id": seats[(1, 1)].id}
    response = client.post("/api/bookings", json=booking_data, headers=headers)
    assert response.status_code == 201
    booking_id = uuid.UUID(response.json()["id"])
    return db.get(Booking, booking_id), headers, booking_data


def test_payment_retry_and_one_time_entry(client, db, token_for, reservation):
    booking, viewer, booking_data = reservation
    controller = bearer(token_for("controller@test.ru", UserRole.CONTROLLER))
    pay_url = f"/api/bookings/{booking.id}/pay"
    response = client.post(pay_url, headers=viewer)

    assert response.status_code == 200
    paid = response.json()
    assert paid["status"] == "success"
    prefix, png = paid["qr_code_base64"].split(",", maxsplit=1)
    assert prefix == "data:image/png;base64"
    with Image.open(io.BytesIO(base64.b64decode(png))) as image:
        assert image.format == "PNG"
        image.verify()

    ticket = db.get(Ticket, uuid.UUID(paid["ticket_id"]))
    assert ticket.status == TicketStatus.PAID and ticket.paid_at is not None
    db.refresh(booking)
    assert booking.status == BookingStatus.PAID and booking.expires_at is None
    claims = jwt.decode(
        ticket.qr_token, settings.jwt_secret_key, algorithms=[settings.jwt_algorithm]
    )
    assert claims["ticket_id"] == paid["ticket_id"]
    assert claims["session_id"] == booking_data["session_id"]
    assert claims["seat_id"] == booking_data["seat_id"]
    assert client.post(pay_url, headers=viewer).json() == paid

    scanned = {"qr_token": ticket.qr_token}
    assert client.post(VALIDATE_URL, json=scanned).status_code == 401
    assert client.post(VALIDATE_URL, json=scanned, headers=viewer).status_code == 403
    response = client.post(VALIDATE_URL, json=scanned, headers=controller)
    assert response.status_code == 200
    assert response.json()["status"] == "valid"
    assert response.json()["seat"] == "Ряд 1, Место 1"
    response = client.post(VALIDATE_URL, json=scanned, headers=controller)
    assert response.status_code == 409
    assert response.json() == {"status": "invalid", "reason": "already_used"}

    db.refresh(ticket)
    db.refresh(booking)
    assert ticket.status == TicketStatus.USED and ticket.used_at is not None
    assert booking.status == BookingStatus.USED
    seats = client.get(f"/api/sessions/{booking.session_id}/seats").json()["seats"]
    assert seats[0]["status"] == "occupied"
    assert client.post("/api/bookings", json=booking_data, headers=viewer).status_code == 409
    assert db.scalars(select(Ticket)).all() == [ticket]


def test_declined_payment_preserves_reservation_and_allows_retry(client, db, reservation):
    booking, headers, _ = reservation
    expiry = booking.expires_at
    url = f"/api/bookings/{booking.id}/pay"

    assert client.post(url, json={"simulate_failure": True}, headers=headers).status_code == 402
    db.refresh(booking)
    assert booking.status == BookingStatus.RESERVED and booking.expires_at == expiry
    failed = db.scalars(select(Ticket)).one()
    assert failed.status == TicketStatus.FAILED and failed.qr_token is None
    assert client.get(HISTORY_URL, headers=headers).json() == []

    response = client.post(url, headers=headers)
    assert response.status_code == 200
    assert response.json()["ticket_id"] != str(failed.id)


def test_history_and_qr_belong_to_the_viewer_and_track_admission(
    client, db, reservation, token_for
):
    booking, owner, _ = reservation
    other = bearer(token_for("other@test.ru"))
    controller = bearer(token_for("controller@test.ru", UserRole.CONTROLLER))
    paid = client.post(f"/api/bookings/{booking.id}/pay", headers=owner).json()
    qr_url = f"/api/tickets/{paid['ticket_id']}/qr"

    assert client.get(HISTORY_URL).status_code == 401
    assert client.get(qr_url).status_code == 401
    assert client.get(HISTORY_URL, headers=other).json() == []
    assert client.get(qr_url, headers=other).status_code == 404
    history = client.get(HISTORY_URL, headers=owner)
    assert history.headers["Cache-Control"] == "no-store"
    [entry] = history.json()
    assert entry["id"] == paid["ticket_id"]
    assert entry["movie_title"] == "Код доступа"
    assert entry["hall_name"] == "Зал 2"
    assert entry["seat"] == "Ряд 1, Место 1"
    assert entry["status"] == "paid" and entry["qr_available"]
    assert entry["paid_at"] and entry["used_at"] is None
    assert "qr_token" not in entry and "qr_code_base64" not in entry
    qr = client.get(qr_url, headers=owner)
    assert qr.headers["Cache-Control"] == "no-store"
    assert qr.json() == paid

    ticket = db.get(Ticket, uuid.UUID(paid["ticket_id"]))
    scan = client.post(VALIDATE_URL, json={"qr_token": ticket.qr_token}, headers=controller)
    assert scan.status_code == 200
    [visited] = client.get(HISTORY_URL, headers=owner).json()
    assert visited["status"] == "used" and visited["used_at"]
    assert not visited["qr_available"]
    assert client.get(qr_url, headers=owner).status_code == 409


def test_expired_ticket_stays_in_history_without_active_qr(client, db, reservation):
    booking, owner, _ = reservation
    paid = client.post(f"/api/bookings/{booking.id}/pay", headers=owner).json()
    ticket = db.get(Ticket, uuid.UUID(paid["ticket_id"]))
    ticket.expires_at = datetime.now(UTC) - timedelta(seconds=1)
    db.commit()

    [entry] = client.get(HISTORY_URL, headers=owner).json()
    assert entry["status"] == "expired" and not entry["qr_available"]
    assert client.get(f"/api/tickets/{ticket.id}/qr", headers=owner).status_code == 409


def test_payment_rejects_foreign_and_expired_reservations(client, db, token_for, reservation):
    booking, headers, _ = reservation
    other_user = bearer(token_for("other@test.ru"))
    url = f"/api/bookings/{booking.id}/pay"

    assert client.post(url, headers=other_user).status_code == 403
    booking.expires_at = datetime.now(UTC) - timedelta(minutes=1)
    db.commit()
    assert client.post(url, headers=headers).status_code == 400
    assert db.scalars(select(Ticket)).all() == []


def test_invalid_qr_distinguishes_expired_and_fake(client, token_for):
    headers = bearer(token_for("admin@test.ru", UserRole.ADMIN))
    claims = {"ticket_id": str(uuid.uuid4()), "session_id": str(uuid.uuid4()), "seat_id": 1}
    now = datetime.now(UTC)
    for expiry, code, reason in [
        (now - timedelta(minutes=1), 400, "expired"),
        (now + timedelta(minutes=1), 404, "fake"),
    ]:
        token = jwt.encode(
            {**claims, "exp": expiry}, settings.jwt_secret_key, algorithm=settings.jwt_algorithm
        )
        response = client.post(VALIDATE_URL, json={"qr_token": token}, headers=headers)
        assert response.status_code == code
        assert response.json() == {"status": "invalid", "reason": reason}

    response = client.post(VALIDATE_URL, json={"qr_token": "wrong"}, headers=headers)
    assert response.status_code == 404
    assert response.json() == {"status": "invalid", "reason": "fake"}
