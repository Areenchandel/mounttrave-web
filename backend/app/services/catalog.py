from datetime import date, datetime, timezone
from typing import get_args

from sqlalchemy import Select, func, or_, select
from sqlalchemy.orm import Session

from app.models import Addon, Departure, Destination, Experience, Journey
from app.schemas import Difficulty

SORTS = {
    "rating": (Journey.rating.desc(), Journey.reviews.desc()),
    "price_asc": (Journey.price.asc(),),
    "price_desc": (Journey.price.desc(),),
    "days": (Journey.days.asc(),),
    "days_desc": (Journey.days.desc(),),
    "altitude": (Journey.max_altitude_m.desc(),),
}


def _dep(d: Departure) -> dict:
    return {"id": d.id, "date": d.date, "seats_total": d.seats_total, "seats_left": d.seats_left,
            "seats_version": d.seats_version}


def journey_summary(j: Journey, today: date | None = None, guests: int = 1) -> dict:
    today = today or date.today()
    future = [d for d in j.departures if d.date >= today]
    upcoming = [d for d in future if d.seats_left > 0]
    nxt = next((d for d in upcoming if d.seats_left >= guests), upcoming[0] if upcoming else None)
    return {
        "slug": j.slug, "name": j.name, "destination": j.destination_slug, "destination_name": j.destination.name,
        "region": j.destination.region,
        "kind": j.kind, "difficulty": j.difficulty, "days": j.days, "max_altitude_m": j.max_altitude_m,
        "price": j.price, "currency": j.currency, "rating": float(j.rating), "reviews": j.reviews,
        "summary": j.summary, "photo": j.photo, "tagline": j.tagline, "duration_label": j.duration_label,
        "best_season": j.best_season, "seasons": j.seasons, "departures": [_dep(d) for d in future],
        "next_departure": _dep(nxt) if nxt else None,
    }


def journey_detail(j: Journey) -> dict:
    today = date.today()
    return {
        **journey_summary(j, today),
        "group_size": j.group_size, "highlights": j.highlights, "includes": j.includes, "itinerary": j.itinerary,
        "excludes": j.excludes, "packing": j.packing, "effort": j.effort or None, "distance_km": j.distance_km,
    }


def availability(db: Session, slug: str) -> dict | None:
    """Seat counts only, straight from the departures table (the detail view polls this)."""
    if db.scalar(select(Journey.slug).where(Journey.slug == slug)) is None:
        return None
    deps = db.scalars(select(Departure).where(Departure.journey_slug == slug, Departure.date >= date.today())
                      .order_by(Departure.date))
    return {"slug": slug, "departures": [_dep(d) for d in deps], "checked_at": datetime.now(timezone.utc)}


def list_addons(db: Session) -> list[Addon]:
    return list(db.scalars(select(Addon).order_by(Addon.position, Addon.slug)))


def list_destinations(db: Session) -> list[dict]:
    stats = dict(
        (row.destination_slug, row)
        for row in db.execute(
            select(Journey.destination_slug, func.min(Journey.price).label("from_price"), func.count().label("n"))
            .group_by(Journey.destination_slug)
        )
    )
    out = []
    for d in db.scalars(select(Destination).where(Destination.featured).order_by(Destination.name)):
        s = stats.get(d.slug)
        out.append({
            "slug": d.slug, "name": d.name, "region": d.region, "tagline": d.tagline, "summary": d.summary,
            "best_season": d.best_season, "peak_months": d.peak_months, "base_altitude_m": d.base_altitude_m,
            "max_altitude_m": d.max_altitude_m, "photo": d.photo,
            "from_price": s.from_price if s else 0, "journey_count": s.n if s else 0,
        })
    return out


def list_experiences(db: Session) -> list[Experience]:
    return list(db.scalars(select(Experience).order_by(Experience.position, Experience.slug)))


def search_statement(
    today: date, *, destination: str | None = None, difficulty: str | None = None, month: int | None = None,
    guests: int | None = None, max_price: int | None = None, max_days: int | None = None, q: str | None = None,
    sort: str = "rating", region: str | None = None, season: str | None = None, min_price: int | None = None,
    on_foot: bool = False,
) -> Select[tuple[Journey]]:
    stmt = select(Journey).join(Journey.destination)
    if on_foot:
        stmt = stmt.where(Journey.kind != "Road journey")
    if region:
        stmt = stmt.where(Destination.region.istartswith(region, autoescape=True))
    if season:
        stmt = stmt.where(Journey.seasons.contains([season]))
    if min_price:
        stmt = stmt.where(Journey.price >= min_price)
    if destination:
        stmt = stmt.where(Journey.destination_slug == destination)
    if difficulty:
        # "Easy" also finds "Easy–Moderate". Exact values, because an index can't help with LIKE '%Easy%'.
        stmt = stmt.where(Journey.difficulty.in_([d for d in get_args(Difficulty) if difficulty in d]))
    if max_price:
        stmt = stmt.where(Journey.price <= max_price)
    if max_days:
        stmt = stmt.where(Journey.days <= max_days)
    if q:
        # Every word must appear somewhere, e.g. "himachal snow".
        for word in q.split():
            stmt = stmt.where(or_(*(c.icontains(word, autoescape=True) for c in (
                Journey.name, Journey.summary, Journey.tagline, Destination.name, Destination.region))))
    if month or guests:
        dep = select(Departure.id).where(Departure.journey_slug == Journey.slug, Departure.date >= today)
        if month:
            dep = dep.where(func.extract("month", Departure.date) == month)
        if guests:
            dep = dep.where(Departure.seats_left >= guests)
        stmt = stmt.where(dep.exists())
    return stmt.order_by(*SORTS.get(sort, SORTS["rating"]), Journey.slug)


def search_journeys(db: Session, *, guests: int | None = None, **filters) -> dict:
    today = date.today()
    stmt = search_statement(today, guests=guests, **filters)
    items = [journey_summary(j, today, guests or 1) for j in db.scalars(stmt).unique()]
    return {"items": items, "total": len(items)}


def get_journey(db: Session, slug: str) -> Journey | None:
    return db.get(Journey, slug)
