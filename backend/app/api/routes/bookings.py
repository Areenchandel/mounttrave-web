from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Response

from app import demo
from app.api.deps import DB, CurrentUser
from app.messaging import MessageQueue, get_queue
from app.schemas import BookingCreate, BookingOut, BookingPage
from app.services import bookings as svc

router = APIRouter(prefix="/bookings", tags=["bookings"])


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
    user: CurrentUser,
    queue: Annotated[MessageQueue, Depends(get_queue)],
    idempotency_key: Annotated[str, Header(alias="Idempotency-Key", min_length=8, max_length=255)],
):
    """Needs a login. The booking joins the user's history."""
    if user.is_demo:
        body = body.model_copy(update=demo.CONTACT)   # everyone who tries the demo sees these bookings
    try:
        result = svc.create_booking(db, queue, body, idempotency_key, user.id)
    except svc.BookingError as e:
        _raise(e)
    if result.replayed:
        response.status_code = 200
        response.headers["Idempotent-Replayed"] = "true"
    response.headers["Location"] = f"bookings/{result.booking.id}"
    out = svc.to_out(result.booking)
    if user.is_demo:
        svc.free_old_demo_bookings(db, user)
    return out


@router.get("", response_model=BookingPage)
def my_bookings(db: DB, user: CurrentUser, response: Response,
                limit: Annotated[int, Query(ge=1, le=100)] = 20, offset: Annotated[int, Query(ge=0, le=10_000)] = 0):
    """The signed-in user's own bookings, newest first."""
    response.headers["Cache-Control"] = "no-store"
    return svc.list_bookings(db, user.id, limit, offset)


@router.get("/{booking_id}", response_model=BookingOut)
def get_booking(booking_id: str, db: DB, user: CurrentUser, response: Response):
    b = svc.get_booking(db, booking_id, user)
    if b is None:
        raise HTTPException(404, "Booking not found")
    response.headers["Cache-Control"] = "no-store"
    return svc.to_out(b)


@router.post("/{booking_id}/cancel", response_model=BookingOut)
def cancel_booking(booking_id: str, db: DB, user: CurrentUser):
    """Releases the seats. For the owner or an admin."""
    try:
        return svc.to_out(svc.cancel_booking(db, booking_id, user))
    except svc.BookingError as e:
        _raise(e)
