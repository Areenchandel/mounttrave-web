"""Load the demo catalogue: `python -m app.seed [--reset]`.

seed_data.json is also copied to lib/catalog.json, the bundled data the site shows while the API wakes up.
Departure dates in the past are rolled forward by whole years, so the live demo never runs dry.
Safe to re-run: catalogue text and prices are updated from the file, but treks changed by an admin, existing
departures (seat counts) and bookings are left alone unless --reset is given. The two demo accounts (app/demo.py) are created or put back in order; other accounts are never touched.
"""
import argparse
import json
import logging
from datetime import date
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.dialects.postgresql import insert

from app import demo
from app.cache import clear_catalog
from app.db import SessionLocal
from app.models import Addon, Departure, Destination, Experience, Journey, User
from app.security import hash_password

log = logging.getLogger("mounttrave.seed")
DATA = Path(__file__).with_name("seed_data.json")


def roll_forward(d: date, today: date) -> date:
    while d < today:
        try:
            d = d.replace(year=d.year + 1)
        except ValueError:  # 29 Feb
            d = d.replace(year=d.year + 1, day=28)
    return d


def seed(reset: bool = False) -> dict[str, int]:
    data = json.loads(DATA.read_text(encoding="utf-8"))
    today = date.today()
    counts = {}
    with SessionLocal.begin() as s:
        if reset:
            s.execute(text("TRUNCATE jobs, idempotency_keys, bookings, departures, journeys, experiences, destinations, addons"))

        def upsert(model, rows, update=True, where=None):
            if rows:
                stmt = insert(model).values(rows)
                pk = [c.name for c in model.__table__.primary_key]
                changes = {k: stmt.excluded[k] for k in rows[0] if k not in pk}
                s.execute(stmt.on_conflict_do_update(index_elements=pk, set_=changes, where=where) if update
                          else stmt.on_conflict_do_nothing())
            counts[model.__tablename__] = len(rows)

        upsert(Destination, data["destinations"])
        upsert(Experience, [{**e, "position": i} for i, e in enumerate(data["experiences"])])
        upsert(Addon, [{**a, "position": i} for i, a in enumerate(data["addons"])])
        journeys, departures = [], []
        for j in data["journeys"]:
            j = dict(j)
            deps = j.pop("departures")
            j["destination_slug"] = j.pop("destination")
            journeys.append(j)
            for d in deps:
                dt = roll_forward(date.fromisoformat(d["date"]), today)
                departures.append({"id": f"{j['slug']}-{dt.isoformat()}", "journey_slug": j["slug"], "date": dt,
                                   "seats_total": d["seats_total"], "seats_left": d["seats_left"]})
        upsert(Journey, journeys, where=Journey.edited_at.is_(None))  # keep what an admin changed
        upsert(Departure, departures, update=False)  # never overwrite live seat counts
        accounts = [{**a, "password_hash": hash_password(demo.PASSWORD)} for a in demo.ACCOUNTS]
        users = insert(User).values(accounts)
        s.execute(users.on_conflict_do_update(index_elements=[User.email], set_={
            k: users.excluded[k] for k in ("name", "role", "password_hash")}))
    clear_catalog()
    return counts


if __name__ == "__main__":
    logging.basicConfig(level="INFO")
    p = argparse.ArgumentParser()
    p.add_argument("--reset", action="store_true", help="wipe bookings and catalogue first")
    print(json.dumps(seed(p.parse_args().reset)))
