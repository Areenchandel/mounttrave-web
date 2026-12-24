#!/usr/bin/env bash
# Runs the MountTrave backend on AWS. Made for AWS CloudShell, the terminal inside the AWS website: it is already
# signed in, so no access keys are needed.   bash infra/aws/aws.sh help
set -euo pipefail
cd "$(dirname "$0")"

export AWS_REGION=${AWS_REGION_OVERRIDE:-ap-south-1} AWS_PAGER="" CHECKPOINT_DISABLE=1
export AWS_DEFAULT_REGION=$AWS_REGION TF_VAR_region=$AWS_REGION
export TF_DATA_DIR=/tmp/mounttrave-terraform # CloudShell's home folder is too small for the AWS plugin
settings=$HOME/.mounttrave-alert-email
source_image=ghcr.io/areenchandel/mounttrave-api # public, built and tested by CI
terraform_version=1.17.3
terraform_sha256=c020da3e2b9e6ab1484119034bfe4233aa2b1669fc10e2455edded020ccd0510

say() { printf '\n\033[1m> %s\033[0m\n' "$*"; }
die() { printf '\nERROR: %s\n' "$*" >&2; exit 1; }
confirm() { # confirm <word> <question>
  local answer
  read -r -p "$2 Type $1 to go on: " answer
  [ "$answer" = "$1" ] || die "Stopped. Nothing was changed."
}

account() { aws sts get-caller-identity --query Account --output text; }
free_tier() { aws freetier "$@" --region us-east-1; }

tf() {
  if ! command -v terraform >/dev/null; then
    PATH=/tmp/mounttrave-bin:$PATH
    if [ ! -x /tmp/mounttrave-bin/terraform ]; then
      echo "Downloading Terraform"
      mkdir -p /tmp/mounttrave-bin
      curl -fsSLo /tmp/terraform.zip \
        "https://releases.hashicorp.com/terraform/$terraform_version/terraform_${terraform_version}_linux_amd64.zip"
      echo "$terraform_sha256  /tmp/terraform.zip" | sha256sum -c --quiet
      unzip -qo /tmp/terraform.zip terraform -d /tmp/mounttrave-bin
    fi
  fi
  terraform "$@"
}

tf_init() { tf init -input=false -lockfile=readonly -reconfigure -backend-config="bucket=$bucket" -backend-config="region=$AWS_REGION" >/dev/null; }

load() { # for commands that need what `up` made
  bucket=mounttrave-terraform-$(account)
  aws s3api head-bucket --bucket "$bucket" >/dev/null 2>&1 || die "Nothing here yet. Start with: bash infra/aws/aws.sh up"
  tf_init
  local out
  out=$(tf output -json)
  api_url=$(jq -r '.api_url.value // empty' <<< "$out")
  repository=$(jq -r '.image_repository.value // empty' <<< "$out")
  server=$(jq -r '.server_id.value // empty' <<< "$out")
  database=$(jq -r '.database_id.value // empty' <<< "$out")
  [ -n "$api_url" ] || die "The last 'up' did not finish. Run it again: bash infra/aws/aws.sh up"
}

check() {
  say "Your AWS account"
  local plan
  plan=$(free_tier get-account-plan-state --output json) || die "AWS did not say which plan this account is on. Nothing was changed."
  plan_type=$(jq -r .accountPlanType <<< "$plan")
  jq -r '"Plan:          \(.accountPlanType) (\(.accountPlanStatus))",
         "Credits left:  \(if .accountPlanRemainingCredits then "$\(.accountPlanRemainingCredits.amount)" else "not shown" end)",
         "Plan ends:     \(.accountPlanExpirationDate // "no end date")"' <<< "$plan"
  say "AWS tasks that give extra credits"
  free_tier list-account-activities --output json |
    jq -r '.activities[] | "\(.status)\t$\(.reward.credit.amount // "?")\t\(.title)"' || echo "(AWS did not return the list)"
}

deploy() {
  local tag=${1:-}
  if [ -z "$tag" ]; then tag=sha-$(git ls-remote https://github.com/areenchandel/mounttrave-web refs/heads/main | cut -f1); fi
  [[ $tag == sha-* ]] || tag=sha-$tag
  [[ $tag =~ ^sha-[0-9a-f]{40}$ ]] || die "'$tag' is not a full commit id."

  if ! aws ecr describe-images --repository-name "${repository#*/}" --image-ids "imageTag=$tag" >/dev/null 2>&1; then
    say "Copying the tested image $tag into ECR"
    docker pull --quiet "$source_image:$tag" || die "There is no image for this commit. CI publishes one a few minutes after each merge."
    docker tag "$source_image:$tag" "$repository:$tag"
    aws ecr get-login-password | docker login --username AWS --password-stdin "${repository%%/*}" 2>/dev/null
    docker push --quiet "$repository:$tag"
    docker rmi "$source_image:$tag" "$repository:$tag" >/dev/null
  fi

  say "Waiting for the server to report in"
  local online=""
  for _ in $(seq 60); do
    online=$(aws ssm describe-instance-information --filters "Key=InstanceIds,Values=$server" \
      --query 'InstanceInformationList[0].PingStatus' --output text)
    if [ "$online" = Online ]; then break; fi
    sleep 5
  done
  [ "$online" = Online ] || die "The server did not report in. If it is stopped: bash infra/aws/aws.sh start"

  say "Starting $tag on the server"
  local files command
  files=$(tar -cz -C server deploy.sh compose.yml nginx.conf | base64 | tr -d '\n')
  command="mkdir -p /opt/mounttrave && echo $files | base64 -d | tar -xz --no-same-owner -C /opt/mounttrave && bash /opt/mounttrave/deploy.sh $repository $tag $AWS_REGION"
  run_on_server "$command"

  say "Checking from the internet"
  for _ in $(seq 60); do
    if curl -fsS --max-time 10 "$api_url/readyz" 2>/dev/null; then
      printf '\n\nThe API is live:  %s\nFor the website:  NEXT_PUBLIC_API_URL=%s/api/v1\n' "$api_url" "$api_url"
      return
    fi
    sleep 10
  done
  die "The server is running, but $api_url does not answer yet. CloudFront can need 15 minutes the first time. Try: bash infra/aws/aws.sh status"
}

run_on_server() {
  local id status=Pending
  id=$(aws ssm send-command --instance-ids "$server" --document-name AWS-RunShellScript \
    --parameters "$(jq -n --arg c "$1" '{commands: [$c]}')" --query Command.CommandId --output text)
  while [[ $status =~ ^(Pending|InProgress|Delayed)$ ]]; do
    sleep 3
    status=$(aws ssm get-command-invocation --command-id "$id" --instance-id "$server" --query Status --output text 2>/dev/null || echo Pending)
  done
  aws ssm get-command-invocation --command-id "$id" --instance-id "$server" --query StandardOutputContent --output text
  if [ "$status" != Success ]; then
    aws ssm get-command-invocation --command-id "$id" --instance-id "$server" --query StandardErrorContent --output text >&2
    die "The server answered: $status"
  fi
}

case "${1:-help}" in
  check) check ;;

  up)
    check
    cat <<'COST'

