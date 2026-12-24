# infra/aws: the backend on real AWS

One command creates the backend on AWS, one deletes it again. It costs about **$31 a month** in credits ([prices](../../docs/cost.md)).
The website stays on Vercel. **Not yet applied to a real account**; the live site still runs on Render and Neon.

```
browser --https--> CloudFront --private connection--> EC2: Nginx -> API -> SQS -> worker
                                                                     |              |
                                                                     +---> RDS <----+     (Redis on the same server)
```

## Run it
In the AWS website, choose the region **Asia Pacific (Mumbai)** and open **CloudShell** (the `>_` icon at the top). It is already signed in, so no
access keys are needed. Sign in as an admin user with MFA, not as root.

```bash
git clone https://github.com/areenchandel/mounttrave-web
cd mounttrave-web
bash infra/aws/aws.sh check
```

| Command | What it does |
|---|---|
| `aws.sh check` | Shows the plan (Free or Paid), the credits left and the AWS tasks that give more. Changes nothing |
| `aws.sh up` | Shows the cost, asks, then creates everything and starts the API. About 20 minutes. Safe to run again |
| `aws.sh deploy [commit]` | Puts the newest version on the server, or an older one to go back |
| `aws.sh status` / `logs` | Is it running, and how many credits are left / what the API and the worker wrote |
| `aws.sh stop` / `start` | Pauses the server and the database; the data is kept |
| `aws.sh destroy` | Deletes everything, **also the data**. Asks first |

Then open the email from AWS and confirm the alarm subscription.

## What it uses
| AWS service | Job |
|---|---|
| **EC2** | One t3.micro runs Nginx, the API, the worker and Redis with Docker Compose |
| **RDS** | PostgreSQL 16, in a private subnet, encrypted, with a one-day backup |
| **SQS** | Booking queue and dead-letter queue, with the module from [`infra/terraform`](../terraform/README.md) |
| **CloudFront** | HTTPS address, HTTP/3 and WebSockets |
| **VPC** | Own network; the firewall lets in CloudFront only, and to the database the server only |
| **ECR** | Holds the image that CI built, tested and scanned |
| **IAM** | One role for the server, with only the calls it makes. No access keys anywhere |
| **SSM** | Parameter Store for the settings and secrets; Run Command for deploys, instead of SSH |
| **CloudWatch + SNS** | Logs for 7 days, and an email when the server breaks, a booking fails 5 times or the database fills up |
| **Budgets** | Emails at 50 % and 100 % of $40, counted before credits |
| **S3** | Terraform's state, with a lock |

## Good to know
- **Free plan:** AWS can't charge the card, but it closes the account after 6 months or when the credits are gone. **Paid plan:** AWS charges what the
  credits don't cover. `up` says which one it is.
- **Passwords are not in Terraform's state.** Terraform makes them, hands them to Parameter Store and RDS, and forgets them.
- **"Your account must be verified"** from CloudFront happens to some new accounts. Open a free support case (Account and billing), then run `up` again.
- **CloudShell went to sleep during `up`:** run it again. If it says the state is locked, wait until nothing else is running, then use the ID from the message:
  `aws s3 rm s3://mounttrave-terraform-<account number>/mounttrave.tfstate.tflock`.
- **Continue with Google** needs the client id as the default of `google_client_id` in `variables.tf`, before `up`.
- **What was tested:** Terraform against a pretend AWS (moto), except the CloudFront VPC origin, which moto does not have; and the containers with a real booking over SQS and WebSocket.
