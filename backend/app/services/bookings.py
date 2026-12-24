"""Booking writes. Concurrency rules:

* Seats: the departure row is locked with SELECT ... FOR UPDATE before seats_left is checked and
  decremented, so two buyers can never take the last seat. A CHECK constraint backs this up.
* Idempotency: the Idempotency-Key row is inserted in the same transaction as the booking. A retry
  with the same key and body returns the original booking (200); a different body is rejected (422).
  Two concurrent requests with one key serialise on the departure lock, and the primary key on
  idempotency_keys is the final guard.
* Events: with a transactional queue (postgres) the event is written in the same transaction;
  otherwise it is published right after commit and the worker's reconciler covers a lost publish.
* Accounts: booking needs a login, and only the owner or an admin can see or cancel a booking. Bookings made
  before accounts existed have no owner, so only admins see those. The shared demo accounts: app/demo.py.
* Live updates: published after the commit (app/live.py), so nobody is told about a change that didn't happen.
* Cache: cleared right after the commit whenever seats change. It is never read here.
"""
import hashlib
import json
import logging
import secrets
import uuid
from dataclasses import dataclass
from datetime import date, datetime, timezone

from sqlalchemy import Select, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload, lazyload, load_only

from app import demo
from app.cache import clear_catalog
from app.config import get_settings
from app.live import booking_changed, seats_changed
from app.messaging import BOOKING_CREATED, MessageQueue
from app.models import Addon, Booking, Departure, IdempotencyKey, Journey, User
from app.schemas import BookingCreate

log = logging.getLogger(__name__)
_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # no 0/O/1/I


class BookingError(Exception):
    def __init__(self, status: int, detail: str) -> None:
        super().__init__(detail)
        self.status, self.detail = status, detail


@dataclass
class CreateResult:
    booking: Booking
    replayed: bool


def new_booking_id() -> str:
    return "MT-" + "".join(secrets.choice(_ALPHABET) for _ in range(8))


def request_hash(body: BookingCreate, user_id: uuid.UUID) -> str:
    data = body.model_dump(mode="json")
    if not data["addons"]:
        del data["addons"]  # same hash as before add-ons existed, so retries survive the deploy
    data["user_id"] = str(user_id)  # another account reusing the key is refused, not shown this booking
    return hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()


def price(unit_price: int, guests: int, tax_rate_bp: int, addons_total: int = 0) -> tuple[int, int, int]:
    subtotal = unit_price * guests + addons_total
    tax = (subtotal * tax_rate_bp + 5000) // 10000  # round half up, same as Math.round in the UI
    return subtotal, tax, subtotal + tax


def price_addons(db: Session, slugs: list[str], guests: int, days: int) -> list[dict]:
    """Add-on lines priced from the database. The browser only sends slugs, never amounts."""
    if not slugs:
        return []
    found = {a.slug: a for a in db.scalars(select(Addon).where(Addon.slug.in_(slugs)))}
    if missing := [s for s in slugs if s not in found]:
        raise BookingError(422, f"Unknown add-on: {', '.join(missing)}")
    return [{"slug": a.slug, "name": a.name, "amount": a.price * guests * (days if a.unit == "guest_day" else 1)}
            for a in sorted(found.values(), key=lambda a: a.position)]


def to_out(b: Booking) -> dict:
    return {
        "id": b.id, "journey_slug": b.journey_slug, "journey_name": b.journey.name, "departure_id": b.departure_id,
        "departure_date": b.departure.date, "guests": b.guests, "lead_name": b.lead_name, "email": b.email,
        "phone": b.phone, "addons": b.addons, "subtotal": b.subtotal, "tax": b.tax, "total": b.total, "currency": b.currency,
        "status": b.status, "created_at": b.created_at, "confirmed_at": b.confirmed_at,
    }


def _replay(db: Session, key: str, req_hash: str) -> Booking | None:
    row = db.get(IdempotencyKey, key)
    if row is None:
        return None
    if row.request_hash != req_hash:
        raise BookingError(422, "Idempotency-Key was already used with a different request body")
    return db.get(Booking, row.booking_id)


