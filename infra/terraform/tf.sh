#!/usr/bin/env bash
# Runs the MountTrave backend on queues made by Terraform, on this computer, for free.
# Works in Git Bash (Windows), macOS and Linux; needs Docker only.   bash infra/terraform/tf.sh help
set -euo pipefail
cd "$(dirname "$0")/../../backend"
export MSYS_NO_PATHCONV=1 # stop Git Bash from rewriting arguments that start with "/"

say() { printf '\n\033[1m> %s\033[0m\n' "$*"; }
die() { printf '\nERROR: %s\n' "$*" >&2; exit 1; }
dc() { docker compose -f docker-compose.yml -f ../infra/terraform/compose.yml "$@"; }
terraform() { dc run --rm sqs-init "$@"; }
check() { dc exec -T api python - "$1" < ../infra/terraform/check_booking.py; }

need_docker() { docker info >/dev/null 2>&1 || die "Docker is not running. Open Docker Desktop, wait for 'Engine running', then try again."; }
need_api() { [ -n "$(dc ps -q --status running api)" ] || die "The backend is not running. Start it with: bash infra/terraform/tf.sh up"; }

case "${1:-help}" in
  up)
    need_docker
    if [ -n "$(docker ps -q --filter name=mounttrave-control-plane)" ]; then
      die "The Kubernetes lab is using the same port. Stop it first: bash infra/lab.sh stop"
    fi
    say "Starting LocalStack, the fake AWS"
    dc up -d --wait localstack
    say "terraform apply"
    terraform apply -input=false -auto-approve
    say "Starting the API and the worker"
    dc up -d --build --wait api
    dc up -d --no-deps worker
    say "Ready. Now try: bash infra/terraform/tf.sh booking"
    ;;
  plan)
    need_docker
    dc up -d --wait localstack
    terraform plan -input=false
    ;;
  booking)
    need_docker; need_api
    say "Making one booking and waiting for the worker to confirm it"
    check confirmed
    ;;
  fail)
    need_docker; need_api
    trap 'say "Repairing the worker"; dc up -d --no-deps worker' EXIT
    say "Breaking the worker on purpose, then making one booking (about a minute and a half)"
    WORKER_FAILURE_RATE=1 dc up -d --no-deps worker
    check dead-letter
    ;;
  permissions)
    need_docker
    dc up -d --wait localstack
    say "Asking IAM what each role may do on the booking queue"
    dc exec -T localstack sh -s <<'SH'
for role in api worker; do
  for action in SendMessage GetQueueAttributes ReceiveMessage DeleteMessage ChangeMessageVisibility PurgeQueue; do
    answer=$(awslocal iam simulate-principal-policy --action-names "sqs:$action" \
      --policy-source-arn "arn:aws:iam::000000000000:role/booking-events-$role" \
      --resource-arns arn:aws:sqs:ap-south-1:000000000000:booking-events \
      --query 'EvaluationResults[0].EvalDecision' --output text) || exit 1
    if [ "$answer" = allowed ]; then answer=yes; else answer=no; fi
    printf '%-7s %-24s %s\n' "$role" "$action" "$answer"
  done
done
SH
    ;;
  destroy)
    need_docker
    dc up -d --wait localstack
    terraform destroy -input=false -auto-approve
    ;;
  stop)
    need_docker
    dc stop
    ;;
  *)
    cat <<'HELP'
bash infra/terraform/tf.sh <command>
  up           create the queues and roles with Terraform, then start the backend on them
  plan         show what Terraform would change, without changing anything
  booking      prove it works: one booking goes through the queue and is confirmed
  fail         break the worker on purpose and watch the booking land in the dead-letter queue
  permissions  ask IAM what each role is allowed to do
  destroy      remove everything Terraform made
  stop         stop the containers (bookings are kept)
HELP
    ;;
esac
