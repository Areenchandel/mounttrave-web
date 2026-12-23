"""Query times before and after the indexes of migration 0003, on made-up data.

    docker compose run --rm benchmark

It makes its own database (mounttrave_bench) on the local Postgres, fills it, measures, and drops it again.
It refuses any other server: the live Neon database must never be filled with test rows.
The queries are the ones the API really runs, taken from app/services. Results: docs/indexing.md
"""
import json
import os
import statistics
import sys
import uuid
from datetime import date

from sqlalchemy import create_engine, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.sql.expression import ClauseElement, Executable

DEFAULT = "postgresql+psycopg://mounttrave:mounttrave@localhost:5432/mounttrave"
url = make_url(os.environ.get("DATABASE_URL") or DEFAULT)
if url.host not in ("localhost", "127.0.0.1", "db"):
    sys.exit("Refusing to run: this only works on the local Postgres.")
bench = url.set(database="mounttrave_bench")
os.environ["DATABASE_URL"] = bench.render_as_string(hide_password=False)
os.environ["REDIS_URL"] = ""

from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402

from app.models import IdempotencyKey  # noqa: E402
from app.services.bookings import history_statement  # noqa: E402
from app.services.catalog import search_statement  # noqa: E402

TREKS, DESTINATIONS, USERS, BOOKINGS = 50_000, 300, 20_000, 500_000
RUNS = 15
USER = uuid.UUID(int=4242)

# %% is one % sign: the driver reads a single one as a placeholder.
FILL = [
    f"""INSERT INTO destinations (slug, name, region, tagline, summary, best_season, peak_months, base_altitude_m,
                                  max_altitude_m, photo, featured)
        SELECT 'dest-' || i, 'Place ' || i,
               CASE i %% 30 WHEN 0 THEN 'Himachal Pradesh' WHEN 1 THEN 'Uttarakhand' WHEN 2 THEN 'Ladakh' ELSE 'Region ' || i %% 30 END,
               '', '', '', '[]', 1000, 5000, '{{}}', true
        FROM generate_series(1, {DESTINATIONS}) i""",
    # About 1.5 kB of text per trek, like the real ones. random() is seeded, so every run gets the same rows.
    f"""INSERT INTO journeys (slug, destination_slug, name, kind, difficulty, days, max_altitude_m, price, currency, rating,
                              reviews, group_size, summary, photo, highlights, includes, itinerary, seasons)
        SELECT 'trek-' || i, 'dest-' || 1 + floor(random() * {DESTINATIONS})::int, 'Trek ' || i, 'Trek',
               (ARRAY['Easy','Easy–Moderate','Moderate','Moderate–Challenging','Challenging'])[1 + floor(random() * 5)::int],
               1 + i %% 14, 2000 + i %% 4000, 5000 + i %% 40000, 'INR', 4.5, i %% 300, 12, repeat(md5(i::text), 6), '{{}}',
               '[]', '[]', jsonb_build_array(jsonb_build_object('day', 1, 'detail', repeat(md5(i::text), 40))),
               (ARRAY['["Winter"]','["Summer"]','["Monsoon"]','["Summer","Monsoon"]'])[1 + floor(random() * 4)::int]::jsonb
        FROM generate_series(1, {TREKS}) i""",
    f"""INSERT INTO departures (id, journey_slug, date, seats_total, seats_left)
        SELECT 'trek-' || i || '-d', 'trek-' || i, current_date + 30, 12, 6 FROM generate_series(1, {TREKS}) i""",
    f"""INSERT INTO users (id, email, name, password_hash)
        SELECT lpad(to_hex(i), 32, '0')::uuid, 'user' || i || '@example.com', 'User ' || i, 'x'
        FROM generate_series(1, {USERS}) i""",
    f"""INSERT INTO bookings (id, user_id, journey_slug, departure_id, guests, lead_name, email, phone, subtotal, tax, total,
                              currency, status, created_at)
        SELECT 'MT-' || i, lpad(to_hex(1 + i %% {USERS}), 32, '0')::uuid, 'trek-' || 1 + i %% {TREKS},
               'trek-' || 1 + i %% {TREKS} || '-d', 2, 'Test User', 'user' || 1 + i %% {USERS} || '@example.com', '+91 90000 00000',
               20000, 1000, 21000, 'INR', 'CONFIRMED', now() - i * interval '1 minute'
        FROM generate_series(1, {BOOKINGS}) i""",
]

