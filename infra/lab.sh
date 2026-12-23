#!/usr/bin/env bash
# MountTrave Kubernetes lab. Works in Git Bash (Windows), macOS and Linux; needs Docker and Git only.
#   bash infra/lab.sh help
set -euo pipefail
cd "$(dirname "$0")"
export MSYS_NO_PATHCONV=1 # stop Git Bash from rewriting arguments that start with "/"

KIND_VERSION=v0.33.0
KUBECTL_VERSION=v1.37.0
CLUSTER=mounttrave
NODE=$CLUSTER-control-plane
BRANCH=lab
RELEASE_FILE=infra/k8s/mounttrave/release.yaml
WORKTREE=.lab/worktree
export PATH="$PWD/.bin:$PATH"

say() { printf '\n\033[1m> %s\033[0m\n' "$*"; }
die() { printf '\nERROR: %s\n' "$*" >&2; exit 1; }
k() { kubectl --context "kind-$CLUSTER" "$@"; }

fetch() { curl -fsSL --retry 5 --retry-all-errors --connect-timeout 20 "$@"; }

download() { # url, sha256, target
  echo "Downloading $1"
  fetch "$1" -o "$3.tmp"
  echo "$2  $3.tmp" | sha256sum -c --quiet - || die "Checksum mismatch: $1"
  chmod +x "$3.tmp" && mv "$3.tmp" "$3"
}

tools() {
  local os arch ext="" file
  case "$(uname -s)" in
    MINGW* | MSYS* | CYGWIN*) os=windows ext=.exe ;;
    Darwin) os=darwin ;;
    *) os=linux ;;
  esac
  case "$(uname -m)" in arm64 | aarch64) arch=arm64 ;; *) arch=amd64 ;; esac
  mkdir -p .bin
  if [ ! -x ".bin/kind$ext" ]; then
    file=https://github.com/kubernetes-sigs/kind/releases/download/$KIND_VERSION/kind-$os-$arch
    download "$file" "$(fetch "$file.sha256sum" | cut -d' ' -f1)" ".bin/kind$ext"
  fi
  if ! command -v kubectl >/dev/null; then # Docker Desktop normally brings its own
    file=https://dl.k8s.io/release/$KUBECTL_VERSION/bin/$os/$arch/kubectl$ext
    download "$file" "$(fetch "$file.sha256")" ".bin/kubectl$ext"
  fi
}

need_docker() { docker info >/dev/null 2>&1 || die "Docker is not running. Open Docker Desktop, wait for 'Engine running', then try again."; }
exists() { docker container inspect "$NODE" >/dev/null 2>&1; }
running() { [ "$(docker container inspect -f '{{.State.Running}}' "$NODE" 2>/dev/null)" = true ]; }
need_lab() { need_docker; running || die "The lab is not running. Start it with: bash infra/lab.sh up"; tools; }

free_port_8000() { # the docker compose backend uses the same port
  if [ -n "$(docker ps -q --filter label=com.docker.compose.project=mounttrave)" ]; then
    say "Stopping the docker compose backend while the lab runs (its data is kept)"
    docker compose -p mounttrave stop
  fi
}

# --- Git: the "lab" branch is what ArgoCD deploys -------------------------------------------------
with_lab_branch() { # runs "$@" inside a temporary checkout of origin/lab, so your own files are not touched
  git worktree remove --force "$WORKTREE" 2>/dev/null || true
  git worktree prune
  git fetch -q origin main "$BRANCH"
  git worktree add -q --detach "$WORKTREE" "origin/$BRANCH"
  local code=0
  (cd "$WORKTREE" && "$@") || code=$?
  git worktree remove --force "$WORKTREE"
  return "$code"
}
push_lab() { git push -q origin "HEAD:refs/heads/$BRANCH"; }

update_from_main() { # brings new code from main, keeps the current release
  git merge-base --is-ancestor origin/main HEAD && return
  git merge -q -X ours --no-edit -m "Lab: update from main" origin/main
  push_lab
}

ensure_branch() {
  if git ls-remote --exit-code --heads origin "$BRANCH" >/dev/null; then
    with_lab_branch update_from_main
  else
    say "Creating the '$BRANCH' branch on GitHub from main"
    git fetch -q origin main
    git push -q origin "refs/remotes/origin/main:refs/heads/$BRANCH"
  fi
}

