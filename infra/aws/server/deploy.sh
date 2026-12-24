#!/bin/bash
# Runs on the server, sent there by `aws.sh deploy`:  deploy.sh <image repository> <tag> <region>
set -euo pipefail
cd "$(dirname "$0")"
umask 077 # .env holds secrets
export AWS_DEFAULT_REGION=$3

cloud-init status --wait >/dev/null || { echo "setup.sh failed, see /var/log/cloud-init-output.log" >&2; exit 1; }

aws ssm get-parameters-by-path --path /mounttrave/env --with-decryption --output json |
  jq -r '.Parameters[] | "\(.Name | split("/") | last)=\(.Value)"' > .env
printf 'API_IMAGE=%s:%s\nGIT_COMMIT=%s\n' "$1" "$2" "${2#sha-}" >> .env

aws ecr get-login-password | docker login --username AWS --password-stdin "${1%%/*}" 2>/dev/null
docker compose pull --quiet
docker compose run --rm migrate
docker compose up -d --wait --remove-orphans
docker image prune -af >/dev/null
docker compose ps --format 'table {{.Service}}\t{{.Status}}'
