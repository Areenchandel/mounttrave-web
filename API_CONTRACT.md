# MountTrave REST API contract (v1)

Base: `${API_BASE_URL}` e.g. `https://api.mounttrave.example/api/v1`. JSON everywhere. Errors: `{"detail": "message"}` (FastAPI default; 422 may return a list of `{msg}`).
Auth: `Authorization: Bearer <access_token>` on protected routes.

## Catalog service
| Method | Path | Notes |
|---|---|---|
| GET | `/destinations` | `[{slug, name, region, summary, best_season, base_altitude_m, trek_count, from_price, art}]` |
| GET | `/treks` | Query: `destination, difficulty (Easy/Moderate/Hard), month (1-12), max_price, max_days, q, sort (rating, price_asc, price_desc, days, altitude)`. Returns `{items: [TrekSummary], total}` |
| GET | `/treks/{slug}` | Full trek: summary fields + `group_size, highlights[], includes[], excludes[], itinerary[{day,title,alt}], departures[{id,date,seats_total,seats_left}]`. 404 if missing |

TrekSummary: `slug, name, destination, destination_name, kind, difficulty, days, max_altitude_m, price, currency, rating, reviews, summary, next_departure{id,date,seats_left}|null`

## Auth
| Method | Path | Body | Response |
|---|---|---|---|
| POST | `/auth/signup` | `{name, email, password}` | 201 `{access_token, token_type, user{id,name,email}}`; 409 email exists; 422 invalid |
| POST | `/auth/login` | `{email, password}` | 200 same shape; 401 wrong credentials |
| GET | `/me` | | `{id, name, email}` |

## Booking service
| Method | Path | Notes |
|---|---|---|
| POST | `/bookings` | Header `Idempotency-Key: <uuid>` (same key returns the same booking, 200). Body `{trek_slug, departure_id, contact_phone, travellers:[{name, age}]}` (1-6). 201 with Booking, `status: "PENDING"`. 409 if not enough seats (lock the departure row: `SELECT ... FOR UPDATE`). |
| GET | `/bookings` | Current user's bookings, newest first |
| GET | `/bookings/{id}` | 404 if not the user's |
| POST | `/bookings/{id}/cancel` | Releases seats. 409 if already cancelled |

Booking: `id, trek_slug, trek_name, destination, departure_id, departure_date, days, travellers[], contact_phone, subtotal, tax, total, currency, status (PENDING|CONFIRMED|CANCELLED), created_at, confirmed_at?`

Status flow: API creates PENDING and publishes to SQS; the notification worker generates the itinerary PDF, sends the email, and sets CONFIRMED. The frontend polls `GET /bookings/{id}` every 1.5 s while PENDING.


## v2 frontend additions (Next.js site)
The editorial site calls these names; map them to the routes above or add aliases in FastAPI:
| Method | Path | Notes |
|---|---|---|
| GET | `/experiences` | `[{slug, title, blurb, photo{src,alt}}]` |
| GET | `/journeys` | Same as `/treks`, plus `guests` filter (departures with at least that many seats). Items carry `photo{src,alt}` |
| GET | `/journeys/{slug}` | Same as `/treks/{slug}` |
| POST | `/bookings` | Body `{journey_slug, departure_id, guests, lead_name, email, phone}`, header `Idempotency-Key`. 201 PENDING, 409 when seats run out |
| GET | `/bookings/{id}` | Polled every 1.5 s while PENDING |

## Backend notes (backend/, v1 implementation)
- `Idempotency-Key` is required on `POST /bookings` (8-255 chars). Same key + same body returns the original booking with `200` and `Idempotent-Replayed: true`; same key + different body returns `422`.
- `POST /bookings/{id}/cancel` takes `{email}` (the lead guest's email) until accounts are added. Releases seats; `409` if already cancelled.
- Health: `GET /healthz` (liveness), `GET /readyz` (database + queue), `GET /status` (component health and request stats for the /status page; always 200, cached 30 s, wakes the database, so never point a monitor at it). Its `cache` block (`state` off/ok/down, `hits`, `misses`) never changes the overall status. OpenAPI docs at `/api/v1/docs`.

## Catalogue expansion (treks, filters, add-ons)
Every path is also served without the version, e.g. `GET /api/treks` and `POST /api/bookings`.

| Method | Path | Notes |
|---|---|---|
| GET | `/treks` | The 10 treks. Extra query params: `region` (Himachal, Uttarakhand, Ladakh), `season` (Winter, Summer, Monsoon), `min_price`; `sort` also takes `days_desc`. `difficulty=Easy` also matches `Easy–Moderate` |
| GET | `/journeys` | The same plus the Pangong road journey (11 items). This is what the site lists |
| GET | `/treks/{slug}/availability` | `{slug, departures[], checked_at}`, `Cache-Control: no-store` |
| GET | `/addons` | `[{slug, name, blurb, price, unit}]`. `unit` is `guest` or `guest_day` (price x guests x trek days) |
| POST | `/bookings` | Body may include `addons: [slug]`. The API prices everything itself; a `total` in the body is rejected (422). Response has `addons: [{slug, name, amount}]`, included in `subtotal` |

- `difficulty` is now `Easy`, `Easy–Moderate`, `Moderate`, `Moderate–Challenging` or `Challenging`. `difficulty=Hard` still works as a filter.
- Summaries add `region, tagline, duration_label, best_season, seasons[], departures[]`. Details add `excludes[], packing[{group, items[]}], effort{fitness, terrain, altitude, cold, note}, distance_km` and `itinerary[].detail`.