OLD_INDEX = "CREATE INDEX ix_journeys_destination_slug ON journeys (destination_slug)"
NEW_INDEX = "CREATE INDEX ix_journeys_destination_difficulty ON journeys (destination_slug, difficulty)"
BOOKING_INDEX = "CREATE INDEX ix_bookings_user_created ON bookings (user_id, created_at)"


class Explain(Executable, ClauseElement):
    """Runs a statement exactly as the API sends it and returns Postgres's own timing and plan."""
    inherit_cache = False

    def __init__(self, statement) -> None:
        self.statement = statement


@compiles(Explain)
def _explain(element, compiler, **kw):
    return "EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) " + compiler.process(element.statement, **kw)


def measure(c, query) -> dict:
    """Median of several runs, after two that only warm the memory up."""
    times = []
    for i in range(RUNS + 2):
        plan = c.execute(Explain(query)).scalar()[0]
        if i >= 2:
            times.append(plan["Execution Time"])
    used = set()

    def walk(node):
        if "Index Name" in node:
            used.add(node["Index Name"])
        elif node["Node Type"].endswith("Seq Scan"):
            used.add(f"reads all of {node['Relation Name']}")
        for child in node.get("Plans", []):
            walk(child)
    walk(plan["Plan"])
    return {"ms": statistics.median(times), "rows": plan["Plan"]["Actual Rows"], "used": sorted(used),
            "pages": plan["Plan"]["Shared Hit Blocks"] + plan["Plan"]["Shared Read Blocks"]}


def main() -> None:
    admin = create_engine(url.set(database="postgres"), isolation_level="AUTOCOMMIT")
    with admin.connect() as c:
        c.execute(text("DROP DATABASE IF EXISTS mounttrave_bench WITH (FORCE)"))
        c.execute(text("CREATE DATABASE mounttrave_bench"))
    try:
        here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        command.upgrade(Config(os.path.join(here, "alembic.ini")), "head")
        engine = create_engine(bench, isolation_level="AUTOCOMMIT", connect_args={"prepare_threshold": None})
        with engine.connect() as c:
            print(f"Made-up data: {TREKS:,} treks, {USERS:,} users, {BOOKINGS:,} bookings. Filling...", flush=True)
            c.exec_driver_sql("SELECT setseed(0.42)")
            for statement in FILL:
                c.exec_driver_sql(statement)
            c.exec_driver_sql("VACUUM ANALYZE")
            c.exec_driver_sql("SET max_parallel_workers_per_gather = 0")   # one CPU, as on the free plans

            history = history_statement(USER, 20, 0)
            narrow = search_statement(date.today(), region="Himachal", difficulty="Challenging", season="Winter")
            one_place = search_statement(date.today(), destination="dest-30", difficulty="Challenging")
            wide = search_statement(date.today(), season="Summer")
            by_key = select(IdempotencyKey).where(IdempotencyKey.key == "key-MT-4242")
            c.exec_driver_sql("INSERT INTO idempotency_keys (key, request_hash, booking_id) "
                              "SELECT 'key-' || id, 'x', id FROM bookings")
            c.exec_driver_sql("ANALYZE idempotency_keys")
            report = {}

            def both(name, query, before, after):
                for s in before:
                    c.exec_driver_sql(s)
                a = measure(c, query)
                for s in after:
                    c.exec_driver_sql(s)
                report[name] = (a, measure(c, query))

            new_only = ["DROP INDEX ix_journeys_destination_slug", NEW_INDEX]
            old_only = ["DROP INDEX ix_journeys_destination_difficulty", OLD_INDEX]
            both("My bookings (user, newest 20)", history, ["DROP INDEX ix_bookings_user_created"], [BOOKING_INDEX])
            both("Treks: region + difficulty + season", narrow, old_only, new_only)
            both("Treks: destination + difficulty", one_place, old_only, new_only)
            both("Treks: season only", wide, old_only, new_only)
            both("Idempotency key", by_key, [], [])
        engine.dispose()
        for name, (a, b) in report.items():
            print(f"\n{name}: {a['ms']:.2f} ms -> {b['ms']:.2f} ms, {a['pages']:,} -> {b['pages']:,} pages, "
                  f"{b['rows']:,.0f} rows\n  before: {', '.join(a['used'])}\n  after:  {', '.join(b['used'])}")
        if "--json" in sys.argv:
            print(json.dumps(report))
    finally:
        with admin.connect() as c:
            c.execute(text("DROP DATABASE IF EXISTS mounttrave_bench WITH (FORCE)"))


if __name__ == "__main__":
    main()