write_release() { # name, failure rate, latency, image tag ("" keeps the current one)
  sed -i.bak -e "s|^  name: .*|  name: $1|" -e "s|^  failureRate: .*|  failureRate: $2|" \
    -e "s|^  latencyMs: .*|  latencyMs: $3|" "$RELEASE_FILE"
  if [ -n "$4" ]; then sed -i.bak "s|^\(  image: .*:\).*|\1$4|" "$RELEASE_FILE"; fi
  rm -f "$RELEASE_FILE.bak"
  git add "$RELEASE_FILE"
  git commit -q -m "Lab: release $1"
  push_lab
  git --no-pager show --stat --format='%h %s' HEAD
}

revert_release() {
  local commit
  commit=$(git log -1 --format=%H -- "$RELEASE_FILE")
  case "$(git log -1 --format=%s "$commit")" in
    "Lab: release "*) ;;
    *) die "The last change is not a release, so there is nothing to undo." ;;
  esac
  git revert --no-edit "$commit" >/dev/null
  push_lab
  git --no-pager show --stat --format='%h %s' HEAD
}

# --- Kubernetes -----------------------------------------------------------------------------------
rollout() { k -n mounttrave get rollout mounttrave-api -o "jsonpath=$1" 2>/dev/null || true; }
wanted_release() { git show "origin/$BRANCH:$RELEASE_FILE" | sed -n 's/^  name: //p'; }

sync_now() { k -n argocd annotate application --all argocd.argoproj.io/refresh=normal --overwrite >/dev/null 2>&1 || true; }

wait_healthy() { # until every Application runs the newest commit of the lab branch and is Healthy
  local line="" last="" apps app seen commit ready i
  commit=$(git ls-remote origin "refs/heads/$BRANCH" | cut -f1)
  for i in $(seq 180); do
    # After a resume, ArgoCD may look at Git before all its parts are up, so ask again now and then.
    if [ $((i % 6)) = 0 ]; then sync_now; fi
    seen=$(k -n argocd get applications -o 'jsonpath={range .items[*]}{.status.sync.revision}{"\n"}{end}' 2>/dev/null | sort -u || true)
    apps=$(k -n argocd get applications -o 'jsonpath={range .items[*]}{.metadata.name}={.status.sync.status}/{.status.health.status} {end}' 2>/dev/null || true)
    line=${apps:-waiting for ArgoCD}
    if [ "$line" != "$last" ]; then echo "  $line"; last=$line; fi
    case "$apps" in *mounttrave=*) ready=yes ;; *) ready=no ;; esac
    if [ "$seen" != "$commit" ]; then ready=no; fi
    for app in $apps; do
      case "$app" in *=Synced/Healthy) ;; *) ready=no ;; esac
    done
    if [ "$ready" = yes ]; then return; fi
    sleep 5
  done
  die "Not everything is healthy after 15 minutes. Look at: kubectl get pods -A"
}

wait_api() { # Traefik can need a few seconds more to pick up its routes
  for _ in $(seq 60); do
    if curl -fsS -o /dev/null --max-time 5 http://localhost:8000/readyz 2>/dev/null; then return; fi
    sleep 2
  done
  die "The API does not answer on http://localhost:8000. See: bash infra/lab.sh status"
}

watch_release() {
  local want=${1:-} phase message line last="" i
  say "Watching the release (graphs: http://localhost:3001). Ctrl+C only stops watching."
  for i in $(seq 200); do
    if [ -n "$want" ] && [ "$(rollout '{.spec.template.metadata.labels.release}')" != "$want" ]; then
      if [ $((i % 10)) = 0 ]; then sync_now; fi
      line="ArgoCD is picking up the Git change..."
    elif [ "$(rollout '{.status.observedGeneration}')" != "$(rollout '{.metadata.generation}')" ]; then
      line="Argo Rollouts is starting..."
    else
      phase=$(rollout '{.status.phase}')
      message=$(rollout '{.status.message}')
      case "$message" in *Inconclusive*)
        echo "  $phase | $message"; analysis_result
        die "Prometheus had no numbers for the new version, so the release is on hold. Check that 'loadgen' and 'traefik' are Running (bash infra/lab.sh status), then undo it with: bash infra/lab.sh rollback" ;;
      esac
      line="$phase | canary gets $(rollout '{.status.canary.weights.canary.weight}')% of the traffic | $message"
      if [ "$phase" = Healthy ]; then
        echo "  $line"; say "Release '$(rollout '{.spec.template.metadata.labels.release}')' is live for everyone."; return
      elif [ "$phase" = Degraded ]; then
        echo "  $line"; analysis_result
        say "ROLLED BACK automatically: everyone is on the old version again."
        echo "Git still asks for the bad release. Undo it there too: bash infra/lab.sh rollback"; return
      fi
    fi
    if [ "$line" != "$last" ]; then echo "  $(date +%T)  $line"; last=$line; fi
    sleep 3
  done
  die "The release is still not finished. See: bash infra/lab.sh status"
}

