#!/usr/bin/env bash
# Runs mounttrave-web:local and checks that nginx serves the site.
set -euo pipefail
name=mounttrave-web-smoke
trap 'docker rm -f "$name" >/dev/null' EXIT
docker run -d --name "$name" -p 8080:8080 mounttrave-web:local >/dev/null
curl -fsS --retry 10 --retry-delay 1 --retry-all-errors http://localhost:8080/healthz; echo
for path in / /login/ /signup/ /bookings/ /admin/ /status/ /architecture/; do
  curl -fsS "http://localhost:8080$path" | grep MountTrave >/dev/null
  echo "$path OK"
done
