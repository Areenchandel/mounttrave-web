# infra/ — local DevOps lab ($0)

Everything here runs on your laptop or in CI. Nothing in this folder is needed by the live site
(Vercel frontend + free-tier backend), so the lab can change freely without touching production.

| Folder | What goes here | Step |
|---|---|---|
| `kind/` | `kind` cluster config + one-command `up.sh` (cluster, ingress, LocalStack, Postgres) | 3 |
| `k8s/` | Helm chart for the API and worker (Deployment/Rollout, Service, HPA, PDB, ConfigMap) | 3 |
| `argocd/` | ArgoCD install + `Application` pointing at `k8s/` (GitOps) | 3 |
| `rollouts/` | Argo Rollouts canary strategy + Prometheus `AnalysisTemplate` (auto-rollback on errors/latency) | 3 |
| `monitoring/` | kube-prometheus-stack values, Grafana dashboards, SLO alert rules | 3 |
| `terraform/` | SQS queue + DLQ, IAM, S3 — applied to LocalStack (`tflocal`), validated in CI with Checkov | 3 |

The backend's own `backend/docker-compose.yml` stays the quickest way to run the app; the lab adds
Kubernetes, GitOps and observability on top of the same image.
