from collections.abc import Callable
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from pydantic import TypeAdapter
from sqlalchemy.orm import Session

from app.cache import get_cache
from app.db import get_db
from app.schemas import (
    AddonOut, AvailabilityOut, DestinationOut, ExperienceOut, JourneyDetailOut, JourneyPage, Season,
)
from app.services import catalog

router = APIRouter(tags=["catalog"])
DB = Annotated[Session, Depends(get_db)]
CACHE = "public, max-age=30, stale-while-revalidate=120"  # catalogue reads are CDN-cacheable


def _cached(shape: Any, name: str, load: Callable[[], Any], params: dict | None = None,
            cache_control: str | None = CACHE) -> Response:
    """JSON from Redis, or from `load` (which is then stored). X-Cache says which: HIT, MISS or OFF."""
    cache = get_cache()
    headers = {"Cache-Control": cache_control} if cache_control else {}
    field = generation = None
    if cache is not None:
        field = cache.field(name, params)
        body, generation = cache.get(field)
        if body is not None:
            return Response(body, media_type="application/json", headers={**headers, "X-Cache": "HIT"})
    adapter = TypeAdapter(shape)
    body = adapter.dump_json(adapter.validate_python(load(), from_attributes=True))
    if generation is not None:
        cache.put(field, body, generation)
    return Response(body, media_type="application/json",
                    headers={**headers, "X-Cache": "OFF" if generation is None else "MISS"})


@router.get("/destinations", response_model=list[DestinationOut])
def destinations(db: DB):
    return _cached(list[DestinationOut], "destinations", lambda: catalog.list_destinations(db))


@router.get("/experiences", response_model=list[ExperienceOut])
def experiences(db: DB):
    return _cached(list[ExperienceOut], "experiences", lambda: catalog.list_experiences(db))


@router.get("/addons", response_model=list[AddonOut])
def addons(db: DB):
    return _cached(list[AddonOut], "addons", lambda: catalog.list_addons(db))


def _search(
    db: DB,
    request: Request,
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
    if difficulty == "Hard":  # name used before the catalogue expansion
        difficulty = "Challenging"
    filters = dict(destination=destination, difficulty=difficulty, month=month, guests=guests, max_price=max_price,
                   max_days=max_days, q=q, sort=sort, region=region, season=season, min_price=min_price,
                   on_foot=request.url.path.rstrip("/").endswith("/treks"))
    return _cached(JourneyPage, "search", lambda: catalog.search_journeys(db, **filters), filters)


def _detail(slug: str, db: DB):
    def load():
        j = catalog.get_journey(db, slug)
        if j is None:
            raise HTTPException(404, "Journey not found")
        return catalog.journey_detail(j)
    return _cached(JourneyDetailOut, "journey", load, {"slug": slug}, cache_control=None)


def _availability(slug: str, db: DB, response: Response):
    # Never cached: the booking screen shows these counts.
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
