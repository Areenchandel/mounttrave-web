# MountTrave API (backend)

FastAPI booking service for the MountTrave site in `../`. Implements `../API_CONTRACT.md`.
Python 3.13 · FastAPI · SQLAlchemy 2 · Postgres 16 · Alembic · SQS (LocalStack) or a Postgres job queue.

```bash
docker compose up --build        # API http://localhost:8000/api/v1/docs, plus worker, Postgres, LocalStack SQS
# then in ../ :  NEXT_PUBLIC_API_URL=http://localhost:8000/api/v1 NEXT_PUBLIC_USE_MOCK=false npm run dev
```

## How a booking works
```
Browser ──POST /bookings (Idempotency-Key)──▶ API ──┐ one transaction:
                                                     │  SELECT departure FOR UPDATE
                                                     │  check + decrement seats_left
                                                     │  INSERT booking (PENDING) + idempotency key
                                                     │  [postgres queue] INSERT job (outbox)
                                                     └─ COMMIT ──▶ [sqs queue] publish booking.created
Worker ◀── receive ── queue      render itinerary + email (simulated) ─▶ UPDATE booking CONFIRMED ─▶ ack
Browser ◀── WebSocket /ws/treks ── API ◀── Redis Pub/Sub ── Worker      (without it: GET /bookings/{id} every 1.5 s)
```

| Guarantee | How |
|---|---|
| No overselling | `SELECT … FOR UPDATE` on the departure row, plus `CHECK (seats_left >= 0)` |
| Double-click / retry safe | Idempotency key stored with the booking in one transaction; key reuse with a different body → 422 |
| Event never lost | Postgres backend: outbox in the same transaction. SQS backend: worker reconciler re-publishes bookings stuck PENDING > 60 s |
| At-least-once delivery is safe | Worker locks the booking and only moves `PENDING → CONFIRMED`; duplicates and cancelled bookings are no-ops |
| Poison messages | Exponential backoff, then DLQ (SQS redrive after 5 receives, or `jobs.status = 'dead'`) |

## Configuration (all environment variables)
| Variable | Local (compose) | Production ($0) |
|---|---|---|
| `DATABASE_URL` | compose Postgres | Neon `postgres://…?sslmode=require`, or AWS RDS `postgresql://user:password@….rds.amazonaws.com:5432/mounttrave` (SSL is added for RDS) |
| `QUEUE_URL` | LocalStack SQS URL → SQS backend | `postgres` → jobs table in the same DB |
| `REDIS_URL` | compose Redis | Upstash `rediss://…`; empty = no cache |
| `CACHE_TTL_S` | 300 | 300 |
| `ALLOWED_ORIGINS` | `http://localhost:3000` | extra exact origins, comma-separated |
| `ALLOWED_ORIGIN_REGEX` | default | default `https://mounttrave[a-z0-9-]*\.vercel\.app` (prod + previews) |
| `WORKER_EMBEDDED` | `false` (separate worker) | `true` (one free container) |
| `JWT_SECRET` | public example, refused outside `ENVIRONMENT=local` | 32+ random characters (`openssl rand -hex 32`). Missing = nobody can log in or book, browsing works |
| `GOOGLE_CLIENT_ID` | empty = no Google login | public client id, the same as the website's `NEXT_PUBLIC_GOOGLE_CLIENT_ID` |
| `ACCESS_TOKEN_MINUTES`, `REFRESH_TOKEN_DAYS` | 1440 (one day), 14 | same |
| `RATE_LIMIT_AUTH_PER_MIN`, `RATE_LIMIT_BOOKINGS_PER_MIN` | 5, 20 | same; 0 = no limit |
| `CLIENT_IP_HEADER` | unset | `CF-Connecting-IP` (automatic on Render); `X-Forwarded-For` behind an AWS load balancer |
| `WS_MAX_CONNECTIONS`, `WS_MAX_PER_CLIENT` | 200, 20 | same; open live connections per API container, and per visitor's address |
| `MIGRATE_ON_START` | unset (compose has a `migrate` job) | `true` (migrate + seed before the API starts) |
| `WORKER_QUIET_AFTER_S` | not used | 120: the embedded worker stops polling after this long without a job, so Neon can suspend |
| `PORT` | 8000 | injected by the host |

`QUEUE_BACKEND=sqs|postgres` overrides the guess from `QUEUE_URL`. The old names `SQS_QUEUE_URL` and `CORS_ORIGINS` still work.