This uses about $31 of credits a month while it runs, in Mumbai:
  server $8.18 + its disk $1.46 + public address $3.65 + database $15.33 + its disk $2.62
COST
    if [ "$plan_type" = FREE ]; then
      echo "You are on the Free plan, so AWS can't charge your card."
    else
      echo "WARNING: you are on the PAID plan. When the credits are gone, AWS charges your card."
    fi
    confirm yes "Create it?"

    email=$(cat "$settings" 2>/dev/null || true)
    if [ -z "$email" ]; then
      read -r -p "Email address for cost warnings and alarms: " email
      [[ $email == *@*.* ]] || die "That is not an email address."
      echo "$email" > "$settings"
    fi
    export TF_VAR_alert_email=$email

    bucket=mounttrave-terraform-$(account)
    if ! aws s3api head-bucket --bucket "$bucket" >/dev/null 2>&1; then
      say "Making a private S3 bucket for Terraform's state"
      aws s3api create-bucket --bucket "$bucket" --create-bucket-configuration "LocationConstraint=$AWS_REGION" >/dev/null
    fi
    say "Creating everything (about 20 minutes; press a key now and then, or CloudShell goes to sleep)"
    tf_init
    tf apply -input=false -auto-approve
    load
    deploy
    ;;

  deploy) load; deploy "${2:-}" ;;

  status)
    check
    load
    say "On AWS"
    echo "Server:    $(aws ec2 describe-instances --instance-ids "$server" --query 'Reservations[0].Instances[0].State.Name' --output text)"
    echo "Database:  $(aws rds describe-db-instances --db-instance-identifier "$database" --query 'DBInstances[0].DBInstanceStatus' --output text)"
    echo "API:       $api_url"
    curl -sS --max-time 15 "$api_url/readyz" || true
    echo
    ;;

  logs) aws logs tail /mounttrave --since "${2:-15m}" --format short ;;

  stop)
    load
    aws ec2 stop-instances --instance-ids "$server" >/dev/null
    aws rds stop-db-instance --db-instance-identifier "$database" >/dev/null
    echo "Stopping. The data is kept, and only the disks still cost about \$4 a month."
    echo "AWS starts a stopped database again after 7 days, so for longer breaks run stop once a week, or destroy."
    ;;

  start)
    load
    say "Starting the database, then the server (about 10 minutes)"
    aws rds start-db-instance --db-instance-identifier "$database" >/dev/null || echo "(the database was not stopped)"
    aws rds wait db-instance-available --db-instance-identifier "$database"
    aws ec2 start-instances --instance-ids "$server" >/dev/null
    aws ec2 wait instance-status-ok --instance-ids "$server"
    curl -fsS --retry 20 --retry-delay 5 --retry-all-errors "$api_url/readyz" && printf '\nLive: %s\n' "$api_url"
    ;;

  destroy)
    bucket=mounttrave-terraform-$(account)
    aws s3api head-bucket --bucket "$bucket" >/dev/null 2>&1 || die "Nothing to delete."
    echo "This deletes everything on AWS, INCLUDING ALL USERS AND BOOKINGS in the AWS database. There is no way back."
    confirm delete "Delete it all?"
    tf_init
    TF_VAR_alert_email=$(cat "$settings" 2>/dev/null || echo nobody@example.com) tf destroy -input=false -auto-approve
    aws s3 rb --force "s3://$bucket" >/dev/null
    echo "Everything is gone, and nothing costs money any more."
    ;;

  *)
    cat <<'HELP'
bash infra/aws/aws.sh <command>      (in AWS CloudShell, region Mumbai)
  check          your plan, the credits left, and which AWS tasks give more. Changes nothing
  up             create everything and start the API. Shows the cost and asks first. Safe to run again
  deploy [id]    put the newest version (or a given commit) on the server
  status         is it running, and how many credits are left
  logs [1h]      what the API and the worker wrote in the last 15 minutes, or longer
  stop / start   pause it to save credits, and go on later. The data is kept
  destroy        delete everything, including the data. Asks first
HELP
    ;;
esac
