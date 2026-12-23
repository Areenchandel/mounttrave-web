#!/usr/bin/env bash
# Runs mounttrave-api:local with Postgres, LocalStack SQS and the worker (backend/docker-compose.yml),
# then makes one booking while signed in, waits until the worker confirms it, follows a second one over the
# WebSocket, and checks the sign-in limit.
set -euo pipefail
cd "$(dirname "$0")/../../backend"
api=http://localhost:8000

finish() {
  code=$?
  if [ "$code" -ne 0 ]; then docker compose logs --tail 60 migrate sqs-init api worker; fi
  docker compose down -v >/dev/null 2>&1 || true
  exit "$code"
}
trap finish EXIT

docker compose up -d --no-build --quiet-pull --wait api
# Started separately: the worker has no healthcheck, and some Compose versions fail --wait on that.
docker compose up -d --no-build worker
curl -fsS "$api/readyz"; echo

read -r slug departure < <(curl -fsS "$api/api/v1/treks" |
  jq -r '[.items[] | .slug as $s | .departures[] | select(.seats_left > 0) | "\($s) \(.id)"][0]')
json='Content-Type: application/json'
account='{"name":"CI Smoke","email":"ci@example.com","password":"smoke-test-password"}'
token=$(curl -fsS -X POST "$api/api/auth/register" -H "$json" -d "$account" | jq -r .access_token)
auth="Authorization: Bearer $token"
id=$(curl -fsS -X POST "$api/api/v1/bookings" -H "$json" -H "$auth" \
  -H "Idempotency-Key: smoke-$(date +%s%N)" \
  -d "{\"journey_slug\":\"$slug\",\"departure_id\":\"$departure\",\"guests\":1,\"lead_name\":\"CI Smoke\",\"email\":\"ci@example.com\",\"phone\":\"+91 98765 43210\"}" |
  jq -r .id)

for _ in $(seq 30); do
  status=$(curl -fsS "$api/api/v1/bookings/$id" -H "$auth" | jq -r .status)
  if [ "$status" = CONFIRMED ]; then break; fi
  sleep 1
done
if [ "$status" != CONFIRMED ]; then echo "Booking $id is still $status after 30 s" >&2; exit 1; fi
echo "Booking $id on $departure: CONFIRMED"

code() { curl -s -o /dev/null -w '%{http_code}' "$@"; }
expect() { if [ "$2" != "$3" ]; then echo "$1: got $2, expected $3" >&2; exit 1; fi; echo "$1: $2"; }
expect "My bookings" "$(curl -fsS "$api/api/bookings" -H "$auth" | jq -r '.items[0].id')" "$id"
expect "Someone else's booking, not signed in" "$(code "$api/api/bookings/$id")" 404
expect "Admin route as a normal user" "$(code -X PATCH "$api/api/admin/departures/$departure" -H "$auth" -H "$json" -d '{"seats_total":50}')" 403
docker compose exec -T api python -m app.make_admin ci@example.com
expect "Admin route as an admin" "$(code -X PATCH "$api/api/admin/departures/$departure" -H "$auth" -H "$json" -d '{"seats_total":50}')" 200
docker compose exec -T api python - "$slug" "$departure" < ../.github/scripts/smoke-live.py
for _ in $(seq 5); do code -X POST "$api/api/auth/login" -H "$json" -d "$account" >/dev/null; done
expect "Too many sign-in requests in a minute" "$(code -X POST "$api/api/auth/login" -H "$json" -d "$account")" 429
