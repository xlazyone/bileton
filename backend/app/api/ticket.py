"""Оплата брони и проверка QR-кода контроллером."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Response
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.core.deps import get_current_user, require_role
from app.db.session import get_db
from app.models.user import User, UserRole
from app.schemas.ticket import (
    InvalidTicketResponse,
    PaymentRequest,
    PurchasedTicket,
    TicketQRResponse,
    ValidateQRRequest,
    ValidTicketResponse,
)
from app.services import ticket as ticket_service

router = APIRouter(tags=["Tickets"])

INVALID_QR_STATUS = {"expired": 400, "already_used": 409, "fake": 404}


@router.get("/tickets/mine", response_model=list[PurchasedTicket])
def list_my_tickets(
    response: Response,
    db: Annotated[Session, Depends(get_db)],
    current_user: Annotated[User, Depends(get_current_user)],
) -> list[PurchasedTicket]:
    """Вернуть историю покупок и проходов текущего пользователя."""
    response.headers["Cache-Control"] = "no-store"
    return ticket_service.list_purchases(db, current_user)


@router.get("/tickets/{ticket_id}/qr", response_model=TicketQRResponse)
def get_my_ticket_qr(
    ticket_id: uuid.UUID,
    response: Response,
    db: Annotated[Session, Depends(get_db)],
    current_user: Annotated[User, Depends(get_current_user)],
) -> TicketQRResponse:
    """Открыть действующий QR без повторной оплаты."""
    response.headers["Cache-Control"] = "no-store"
    return ticket_service.get_purchased_qr(db, current_user, ticket_id)


@router.post(
    "/bookings/{booking_id}/pay",
    response_model=TicketQRResponse,
    responses={402: {"description": "Имитация отказа оплаты"}},
)
def pay_for_booking(
    booking_id: uuid.UUID,
    db: Annotated[Session, Depends(get_db)],
    current_user: Annotated[User, Depends(get_current_user)],
    payload: PaymentRequest | None = None,
) -> TicketQRResponse:
    """Оплатить бронь и получить изображение QR-билета."""
    return ticket_service.pay_for_booking(
        db, current_user, booking_id, simulate_failure=bool(payload and payload.simulate_failure)
    )


@router.post(
    "/tickets/validate",
    response_model=ValidTicketResponse,
    responses={
        400: {"model": InvalidTicketResponse, "description": "Срок действия билета истёк"},
        404: {"model": InvalidTicketResponse, "description": "QR-код недействителен"},
        409: {"model": InvalidTicketResponse, "description": "Билет уже использован"},
    },
)
def validate_ticket(
    payload: ValidateQRRequest,
    db: Annotated[Session, Depends(get_db)],
    _controller: Annotated[User, Depends(require_role(UserRole.CONTROLLER, UserRole.ADMIN))],
) -> ValidTicketResponse | JSONResponse:
    """Проверить и погасить QR-билет при проходе."""
    result = ticket_service.validate_ticket_qr(db, payload.qr_token)
    if isinstance(result, InvalidTicketResponse):
        return JSONResponse(
            status_code=INVALID_QR_STATUS[result.reason], content=result.model_dump()
        )
    return result
