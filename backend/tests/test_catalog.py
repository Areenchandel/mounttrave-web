def test_destinations_have_computed_stats(client):
    r = client.get("/api/v1/destinations")
    assert r.status_code == 200
    ladakh = next(d for d in r.json() if d["slug"] == "leh-ladakh")
    assert ladakh["journey_count"] >= 1 and ladakh["from_price"] > 0
    assert ladakh["photo"]["src"].startswith("https://")


def test_experiences(client):
    assert [e["slug"] for e in client.get("/api/v1/experiences").json()] == ["trekking", "camping", "road"]


def test_journeys_filters_and_sort(client):
    items = client.get("/api/v1/journeys", params={"sort": "price_asc"}).json()["items"]
    assert [i["price"] for i in items] == sorted(i["price"] for i in items)
    ladakh = client.get("/api/v1/journeys", params={"destination": "leh-ladakh"}).json()
    assert ladakh["total"] >= 1 and all(i["destination"] == "leh-ladakh" for i in ladakh["items"])
    assert client.get("/api/v1/journeys", params={"guests": 14}).status_code == 422
    big = client.get("/api/v1/journeys", params={"guests": 8}).json()["items"]
    assert all(i["next_departure"]["seats_left"] >= 8 for i in big)


def test_journey_detail_and_404(client):
    r = client.get("/api/v1/journeys/markha-valley")
    assert r.status_code == 200
    body = r.json()
    assert body["itinerary"][0]["day"] == 1 and body["departures"]
    assert client.get("/api/v1/treks/markha-valley").status_code == 200  # v1 alias
    assert client.get("/api/v1/journeys/nope").json() == {"detail": "Journey not found"}


def test_health(client):
    assert client.get("/healthz").json() == {"status": "ok"}
    assert client.get("/readyz").json()["checks"] == {"database": "ok", "queue": "ok"}


def test_cors_localhost_and_vercel(client):
    def preflight(origin):
        return client.options("/api/v1/bookings", headers={
            "Origin": origin, "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type,idempotency-key"})
    for ok in ("http://localhost:3000", "https://mounttrave.vercel.app", "https://mounttrave-git-main-areen.vercel.app"):
        r = preflight(ok)
        assert r.status_code == 200 and r.headers["access-control-allow-origin"] == ok
    assert "access-control-allow-origin" not in preflight("https://evil.vercel.app").headers


def test_settings_from_env(monkeypatch):
    from app.config import Settings
    monkeypatch.setenv("QUEUE_URL", "https://sqs.ap-south-1.amazonaws.com/123/booking-events")
    monkeypatch.setenv("ALLOWED_ORIGINS", "https://a.example, https://b.example")
    monkeypatch.setenv("DATABASE_URL", "postgres://u:p@ep-x.neon.tech/db?sslmode=require")
    monkeypatch.setenv("QUEUE_BACKEND", "")
    s = Settings(_env_file=None)
    assert s.queue_kind == "sqs" and s.cors_origin_list == ["https://a.example", "https://b.example"]
    assert s.database_url.startswith("postgresql+psycopg://")
    monkeypatch.setenv("QUEUE_URL", "postgres")
    assert Settings(_env_file=None).queue_kind == "postgres"


NEW_TREKS = {"kedarkantha-winter", "triund-indrahar", "hampta-pass", "spiti-valley-circuit", "valley-of-flowers", "kheerganga"}


def test_ten_treks_on_both_paths(client):
    for path in ("/api/treks", "/api/v1/treks"):
        body = client.get(path).json()
        slugs = {i["slug"] for i in body["items"]}
        assert body["total"] == 10 and NEW_TREKS <= slugs and "pangong-nubra" not in slugs
    assert client.get("/api/v1/journeys").json()["total"] == 11
    assert len(client.get("/api/v1/destinations").json()) == 4  # the original four


def test_region_difficulty_season_price_and_text_filters(client):
    def slugs(**params):
        r = client.get("/api/v1/treks", params=params)
        assert r.status_code == 200, r.text
        return {i["slug"] for i in r.json()["items"]}

    assert slugs(region="Uttarakhand") == {"kedarkantha-winter", "valley-of-flowers"}
    assert slugs(region="Ladakh") == {"markha-valley", "chadar-frozen-river"}
    assert {"kedarkantha-winter", "triund-indrahar"} <= slugs(difficulty="Easy")
    assert slugs(difficulty="Challenging") == {"chadar-frozen-river", "spiti-valley-circuit"} == slugs(difficulty="Hard")
    assert "valley-of-flowers" in slugs(season="Monsoon") and "valley-of-flowers" not in slugs(season="Winter")
    assert slugs(min_price=2000, max_price=3000) == {"triund-indrahar", "kheerganga"}
    assert slugs(q="hot spring") == {"kheerganga"} and slugs(q="uttarakhand snow") == {"kedarkantha-winter"}
    assert slugs(q="100%") == set()
    assert client.get("/api/v1/treks", params={"region": "Goa"}).status_code == 422
    alts = [i["max_altitude_m"] for i in client.get("/api/v1/treks", params={"sort": "altitude"}).json()["items"]]
    assert alts == sorted(alts, reverse=True)


def test_every_journey_has_full_detail(client):
    for item in client.get("/api/v1/journeys").json()["items"]:
        d = client.get(f"/api/v1/journeys/{item['slug']}").json()
        assert d["effort"] and d["includes"] and d["excludes"] and d["packing"] and d["seasons"] and d["best_season"]
        assert len(d["itinerary"]) == d["days"] and all(day["detail"] for day in d["itinerary"])
        assert d["departures"] and all(0 < x["seats_left"] <= x["seats_total"] for x in d["departures"])


def test_availability_is_live(signed_in, booking_body):
    url = "/api/v1/treks/markha-valley/availability"
    r = signed_in.get(url)
    assert r.headers["cache-control"] == "no-store" and r.json()["departures"][0]["seats_left"] == 3
    signed_in.post("/api/bookings", json=booking_body, headers={"Idempotency-Key": "availability-1"})
    assert signed_in.get(url).json()["departures"][0]["seats_left"] == 1
    assert signed_in.get("/api/v1/treks/nope/availability").status_code == 404


def test_reseed_updates_catalogue_but_keeps_seats_and_bookings(signed_in, booking_body):
    from app.db import SessionLocal
    from app.models import Departure, Journey
    from app.seed import seed
    b = signed_in.post("/api/v1/bookings", json=booking_body, headers={"Idempotency-Key": "reseed-key"}).json()
    with SessionLocal.begin() as s:
        s.get(Journey, "markha-valley").name = "Old name"
    seed()
    with SessionLocal() as s:
        assert s.get(Journey, "markha-valley").name == "Markha Valley Trek"
        assert s.get(Departure, booking_body["departure_id"]).seats_left == 1
    assert signed_in.get(f"/api/v1/bookings/{b['id']}").status_code == 200


def test_bundled_frontend_catalogue_matches_seed():
    import pytest
    from app.seed import DATA
    copy = DATA.parents[2] / "lib" / "catalog.json"
    if not copy.exists():
        pytest.skip("frontend not next to the backend")
    assert copy.read_text(encoding="utf-8") == DATA.read_text(encoding="utf-8"), \
        "run: cp backend/app/seed_data.json lib/catalog.json"
