from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from sqlalchemy.orm import Session

from app.db import get_db
from app.schemas import (
    AddonOut, AvailabilityOut, DestinationOut, ExperienceOut, JourneyDetailOut, JourneyPage, Season,
)
from app.services import catalog

router = APIRouter(tags=["catalog"])
DB = Annotated[Session, Depends(get_db)]
CACHE = "public, max-age=30, stale-while-revalidate=120"  # catalogue reads are CDN-cacheable


@router.get("/destinations", response_model=list[DestinationOut])
def destinations(db: DB, response: Response):
    response.headers["Cache-Control"] = CACHE
    return catalog.list_destinations(db)


@router.get("/experiences", response_model=list[ExperienceOut])
def experiences(db: DB, response: Response):
    response.headers["Cache-Control"] = CACHE
    return catalog.list_experiences(db)


@router.get("/addons", response_model=list[AddonOut])
def addons(db: DB, response: Response):
    response.headers["Cache-Control"] = CACHE
    return catalog.list_addons(db)


def _search(
    db: DB,
    request: Request,
    response: Response,
    region: Literal["Himachal", "Uttarakhand", "Ladakh"] | None = None,
    season: Season | None = None,
    min_price: Annotated[int | None, Query(ge=0)] = None,
    destination: str | None = None,
    difficulty: Literal["Easy", "Moderate", "Challenging", "Hard"] | None = None,
    month: Annotated[int | None, Query(ge=1, le=12)] = None,
    guests: Annotated[int | None, Query(ge=1, le=8)] = None,
    max_price: Annotated[int | None, Query(ge=0)] = None,
    max_days: Annotated[int | None, Query(ge=1)] = None,
    q: Annotated[str | None, Query(max_length=80)] = None,
    sort: Literal["rating", "price_asc", "price_desc", "days", "days_desc", "altitude"] = "rating",
):
    response.headers["Cache-Control"] = CACHE
    if difficulty == "Hard":  # name used before the catalogue expansion
        difficulty = "Challenging"
    return catalog.search_journeys(db, destination=destination, difficulty=difficulty, month=month, guests=guests,
                                   max_price=max_price, max_days=max_days, q=q, sort=sort, region=region,
                                   season=season, min_price=min_price,
                                   on_foot=request.url.path.rstrip("/").endswith("/treks"))


def _detail(slug: str, db: DB):
    j = catalog.get_journey(db, slug)
    if j is None:
        raise HTTPException(404, "Journey not found")
    return catalog.journey_detail(j)


def _availability(slug: str, db: DB, response: Response):
    a = catalog.availability(db, slug)
    if a is None:
        raise HTTPException(404, "Journey not found")
    response.headers["Cache-Control"] = "no-store"
    return a


# /journeys is everything on the site; /treks is the same data without the road journey (the 10 treks).
for base in ("/journeys", "/treks"):
    router.add_api_route(base, _search, methods=["GET"], response_model=JourneyPage)
    router.add_api_route(base + "/{slug}", _detail, methods=["GET"], response_model=JourneyDetailOut)
    router.add_api_route(base + "/{slug}/availability", _availability, methods=["GET"], response_model=AvailabilityOut)