def create_booking(db: Session, queue: MessageQueue, body: BookingCreate, key: str,
                   user_id: uuid.UUID) -> CreateResult:
    req_hash = request_hash(body, user_id)
    if (existing := _replay(db, key, req_hash)) is not None:
        return CreateResult(existing, replayed=True)

    settings = get_settings()
    try:
        dep = db.scalars(
            select(Departure)
            .where(Departure.id == body.departure_id, Departure.journey_slug == body.journey_slug)
            .with_for_update()
        ).one_or_none()
        if dep is None:
            raise BookingError(404, "Departure not found")
        if dep.date < date.today():
            raise BookingError(409, "This departure has already left")

        # A concurrent request with the same key may have committed while we waited for the lock.
        if (existing := _replay(db, key, req_hash)) is not None:
            db.rollback()
            return CreateResult(existing, replayed=True)

        if dep.seats_left < body.guests:
            left = dep.seats_left
            raise BookingError(409, f"Only {left} seat{'s' if left != 1 else ''} left on this departure"
                               if left else "This departure is sold out")

        dep.seats_left -= body.guests
        dep.seats_version += 1
        addons = price_addons(db, body.addons, body.guests, dep.journey.days)
        subtotal, tax, total = price(dep.journey.price, body.guests, settings.tax_rate_bp,
                                     sum(a["amount"] for a in addons))
        booking = Booking(
            id=new_booking_id(), user_id=user_id, journey_slug=body.journey_slug, departure_id=dep.id, guests=body.guests,
            lead_name=body.lead_name, email=body.email, phone=body.phone, addons=addons,
            subtotal=subtotal, tax=tax, total=total, currency=dep.journey.currency, status="PENDING",
        )
        db.add(booking)
        db.flush()
        db.add(IdempotencyKey(key=key, request_hash=req_hash, booking_id=booking.id))
        if queue.transactional:
            queue.publish(BOOKING_CREATED, {"booking_id": booking.id}, session=db)
        db.commit()
    except BookingError:
        db.rollback()
        raise
    except IntegrityError:
        db.rollback()
        if (existing := _replay(db, key, req_hash)) is not None:
            return CreateResult(existing, replayed=True)
        raise

    clear_catalog()
    seats_changed(dep)
    if not queue.transactional:
        try:
            queue.publish(BOOKING_CREATED, {"booking_id": booking.id})
        except Exception:  # the reconciler re-publishes stale PENDING bookings
            log.exception("publish failed; booking %s will be picked up by the reconciler", booking.id)

    db.refresh(booking)
    log.info("booking created", extra={"booking_id": booking.id, "guests": body.guests, "departure": dep.id})
    return CreateResult(booking, replayed=False)


def _lock_booking(booking_id: str):
    # Lock only the booking row; skip the eager joins (FOR UPDATE can't cover an outer join).
    return select(Booking).options(lazyload("*")).where(Booking.id == booking_id).with_for_update()


def _may_manage(booking: Booking, user: User) -> bool:
    return booking.user_id == user.id or (user.role == "ADMIN" and not user.is_demo)


def get_booking(db: Session, booking_id: str, user: User) -> Booking | None:
    """None as well when the booking is someone else's."""
    booking = db.get(Booking, booking_id)
    return booking if booking and _may_manage(booking, user) else None


def history_statement(user_id: uuid.UUID, limit: int, offset: int) -> Select[tuple[Booking]]:
    return (select(Booking).where(Booking.user_id == user_id)
            .options(joinedload(Booking.journey).options(load_only(Journey.name), lazyload("*")),
                     joinedload(Booking.departure))
            .order_by(Booking.created_at.desc(), Booking.id).limit(limit).offset(offset))


def list_bookings(db: Session, user_id: uuid.UUID, limit: int, offset: int) -> dict:
    total = db.scalar(select(func.count()).select_from(Booking).where(Booking.user_id == user_id))
    return {"items": [to_out(b) for b in db.scalars(history_statement(user_id, limit, offset))], "total": total}


def cancel_booking(db: Session, booking_id: str, user: User) -> Booking:
    booking = db.scalars(_lock_booking(booking_id)).one_or_none()
    if booking is None or not _may_manage(booking, user):
        db.rollback()
        raise BookingError(404, "Booking not found")
    if booking.status == "CANCELLED":
        db.rollback()
        raise BookingError(409, "Booking is already cancelled")
    dep = db.scalars(select(Departure).where(Departure.id == booking.departure_id).with_for_update()).one()
    dep.seats_left += booking.guests
    dep.seats_version += 1
    booking.status = "CANCELLED"
    booking.cancelled_at = datetime.now(timezone.utc)
    db.commit()
    clear_catalog()
    seats_changed(dep)
    booking_changed(booking)
    db.refresh(booking)
    return booking


def free_old_demo_bookings(db: Session, user: User) -> None:
    """Visitors share the demo accounts. Without this their test bookings would slowly sell out the live site."""
    old = db.scalars(select(Booking.id).where(Booking.user_id == user.id, Booking.status != "CANCELLED")
                     .order_by(Booking.created_at.desc()).offset(demo.MAX_BOOKINGS)).all()
    for booking_id in old:
        try:
            cancel_booking(db, booking_id, user)
        except BookingError:   # another visitor's booking just cancelled it
            pass


def confirm_booking(db: Session, booking_id: str) -> str:
    """Worker side. Idempotent: confirming twice, or confirming a cancelled booking, is a no-op."""
    booking = db.scalars(_lock_booking(booking_id)).one_or_none()
    if booking is None:
        db.rollback()
        return "missing"
    if booking.status != "PENDING":
        db.rollback()
        return f"skipped:{booking.status}"
    booking.status = "CONFIRMED"
    booking.confirmed_at = datetime.now(timezone.utc)
    db.commit()
    booking_changed(booking)
    return "confirmed"
