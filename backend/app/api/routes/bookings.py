from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException, Response
from sqlalchemy.orm import Session

from app.db import get_db
from app.messaging import MessageQueue, get_queue
from app.schemas import BookingCancel, BookingCreate, BookingOut
from app.services import bookings as svc

router = APIRouter(prefix="/bookings", tags=["bookings"])
DB = Annotated[Session, Depends(get_db)]


def _raise(e: svc.BookingError):
    raise HTTPException(e.status, e.detail)


@router.post("", response_model=BookingOut, status_code=201,
             responses={200: {"description": "Replay of an earlier request with the same Idempotency-Key"},
                        409: {"description": "Not enough seats left"},
                        422: {"description": "Invalid body, or Idempotency-Key reused with a different body"}})
def create_booking(
    body: BookingCreate,
    response: Response,
    db: DB,
    queue: Annotated[MessageQueue, Depends(get_queue)],
    idempotency_key: Annotated[str, Header(alias="Idempotency-Key", min_length=8, max_length=255)],
):
    try:
        result = svc.create_booking(db, queue, body, idempotency_key)
    except svc.BookingError as e:
        _raise(e)
    if result.replayed:
        response.status_code = 200
        response.headers["Idempotent-Replayed"] = "true"
    response.headers["Location"] = f"bookings/{result.booking.id}"
    return svc.to_out(result.booking)


@router.get("/{booking_id}", response_model=BookingOut)
def get_booking(booking_id: str, db: DB, response: Response):
    b = svc.get_booking(db, booking_id)
    if b is None:
        raise HTTPException(404, "Booking not found")
    response.headers["Cache-Control"] = "no-store"
    return svc.to_out(b)


@router.post("/{booking_id}/cancel", response_model=BookingOut)
def cancel_booking(booking_id: str, body: BookingCancel, db: DB):
    """Releases the seats. The lead guest's email stands in for auth until accounts are added."""
    try:
        return svc.to_out(svc.cancel_booking(db, booking_id, body.email))
    except svc.BookingError as e:
        _raise(e)
