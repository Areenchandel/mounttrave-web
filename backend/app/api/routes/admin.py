"""Admin only. The check sits on the router, so a new route here is protected without having to remember it."""
from fastapi import APIRouter, Depends, HTTPException

from app.api.deps import DB, AdminUser, admin_user, full_admin
from app.schemas import DepartureCreate, DepartureOut, JourneyDetailOut, SeatsUpdate, TrekCreate, TrekUpdate
from app.services import admin as svc

router = APIRouter(prefix="/admin", tags=["admin"], dependencies=[Depends(admin_user)],
                   responses={401: {"description": "Not signed in"}, 403: {"description": "Not an admin"}})


def _call(action, *args):
    try:
        return action(*args)
    except svc.AdminError as e:
        raise HTTPException(e.status, e.detail)


@router.post("/treks", dependencies=[Depends(full_admin)], response_model=JourneyDetailOut, status_code=201)
def create_trek(body: TrekCreate, db: DB):
    """A new trek has no departures yet, so it can't be booked until one is added."""
    return _call(svc.create_trek, db, body)


@router.patch("/treks/{slug}", dependencies=[Depends(full_admin)], response_model=JourneyDetailOut)
def update_trek(slug: str, body: TrekUpdate, db: DB):
    """Changes only the fields that are sent. Existing bookings keep the price they were made at."""
    return _call(svc.update_trek, db, slug, body)


@router.post("/treks/{slug}/departures", dependencies=[Depends(full_admin)], response_model=DepartureOut, status_code=201)
def create_departure(slug: str, body: DepartureCreate, db: DB):
    return _call(svc.create_departure, db, slug, body)


@router.patch("/departures/{departure_id}", response_model=DepartureOut)
def set_seats(departure_id: str, body: SeatsUpdate, db: DB, user: AdminUser):
    """Sets the batch size. 409 if more seats than that are already sold."""
    return _call(svc.set_seats, db, departure_id, body.seats_total, user)
