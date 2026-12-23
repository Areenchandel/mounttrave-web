# Load tests: what Redis changed

**On a container the size of the free Render plan, the API went from about 5 to 8-10 requests a second** before getting
slow. "Slow" means the slowest 5 % of requests (p95) took over half a second.

| Measured in a cloud sandbox, not on the live site | Without Redis | With Redis |
|---|---|---|
| **0.1 CPU, 512 MB (Render free size)** | | |
| Typical answer (median) at 4 requests/s | 11 ms | 4.5 ms |
| Slowest 5 % (p95) at 4 requests/s | 233 ms | 143 ms |
| p95 at 6 requests/s | 2,399 ms (too slow) | 269 ms |
| p95 at 10 requests/s | not tried, already failing at 6 | 280 ms |
| Highest rate that stayed under 500 ms | **about 5/s** | **8-10/s** |
| **1 CPU, 512 MB** | | |
| Median at 60 requests/s | 9.5 ms | 3.7 ms |
| p95 at 60 requests/s | 13.2 ms | 7.5 ms |

How to read it honestly:
- 23 Dec 2026, k6 2.4.0, one API process, Postgres 16 and Redis 8 next to it on the same machine. "Without" is the code before
  this change. 90 % of the requests are cacheable, 10 % are live seat counts that always go to Postgres.
- 0.1 CPU rows: three containers per version, 30 seconds each, and the table shows the middle result. Results move a lot at this
  size. Runs that stayed under 500 ms: without Redis, 5/s in 2 of 3 and 6/s in 0 of 3; with Redis, 8/s in 3 of 3, 9/s in 1 of 3 (the
  cache expired during those runs), 10/s in 5 of 6 and 12/s in 0 of 3. The 1 CPU rows are one 15-second run each.
- About 99 % of cacheable requests were hits, because the same pages are asked for again and again. A quiet site gets fewer.
- **The live site was not load tested**, because it runs on free plans. There, Neon is reached over a network, so skipping it may
  save more than here, but Upstash is also a network trip. Those are expectations, not measurements.
- What limits the small container is CPU. Redis helps because a hit skips the queries *and* building the JSON.

## Bookings stay correct
`last-seats.js` sends 60 buyers after a trip with 15 seats while other visitors reload the cached list. Result: 15 accepted, 45 told
"sold out", 0 seats left in Postgres and in the cached list. `backend/tests/test_cache.py` covers the harder cases: Redis down, a lost
clear, and an old answer arriving after a booking.

## Run it yourself
In Git Bash, inside `backend/`, with Docker Desktop running and the Kubernetes lab stopped (both use port 8000).

```bash
# 1. Small API container, with Redis
API_CPUS=0.1 docker compose up -d --build
RATE=8 docker compose run --rm k6 run browse.js

# 2. Same container size, without Redis
REDIS_URL= API_CPUS=0.1 docker compose up -d
RATE=8 docker compose run --rm k6 run browse.js

# 3. Normal size, without the booking limit (20 a minute per visitor: k6 is one visitor), then the booking test
RATE_LIMIT_BOOKINGS_PER_MIN=0 docker compose up -d
docker compose run --rm k6 run last-seats.js
docker compose run --rm migrate python -m app.seed --reset     # deletes ALL local bookings and refills the seats
docker compose up -d     # limit on again
```

After each `up`, wait a minute and ignore the first run: a freshly started API is slower. A red ✗ next to `http_req_duration` means p95 was over 500 ms.
The scripts refuse to run against the live site.

## For interviews
- **Why Redis?** Hundreds of visitors ask for the same trek list, and it only changes when someone books.
- **How do you keep it correct?** Postgres decides every booking with a row lock. The cache is only for showing lists, and it is cleared
  right after each booking.
- **What if Redis dies?** The site gets slower, not broken. That is tested.
- **How did you prove it?** Same test, same container size, before and after, using p95 instead of the average, because an average
  hides the slow requests.
- **What is an open model?** k6 sends 8 requests every second even when the API is slow, as real visitors would.
- **What would you do next?** When a popular entry is cleared, several requests may rebuild it at once ("cache stampede"). At this size that
  is harmless; with more traffic I would let one request rebuild it while the others wait.
