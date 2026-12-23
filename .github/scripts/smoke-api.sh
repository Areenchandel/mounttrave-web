#!/usr/bin/env bash
# Runs mounttrave-api:local with Postgres, LocalStack SQS and the worker (backend/docker-compose.yml),
# then makes one booking and waits until the worker confirms it.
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
id=$(curl -fsS -X POST "$api/api/v1/bookings" -H 'Content-Type: application/json' \
  -H "Idempotency-Key: smoke-$(date +%s%N)" \
  -d "{\"journey_slug\":\"$slug\",\"departure_id\":\"$departure\",\"guests\":1,\"lead_name\":\"CI Smoke\",\"email\":\"ci@example.com\",\"phone\":\"+91 98765 43210\"}" |
  jq -r .id)

for _ in $(seq 30); do
  status=$(curl -fsS "$api/api/v1/bookings/$id" | jq -r .status)
  if [ "$status" = CONFIRMED ]; then echo "Booking $id on $departure: CONFIRMED"; exit 0; fi
  sleep 1
done
echo "Booking $id is still $status after 30 s" >&2
exit 1
