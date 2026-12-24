# Design decisions

Each decision says what the problem was, what was chosen, what it costs, and when to choose differently.

## 1. Free hosting for the live site, Kubernetes on a laptop
- **Problem:** the site has to stay online at no cost, but the project should also show Kubernetes release work.
- **Decision:** the live site runs on Vercel, Render and Neon. The Kubernetes lab runs locally, in Docker.
- **Why:** the same design on AWS would cost about $246 a month ([cost.md](cost.md)). A site with a few visitors doesn't need it.
- **What it costs:** production has no canary releases. Render moves all traffic to a new version at once.
- **Change it when:** the site earns money or needs more than one server.

## 2. A Postgres table as the live queue, SQS locally
- **Problem:** confirming a booking is slow work, so a worker does it after the guest has an answer. That needs a queue.
- **Decision:** production uses a `jobs` table in the same database. Docker Compose uses SQS on LocalStack. One interface
  (`backend/app/messaging/base.py`) covers both, and `QUEUE_URL` picks one.
- **Why:** the booking and its job are saved in one transaction, so there is never a booking without a job. It is also one service fewer to run.
- **What it costs:** the queue adds load to the database, and SQS would handle far more messages.
- **With SQS** the message is sent after the save, so a crash in between could lose it. The worker therefore sends it again
  for any booking that has been PENDING for over a minute.

## 3. A row lock for seats, and a key for retries
- **Problem:** two people can want the last seat, and one person can press "Book" twice.
- **Decision:** the API locks the departure row (`SELECT ... FOR UPDATE`) before it checks the seats. Every booking also carries an
  `Idempotency-Key`; a second request with the same key gets the first booking back.
- **Why:** the database decides, so it stays correct with several API servers. A `CHECK (seats_left >= 0)` rule backs it up.
- **What it costs:** bookings for the *same* departure wait for each other. Other departures are not affected.

## 4. The worker runs inside the API container in production
- **Problem:** Render's free plan gives 750 hours a month, enough for one service that never stops (744 hours), not two.
- **Decision:** `WORKER_EMBEDDED=true` starts the worker inside the API process. Docker Compose and Kubernetes run it separately.
- **What it costs:** the two can't be scaled separately, and they stop together.
- **Change it when:** the hosting is paid. It is one setting, not a code change.

## 5. Releases are judged on real traffic, not only on health checks
- **Problem:** a broken version can still pass its health check. Kubernetes would then give it to everyone.
- **Decision:** in the lab, a new version gets 20 % of the traffic, then 50 %, then all of it. Prometheus is asked every 10 seconds whether the
  new version has under 5 % errors and a p95 under 0.5 seconds. After three bad answers it is rolled back.
- **Why the numbers come from Traefik:** it sits in front of the API, so it also counts the requests that the API fails to answer.
- **Measured on a Windows 11 PC:** a good version was fully live in 154 seconds. A bad one was rolled back in 67 seconds, never having had more than 20 % of the traffic.
- **What it costs:** one more tool to run (Argo Rollouts), and it only works when there is traffic to judge.

## 6. One check decides whether code can go live
- **Problem:** Vercel and Render used to deploy every commit, tested or not.
- **Decision:** GitHub Actions runs the tests, security scans and image checks. One final job, `CI passed`, stands for all of them. GitHub refuses a
  merge without it, and Vercel and Render are set to wait for it.
- **Security rule:** a HIGH or CRITICAL finding fails the build only if a fix exists. The rest are listed in the run summary, because blocking on
  something nobody can fix only teaches people to ignore the check.
- **What it costs:** a small text change also waits a few minutes.

## 7. Uptime is measured from outside
- **Problem:** a service that is down can't report that it is down.
- **Decision:** UptimeRobot checks the site and the API every five minutes. The [status page](https://mounttrave-web.vercel.app/status/) reads it through
  Vercel, not through the API, so it still works when the API doesn't.
- **What it costs:** an outage shorter than five minutes can be missed.
- It proved useful on its first check: see the [postmortem](postmortem-api-asleep.md).

## 8. Redis only for reading lists, never for seats
- **Problem:** every visitor asks for the same trek list, and the free server has only a tenth of a CPU to build it with.
- **Decision:** finished answers are kept in Redis and cleared after each booking. Seats are always decided in Postgres. Without Redis the API still works, only slower.
- **Measured in a cloud sandbox, not on the live site:** on a container of Render's free size, about 5 requests a second before, 8 to 10 after ([load tests](../loadtest/README.md)).
- **What it costs:** one more part that can fail, and clearing it at the right moment is the hard part.
- **State:** live on Upstash's free plan since 23 December 2026. The `X-Cache` header and the `cache` block of
  [`/api/v1/status`](https://mounttrave-api.onrender.com/api/v1/status) show it working. The gain is room for more visitors: one visitor won't notice it,
  because most of a live answer's time is network distance.

## 9. Terraform for the AWS queue, run against LocalStack only
- **Problem:** the queue and its permissions should be written as code and tested, without an AWS bill.
- **Decision:** a Terraform module creates the SQS queue, its dead-letter queue, and one IAM role each for the API and the worker. It runs on LocalStack,
  a fake AWS inside Docker. CI applies it and sends a booking through it on every change.
- **What it costs:** it proves less than a real account would. Free LocalStack creates the roles but does not enforce them. The code has never been applied to real AWS,
  and the live site is not managed by Terraform. Details: [infra/terraform](../infra/terraform/README.md).
- **Change it when:** there is an AWS account to use. The module stays the same; it needs a second small `main.tf` and shared state.

## 10. WebSockets with Redis Pub/Sub, and polling as the safety net
- **Problem:** seat counts were up to 15 seconds old, and the page asked for a booking's status every 1.5 seconds.
- **Decision:** the API pushes changes over a WebSocket. Redis Pub/Sub carries them from the worker and from other API containers.
- **Why Pub/Sub, which can lose messages:** a lost message only means a late one. PostgreSQL has the truth, and the page still asks for it now and then.
  A queue such as SQS gives each message to one reader, but here every container needs it.
- **Order:** two bookings can be announced in the wrong order. Each seat change therefore has a version number, and the browser keeps the highest.
- **What it costs:** open connections to look after: limits, reconnecting, and a check of the visitor's website, because CORS doesn't cover WebSockets.
- **Measured in a cloud sandbox, not on the live site:** 200 connections took about 10 MB on a container of Render's free size.
- **Change it when:** updates must never be lost. Redis Streams can replay what a visitor missed.

## 11. On AWS, one small server instead of a cluster
- **Problem:** the first AWS design would cost $246 a month ([cost](cost.md)). A new AWS account has $100 to $200 of credits for six months.
- **Decision:** one EC2 server runs Nginx, the API, the worker and Redis in Docker. RDS holds the data, SQS the queue, CloudFront gives the HTTPS address.
  That is $31 a month at list prices. All of it is made and deleted by Terraform ([infra/aws](../infra/aws/README.md)).
- **How it stays safe without expensive parts:** no NAT gateway, because the server has its own public address, but its firewall only lets CloudFront in.
  No SSH port and no access keys: commands go through AWS Systems Manager, and Terraform runs in the browser with AWS CloudShell.
- **What it costs:** one server is one point of failure, and a deploy interrupts the API for a few seconds.
- **State:** tested with a pretend AWS, not yet applied to a real account. Render and Neon keep running the live site.
- **Change it when:** there is a budget. A load balancer and a second server would come first.
