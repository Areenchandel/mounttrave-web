"""Catalogue changes by an admin. Every change clears the Redis cache after the commit."""
import logging
from datetime import date

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import demo
from app.cache import clear_catalog
from app.live import seats_changed
from app.models import Departure, Destination, Journey, User
from app.schemas import DepartureCreate, TrekCreate, TrekUpdate
from app.services.catalog import get_journey, journey_detail

log = logging.getLogger(__name__)


class AdminError(Exception):
    def __init__(self, status: int, detail: str) -> None:
        super().__init__(detail)
        self.status, self.detail = status, detail


def _columns(db: Session, body: TrekUpdate) -> dict:
    values = body.model_dump(exclude_unset=True)
    if "destination" in values:
        values["destination_slug"] = values.pop("destination")
        if db.get(Destination, values["destination_slug"]) is None:
            raise AdminError(422, f"Unknown destination: {values['destination_slug']}")
    if "effort" in values:
        values["effort"] = values["effort"] or {}   # stored as {} when there is none
    return values


def create_trek(db: Session, body: TrekCreate) -> dict:
    values = _columns(db, body)
    values.setdefault("kind", body.kind)
    db.add(Journey(**values, rating=0, reviews=0, edited_at=func.now()))
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise AdminError(409, "A trek with this slug already exists") from None
    clear_catalog()
    log.info("trek created", extra={"trek": body.slug})
    return journey_detail(get_journey(db, body.slug))


def update_trek(db: Session, slug: str, body: TrekUpdate) -> dict:
    trek = db.get(Journey, slug)
    if trek is None:
        raise AdminError(404, "Trek not found")
    values = _columns(db, body)
    for name, value in values.items():
        setattr(trek, name, value)
    trek.edited_at = func.now()
    db.commit()
    clear_catalog()
    log.info("trek updated", extra={"trek": slug, "fields": sorted(values)})
    db.refresh(trek)
    return journey_detail(trek)


def create_departure(db: Session, slug: str, body: DepartureCreate) -> Departure:
    if db.get(Journey, slug) is None:
        raise AdminError(404, "Trek not found")
    if body.date < date.today():
        raise AdminError(422, "The date is in the past")
    departure = Departure(id=f"{slug}-{body.date.isoformat()}", journey_slug=slug, date=body.date,
                          seats_total=body.seats_total, seats_left=body.seats_total)
    db.add(departure)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise AdminError(409, "This trek already has a departure on that date") from None
    clear_catalog()
    log.info("departure created", extra={"departure": departure.id, "seats_total": body.seats_total})
    return departure


def set_seats(db: Session, departure_id: str, seats_total: int, user: User) -> Departure:
    """Takes the same row lock as a booking, so a sale at the same moment is never overwritten."""
    departure = db.scalars(select(Departure).where(Departure.id == departure_id).with_for_update()).one_or_none()
    if departure is None:
        db.rollback()
        raise AdminError(404, "Departure not found")
    sold = departure.seats_total - departure.seats_left
    if seats_total < sold:
        db.rollback()
        raise AdminError(409, f"{sold} seats are already sold, so the batch can't be smaller than that")
    if user.is_demo and not 1 <= seats_total - sold <= demo.MAX_SEATS_LEFT:
        db.rollback()
        raise AdminError(403, f"The demo admin must leave 1 to {demo.MAX_SEATS_LEFT} seats free, "
                              f"so {sold + 1} to {sold + demo.MAX_SEATS_LEFT} here")
    departure.seats_total, departure.seats_left = seats_total, seats_total - sold
    departure.seats_version += 1
    db.commit()
    clear_catalog()
    seats_changed(departure)
    log.info("seats changed", extra={"departure": departure_id, "seats_total": seats_total, "sold": sold})
    return departure