analysis_result() {
  k -n mounttrave get analysisruns --sort-by=.metadata.creationTimestamp -o \
    'jsonpath={range .items[-1:].status.metricResults[*]}  check {.name}: {.phase}, last values {.measurements[*].value}{"\n"}{end}' || true
}

urls() {
  cat <<'T'

  API         http://localhost:8000/api/v1/docs
  ArgoCD      http://localhost:8090     what Git wants and what the cluster runs
  Grafana     http://localhost:3001     stable and canary side by side
  Prometheus  http://localhost:9090
T
}

# --- Commands -------------------------------------------------------------------------------------
cmd_up() {
  need_docker
  local gb=$(($(docker info -f '{{.MemTotal}}') / 1073741824))
  if [ "$gb" -lt 4 ]; then die "Docker has only $gb GB of memory. The lab needs about 4 GB."; fi
  tools
  free_port_8000
  ensure_branch
  if exists; then
    docker start "$NODE" >/dev/null
  else
    say "Creating the Kubernetes cluster (first time: downloads about 1 GB)"
    kind create cluster --config kind/cluster.yaml --wait 120s
  fi
  until k get --raw /readyz >/dev/null 2>&1; do sleep 2; done
  say "Installing ArgoCD"
  k apply --server-side --force-conflicts -k argocd/install >/dev/null
  k -n argocd rollout status deployment/argocd-repo-server --timeout 600s
  k -n argocd rollout status deployment/argocd-server --timeout 600s
  say "ArgoCD now installs everything else (a few minutes the first time) from the '$BRANCH' branch"
  k apply -f argocd/root.yaml >/dev/null
  sync_now
  wait_healthy
  wait_api
  say "The lab is ready"
  urls
}

cmd_release() {
  local kind=${1:-} tag=${2:-} name
  case "$kind" in good | bad | slow) ;; *) die "Use: release good [image-tag] | release bad | release slow" ;; esac
  need_lab
  local phase; phase=$(rollout '{.status.phase}')
  case "$phase" in Progressing | Paused) die "A release is already running. See it with: bash infra/lab.sh watch" ;; esac
  name="$kind-$(date +%m%d-%H%M%S)"
  say "Committing release '$name' to the '$BRANCH' branch"
  case "$kind" in
    good) with_lab_branch write_release "$name" 0 0 "$tag" ;;
    bad) with_lab_branch write_release "$name" 0.3 0 "" ;;
    slow) with_lab_branch write_release "$name" 0 900 "" ;;
  esac
  sync_now
  watch_release "$name"
}

cmd_rollback() {
  need_lab
  say "Reverting the last release in Git"
  with_lab_branch revert_release
  sync_now
  watch_release "$(wanted_release)"
}

cmd_status() {
  need_lab
  k -n argocd get applications
  echo
  echo "Release $(rollout '{.spec.template.metadata.labels.release}'): $(rollout '{.status.phase}') $(rollout '{.status.message}')"
  analysis_result
  echo
  k get pods -A
  echo
  docker stats --no-stream --format 'Lab memory: {{.MemUsage}}' "$NODE"
  urls
}

cmd_stop() { need_docker; docker stop "$NODE" >/dev/null; echo "Stopped. Memory is free again; 'bash infra/lab.sh up' resumes it."; }

cmd_delete() {
  need_docker; tools
  kind delete cluster --name "$CLUSTER"
  echo "Deleted. The '$BRANCH' branch on GitHub is still there."
}

case "${1:-help}" in
  up) cmd_up ;;
  release) shift; cmd_release "$@" ;;
  rollback) cmd_rollback ;;
  watch) need_lab; watch_release ;;
  status) cmd_status ;;
  stop) cmd_stop ;;
  delete) cmd_delete ;;
  *) cat <<'T'
bash infra/lab.sh <command>

  up                    start the lab (or resume it after "stop")
  release good [tag]    release a healthy version, optionally another image tag (sha-<commit>)
  release bad           release a version where 30 % of requests fail: it gets rolled back
  release slow          release a version that is 0.9 s slower: it gets rolled back
  rollback              undo the last release in Git
  watch                 follow the running release
  status                everything at a glance, with memory use
  stop                  free the memory, keep everything
  delete                remove the cluster
T
    ;;
esac
