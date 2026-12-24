# Cost

**The live site costs $0 a month. The AWS design first planned for it would cost about $246 a month**, before tax and traffic.

## What the live site uses
| Service | Job | Free limit | How the design stays inside it |
|---|---|---|---|
| Vercel Hobby | Website | Personal projects only | Pages are built in advance. Photos come straight from Unsplash |
| Render free | API and worker | 750 hours a month | One service needs at most 744, so the worker shares the API's container |
| Neon free | PostgreSQL | 100 compute hours a month, about 400 hours at the smallest size | The worker stops asking for jobs after two quiet minutes, so the database can sleep |
| GitHub | Pipeline, images | Free for public repositories | Code and images are public |
| Upstash free | Redis cache | 500,000 commands a month | A cached answer costs one command. Over the limit, the API uses PostgreSQL instead |
| UptimeRobot free | Outside checks | One check every 5 minutes | Also keeps the API awake |

The rule that matters most: **nothing may poll the database.** The uptime check uses `/healthz`, which never touches it, and response times are kept in memory.

## The same design on AWS
AWS list prices for Singapore, on demand, 730 hours a month, read from the AWS price list on 23 December 2026. This is an estimate; it was never deployed.

| Part | Price | A month |
|---|---|---|
| EKS control plane | $0.10 an hour | $73.00 |
| 2 servers, t4g.medium | $0.0424 an hour each | $61.90 |
| NAT gateway | $0.059 an hour | $43.07 |
| PostgreSQL, RDS db.t4g.micro + 20 GB | $0.025 an hour + $0.138 per GB | $21.01 |
| Load balancer (ALB) | $0.0252 an hour | $18.40 |
| Cache, ElastiCache cache.t4g.micro (Valkey) | $0.0192 an hour | $14.02 |
| 3 public IPv4 addresses | $0.005 an hour each | $10.95 |
| Server disks, 2 × 20 GB | $0.096 per GB | $3.84 |
| **Total** | | **$246.19** |

Almost half of it, $116, is the control plane and the NAT gateway. Both cost the same with no visitors at all.

## The small AWS version
[`infra/aws`](../infra/aws/README.md) runs the same backend without the cluster, the NAT gateway and the load balancer, for new-account credits.
List prices for Mumbai, 730 hours, read from the AWS price list on 24 December 2026. Not yet deployed.

| Part | Price | A month |
|---|---|---|
| PostgreSQL, RDS db.t4g.micro | $0.021 an hour | $15.33 |
| Its disk, 20 GB | $0.131 per GB | $2.62 |
| Server, EC2 t3.micro | $0.0112 an hour | $8.18 |
| Its disk, 16 GB | $0.0912 per GB | $1.46 |
| Public IPv4 address | $0.005 an hour | $3.65 |
| **Total** | | **$31.24** |

CloudFront, SQS, CloudWatch alarms, SNS email and Parameter Store stay inside their always-free limits at this traffic; ECR adds a few cents.
$100 of credits last about 3 months, and $200 about 6. Stopped, only the disks are left: about $4 a month.

## What $0 gives up
- One container in one region. If it stops, bookings stop.
- A slow start if the API ever falls asleep ([postmortem](postmortem-api-asleep.md)).
- No canary releases in production; those run in the local lab.

## Where the first money should go
A paid Render server, [from $7 a month](https://render.com/hosting/nodejs). It never sleeps, which removes the cause of the only outage so far.
Kubernetes would come much later, when there are several services or teams.