## Queue backends
The API and worker only use `app/messaging/base.py:MessageQueue`.
- SQS (`QUEUE_URL=http…`, default in docker compose): LocalStack locally; real SQS needs only the URL and no `AWS_ENDPOINT_URL`.
  The same queues as Terraform code: `../infra/terraform`.
- Postgres (`QUEUE_URL=postgres`): a `jobs` table read with `FOR UPDATE SKIP LOCKED`. No extra service, so it's the $0 production choice.
- Upstash Redis/QStash later is one new class.

## Redis cache
Catalogue answers (lists, filters, trek details, add-ons) are kept in Redis as finished JSON, so a repeat request needs no
database query. The code is `app/cache.py`, and the before/after numbers are in [`../loadtest/`](../loadtest/README.md).

| Question | Answer |
|---|---|
| Can it oversell? | No. Bookings lock the row in Postgres and never read the cache. The booking screen's seat counts skip it too |
| When is it cleared? | Right after a booking, a cancellation or a re-seed commits. A 5-minute expiry covers a clear that got lost |
| Old answer stored just after a clear? | Each clear raises a generation number, and an answer is stored only if the number is still the one seen before its database read |
| Redis is down or over its limit? | Requests use Postgres. After one failure Redis is left alone for 15 seconds, so visitors don't wait on its timeout |
| Which answers were cached? | Header `X-Cache: HIT`, `MISS` or `OFF`, and hit counts under `cache` in `/api/v1/status` |
| Why not a Python dictionary? | Faster, but each API copy would have its own, and a booking could only clear one of them |

Browsers may also keep a list for 30 seconds (`Cache-Control`, unchanged).
Upstash's free plan (checked 23 Dec 2026) is 500,000 commands a month, 250 MB and no card. A hit costs one command. A free
database with no requests for about 30 days is deleted after warning emails; the site then simply runs without the cache.

## Accounts and roles
| Who | May do |
|---|---|
| Visitor | Browse treks and prices. Booking needs a login |
| `USER` | Also: book, and see or cancel their own bookings. Nobody else can open them |
| `ADMIN` | Also: create and change treks, add departures, set seat counts, see and cancel any booking |
| Demo accounts | One of each role, made by the seed, with a public password (`app/demo.py`). The demo admin can only change seats and must leave 1 to 20 free. Demo bookings carry sample contact details, and only the newest 3 stay active |

- **Passwords:** bcrypt, 10 rounds, on two threads of its own, so a rush of logins doesn't hold up other requests.
  Accounts from before bcrypt have an Argon2 hash. It still works, and the next login replaces it.
- **Continue with Google** (`app/google.py`): the browser sends Google's signed ID token, the API checks signature, audience and expiry, and answers with our own JWT.
  Google users are rows in the same `users` table. When the owner of a Gmail or Workspace address logs in with Google, a password set earlier for that email stops working,
  because nobody ever checked who set it. A token from before that can still work until it expires (one day).
- **Access token:** a standard JWT for one day. The role is not in it but read from the database, so removing an admin works at once.
- **Refresh token:** in the API for longer sessions; the website doesn't use it. It works once, and only its hash is stored. If a used one comes back, it was copied, and that session ends.
- **A full admin** is never created by itself. Register, then run `docker compose exec api python -m app.make_admin you@example.com`. Render's free plan has no shell, so use
  Neon's SQL Editor there: `UPDATE users SET role = 'ADMIN' WHERE email = 'you@example.com';`
- Emails are not verified. Bookings from before accounts were needed have no owner, so only admins can open them.
- The seed runs at every start. It skips treks that an admin has changed.

## Rate limits
Per visitor and minute: 5 `POST`s to `/auth/*`, 20 `POST`s to `/bookings`. Then `429` with `Retry-After`. The code is `app/ratelimit.py`.

| Question | Answer |
|---|---|
| Why a sliding window? | With a counter that resets every minute, 5 tries at 10:00:59 and 5 more at 10:01:00 both pass. Here any 60 seconds hold 5 at most |
| Two API copies, or two requests at once? | They share one count in Redis, changed by a script that runs as one step |
| Redis is down? | Each API copy counts in its own memory, so sign-in is never open |
| Can a visitor fake another address? | The address comes from the header that the nearest proxy writes, not from what the visitor sends |
| Why are `GET`s free? | The site asks for a booking's status every 1.5 seconds, 40 times a minute. That must not end in a 429 |
| Weak spot | People behind one shared address (a college network) share the 5 tries |

An accepted request costs about 6 Redis commands of Upstash's 500,000 a month. A refused visitor costs none until the wait is over.

