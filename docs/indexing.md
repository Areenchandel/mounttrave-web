# Database indexes: before and after

**"My bookings" got about 240 times faster (75 ms to 0.3 ms) on a test database with 500,000 bookings. The trek filters gained little**,
and the live site, with 11 trips, gains nothing you could notice yet.

| Query (as the API sends it) | Before | After | Data pages read | Why |
|---|---|---|---|---|
| My bookings: one user, newest 20 | 75.1 ms | **0.31 ms** | 11,725 → 192 | It read every booking. Now it jumps to one user's rows, already in date order |
| Treks: region + difficulty + season | 3.7 ms | 3.0 ms | 1,969 → 1,005 | The old index already found the region. The new one also skips wrong difficulties |
| Treks: destination + difficulty | 0.82 ms | 0.73 ms | 171 → 77 | Same reason |
| Treks: season only | 260 ms | 289 ms | 12,508 → 12,508 | **No index used.** Half of all treks match, so reading the whole table is right. The difference is noise |
| Look up an idempotency key | 0.05 ms | 0.05 ms | 4 → 4 | It already had a unique index: `key` is the primary key |

Measured on 23 December 2026 in a cloud sandbox with Postgres 16 in Docker: **made-up data** (50,000 treks in 300 places, 20,000 users, 500,000 bookings),
one CPU per query, everything already in memory, median of 15 runs. Times differ on another computer; the page counts hardly do.

## What was added (migration `0003`)
| Index | For |
|---|---|
| `bookings (user_id, created_at)` | "My bookings, newest first" |
| `journeys (destination_slug, difficulty)` | Trek filters. It replaces the index on `destination_slug` alone, which it covers |
| `users (email)`, unique | Login, and one account per email |
| `refresh_tokens (token_hash)`, unique, plus `user_id` and `family_id` | Finding and ending sessions |

## Where this differs from "one index on (region, difficulty, season)"
- **Region** is a column of `destinations`, not of the trek, and one index can't cover two tables. Postgres finds the few places of a region first,
  then uses the index on each place.
- **Season** is a list, because a trek can run in several seasons. Adding it to the index was tried: a normal index gave the same page
  count, and a special one for lists (GIN) read fewer pages but was no faster. So it was left out: every index makes writes slower.
- **The query had to change too.** Difficulty used to be `LIKE '%Easy%'`, and an index can't help a search that starts with `%`. With the old query
  Postgres ignored the new index. Now the API sends the exact values: `IN ('Easy', 'Easy–Moderate')`.

## Run it yourself
In Git Bash, inside `backend/`, with Docker Desktop running. It takes about a minute, uses its own database and deletes it afterwards. It refuses to run on any server but your own.
```bash
docker compose up -d --build
docker compose run --rm benchmark
```

## For interviews
- **How do you know an index is used?** `EXPLAIN (ANALYZE, BUFFERS)` shows the plan, the time and the pages read. The script runs it on the API's real queries.
- **Why does the column order matter?** `(user_id, created_at)` is like a phone book sorted by surname, then first name. It finds one user and their
  bookings are already in date order. The other way round, it would have to look through everybody's.
- **Why not index everything?** Each index takes space and slows down every insert. If a filter matches half of the table, Postgres skips the index anyway.
- **On a big live table?** `CREATE INDEX CONCURRENTLY`, so bookings aren't blocked while it is built.
