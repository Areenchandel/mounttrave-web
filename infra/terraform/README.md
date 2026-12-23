# infra/terraform: the booking queue as code ($0)

Terraform creates the message queue between the API and the worker, with a dead-letter queue and one IAM role per program.
It runs against **LocalStack**, a fake AWS inside Docker: no AWS account, no card, no bill.

```
API --(role: send)--> booking-events --(role: receive, delete)--> worker --> booking CONFIRMED
                            |
                            +-- 5 failed attempts --> booking-events-dlq (kept 14 days for a person to check)
```

## Run it
Needs Docker Desktop. On Windows use Git Bash, from the repo root. Stop the Kubernetes lab first (same port).

| Command | What it does |
|---|---|
| `bash infra/terraform/tf.sh up` | `terraform apply`, then starts the backend on the new queues. The first run downloads the Terraform image and a 170 MB AWS plugin |
| `bash infra/terraform/tf.sh booking` | Makes one booking and waits until the worker confirms it |
| `bash infra/terraform/tf.sh fail` | Breaks the worker on purpose; after 5 attempts the message is in the dead-letter queue |
| `bash infra/terraform/tf.sh permissions` | Asks IAM what each role may do |
| `bash infra/terraform/tf.sh plan` | Shows what would change. Edit `max_attempts` in `modules/booking-queue/variables.tf` and try it |
| `bash infra/terraform/tf.sh destroy` / `stop` | Removes what Terraform made / stops the containers |

LocalStack forgets everything when it restarts. Run `up` again: Terraform sees that the queues are missing and makes them again.
To go back to the normal local backend: `docker compose up -d` in `backend/`.

## Files
| File | What |
|---|---|
| `main.tf` | Connects to LocalStack and calls the module |
| `modules/booking-queue/` | The queues (`queues.tf`) and the roles (`iam.tf`). Nothing in it is specific to LocalStack |
| `tests/` | `terraform test`: 5 attempts, 14 days, no wildcard permissions |
| `compose.yml` | Runs Terraform in Docker, in place of the script that normally makes the queues |
| `.terraform.lock.hcl` | Exact plugin version and checksums |

CI checks the format, validates, runs the tests, scans with Checkov and Trivy, then applies the code to LocalStack and sends a real booking through it.

## What this does and does not manage
- **Production is not made by Terraform.** The live site runs on Vercel, Render and Neon, was set up by hand, and uses a Postgres table as its queue.
- **It has never been applied to real AWS.** `main.tf` only accepts LocalStack addresses, uses fake keys and only allows account `000000000000`.
- **The roles are created and checked, not enforced.** Free LocalStack lets every call through. `permissions` asks its policy simulator instead,
  and the local containers use fake keys, not these roles.
- **LocalStack is pinned to 4.14**, which runs without an account. Newer versions need a login token.

## Design decisions
- **A module.** The queue design is separate from where it runs. Real AWS would need a second small `main.tf` with a normal provider block and remote state.
- **State stays on this computer** (`terraform.tfstate`, ignored by Git), because it describes this computer's LocalStack. A team would keep it in S3 with locking.
- **The worker may also send.** It publishes a booking again when it has been stuck in PENDING for over a minute.
- **The normal local backend still uses a small script** for its queues, so starting it does not need the plugin download.
