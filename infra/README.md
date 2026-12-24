# infra/ — local Kubernetes lab ($0)

A small copy of a production release pipeline that runs on a laptop: a Git commit is deployed by ArgoCD, released to 20 % of
the traffic first, judged on real metrics, and rolled back automatically when it is bad. The live site (Vercel + Render) needs
nothing in this folder.

```
git push (lab branch) -> ArgoCD -> Argo Rollouts: 20 % -> 50 % -> 100 %
                                      |  every 10 s: Prometheus, are errors < 5 % and p95 < 0.5 s for the new version?
                                      +-- no, 3 times -> back to 0 %, old version keeps running
```

## Run it
Needs Docker Desktop (about 4 GB of free memory for Docker) and Git. On Windows use Git Bash, from the repo root:

| Command | What it does |
|---|---|
| `bash infra/lab.sh up` | Starts everything, or resumes it after `stop`. The first run downloads about 3 GB |
| `bash infra/lab.sh release good` | Healthy version: 20 % → 50 % → everyone, in about 2.5 minutes |
| `bash infra/lab.sh release bad` | 30 % of its requests fail: rolled back in about a minute |
| `bash infra/lab.sh release slow` | 0.9 s slower: rolled back in about a minute |
| `bash infra/lab.sh rollback` | Reverts the last release in Git |
| `bash infra/lab.sh status` / `watch` | Everything at a glance, with memory use / follow a release |
| `bash infra/lab.sh stop` / `delete` | Free the memory but keep everything (`up` resumes it in about a minute) / remove the cluster |

| Open | Address |
|---|---|
| API (same port as docker compose, so `npm run dev` with `.env.local` works against the lab) | http://localhost:8000/api/v1/docs |
| ArgoCD (view only, no login) | http://localhost:8090 |
| Grafana, stable and canary side by side (no login) | http://localhost:3001 |
| Prometheus | http://localhost:9090 |

The ports are open on this PC only (`127.0.0.1`).

## What is in it
| Folder | What | Tool in one line |
|---|---|---|
| `kind/` | One-node cluster | **kind** runs Kubernetes inside a Docker container |
| `argocd/` | ArgoCD, and one `Application` per part below ("app of apps") | **ArgoCD** makes the cluster match Git |
| `k8s/mounttrave/` | Helm chart: API `Rollout`, worker, Postgres, migrations, traffic generator, `AnalysisTemplate` | **Helm** fills in the templates |
| `rollouts/` | Argo Rollouts controller | **Argo Rollouts** releases step by step and rolls back |
| `traefik/` | Ingress | **Traefik** splits the traffic and counts errors and latency per version |
| `monitoring/` | Prometheus, SLO alert rule, Grafana dashboard | **Prometheus** stores the metrics, **Grafana** draws them |
| `terraform/` | Not part of the Kubernetes lab: SQS queue, DLQ and IAM roles on LocalStack ([README](terraform/README.md)) | **Terraform** creates cloud resources from code |
| `aws/` | Not part of the lab either: the backend on real AWS, with EC2, RDS, SQS and CloudFront ([README](aws/README.md)) | **Terraform**, run by `aws.sh` |

## Design decisions
- **A separate `lab` branch.** ArgoCD follows `lab`, not `main`, so practising releases never redeploys the live site
  (`vercel.json` skips that branch, and Render only follows `main`). `lab.sh up` creates it and merges `main` into it. A release is one commit to
  `k8s/mounttrave/release.yaml`.
- **Metrics come from Traefik, not from the app.** Every request is counted outside the API, including the ones the API can't answer, and
  production code did not have to change.
- **The bad version passes its health checks on purpose.** Kubernetes alone would have released it to everyone. Failures are injected by
  `k8s/mounttrave/files/chaos.py`, which exists only in the lab.
- **No traffic means no release.** With no metrics the result is "inconclusive" and the release stops, instead of passing unseen.
- **An automatic rollback does not change Git.** After it, ArgoCD shows `Degraded`: Git still asks for the bad version. `rollback` reverts that commit.
- **Small on purpose:** one node, no Prometheus operator, no SSO, 6 h of metrics, and the Postgres queue instead of LocalStack.
- **Official manifests are copied into the repo** (`upstream-*.yaml`, unchanged). ArgoCD rebuilds every app on each commit, and downloading
  them again each time failed on a slow connection.