## Live updates
Seat counts change on every open page when anyone books, and a booking turns from PENDING to CONFIRMED by itself. The code is `app/live.py`
and `api/routes/live.py`; the browser side is `../lib/live.ts`. Messages: "Live updates" in `../API_CONTRACT.md`.

| Question | Answer |
|---|---|
| Why Redis Pub/Sub? | A visitor is connected to one container, but the change happens in another one or in the worker. Each container subscribes once and passes news on to its own visitors |
| Redis is down? | A container still tells its own visitors. With one container that is everybody |
| The socket is blocked, or the API restarts? | The page asks over HTTP as before: booking status every 1.5 s, seats every 15 s. While connected it asks only every 5 s and 60 s, in case a message got lost |
| Two bookings arrive in the wrong order? | Each seat change raises `departures.seats_version` under the row lock. The browser ignores an older version |
| Who sees a booking's status? | Only a socket that asked for that booking and passed the check of `GET /bookings/{id}`. Events hold no names, emails or phone numbers |
| Another website connects? | Refused. CORS doesn't cover WebSockets, so the server checks `Origin` against the same list |
| Several containers behind an AWS load balancer? | Works, without sticky sessions. A message every 25 s keeps the connection under the balancer's 60 s idle limit |

When a booking is made its seats are taken at once, so other visitors see the new count then, about two seconds before the worker confirms it.

Measured in a cloud sandbox, not on the live site, in a container of Render's free size (0.1 CPU, 512 MB): 200 open connections took about 10 MB,
and an update reached all of them within 10 ms of being published on the same machine. Over the internet the network adds its own delay.

Upstash: one command per seat change and one per confirmation. Pings are free. The connected page never makes the database work between bookings, except for
the 60-second check while a trek is open.

## Running it at $0 in production
`../render.yaml` is a ready Render blueprint: one free Docker web service running the API with the worker in-process, on Neon.
Render's pre-deploy command is paid-only, so `MIGRATE_ON_START=true` runs `alembic upgrade head && python -m app.seed` when the container starts. The seed rolls past departure dates forward a year, so the demo never runs out of trips.

Neon's free plan has 100 CU-hours a month, about 400 hours at the smallest size, so the database has to sleep when nobody is using it.
The embedded worker therefore stops polling after two quiet minutes and is woken in-process when a booking commits (plus one safety poll an hour).
Point uptime monitors at `/healthz`, which never touches the database, not `/readyz` or `/api/v1/status`.

## Status and SLO
`GET /api/v1/status` feeds the site's `/status` page: database, queue and worker health, p50/p95 of the last 1,000 requests
(in memory, resets on restart) and booking-to-confirmation time from existing booking rows. No metrics are written to Postgres, so it can still sleep.
Uptime history is measured from outside by UptimeRobot; see "Status page" in the root README.

## Layout
```
app/
  main.py               FastAPI app, CORS, request-id + JSON access log, embedded worker switch
  config.py             env settings (pydantic-settings)
  cache.py              Redis cache for the catalogue (optional)
  google.py             checks the token from Google's button
  demo.py               the two public demo accounts and their limits
  security.py           password hashing, access and refresh tokens
  live.py               live updates: open sockets, Redis Pub/Sub
  ratelimit.py          sliding-window limits (Redis, or memory without it)
  make_admin.py         gives an account the ADMIN role
  db.py  models.py      engine/session, SQLAlchemy models
  schemas.py            request/response models (match ../lib/types.ts)
  api/routes/           catalog.py  bookings.py  auth.py  admin.py  live.py  health.py  (../deps.py: who is asking)
  services/             catalog.py  bookings.py (locking, idempotency, pricing, confirm)
  messaging/            base.py (interface)  sqs_queue.py  postgres_queue.py
  worker.py             consumer loop, retries, DLQ, reconciler, graceful SIGTERM
  seed.py seed_data.json  demo catalogue (copied to ../lib/catalog.json for the cold-start fallback)
migrations/             Alembic
scripts/                localstack-init.sh (SQS queue + DLQ), index_benchmark.py (see ../docs/indexing.md)
tests/                  pytest against real Postgres (concurrency, idempotency, worker, DLQ, sign-in, roles) and Redis (cache, rate limits)
```

## Tests
```bash
docker compose up -d db redis
pip install -r requirements-dev.txt
DATABASE_URL=postgresql+psycopg://mounttrave:mounttrave@localhost:5432/mounttrave_test pytest -q
```

## Knobs for demos
`CONFIRM_DELAY_S` (how long PENDING lasts), `WORKER_FAILURE_RATE=0.3` (watch retries and the DLQ), `docker compose stop worker` (bookings queue up, then drain when it's back).
