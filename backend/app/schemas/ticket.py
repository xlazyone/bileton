"""Контракт оплаты брони и проверки билета на входе."""

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class PaymentRequest(BaseModel):
    simulate_failure: bool = False


class TicketQRResponse(BaseModel):
    status: Literal["success"] = "success"
    ticket_id: uuid.UUID
    qr_code_base64: str


class PurchasedTicket(BaseModel):
    id: uuid.UUID
    status: Literal["paid", "used", "expired"]
    movie_title: str
    hall_name: str
    seat: str
    starts_at: datetime
    paid_at: datetime | None
    used_at: datetime | None
    qr_available: bool


class ValidateQRRequest(BaseModel):
    qr_token: str = Field(max_length=4096)


class ValidTicketResponse(BaseModel):
    status: Literal["valid"] = "valid"
    seat: str
    session_time: str
    starts_at: datetime
    movie_title: str


class InvalidTicketResponse(BaseModel):
    status: Literal["invalid"] = "invalid"
    reason: Literal["expired", "already_used", "fake"]
