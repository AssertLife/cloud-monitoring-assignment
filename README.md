# Email phishing detector

An offline Python CLI and a browser-based scanner. The AWS deployment uses two Amazon Linux EC2 instances managed by an Auto Scaling group, an Application Load Balancer, private RDS PostgreSQL, and CloudWatch.

## Quick start

Requires Python 3.11 or later. The examples are synthetic and contain inert text, including the pretend attachment.

```sh
python3 -m app.detector samples/suspicious.txt
python3 -m app.detector samples/benign.txt --json

python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
flask --app app.web:create_app init-db
gunicorn --bind 127.0.0.1:8000 'app.web:create_app()'
```

Open **http://127.0.0.1:8000**, upload both examples, and reopen a result from **Scan history**. The suspicious fixture should score **100/100** and the routine fixture **0/100**. Local history uses SQLite by default. Set `DATABASE_URL` before initializing to use PostgreSQL. CLI output is a one-off report. The web app records successful scans and retrieves their summaries.

[Local demo screenshot](docs/local-demo.png)

```sh
python -m unittest discover -s tests -v
python scripts/smoke.py http://127.0.0.1:8000
# To include the PostgreSQL integration test, supply an empty throwaway database.
TEST_DATABASE_URL='postgresql://localhost/test_history' python -m unittest discover -s tests -v
```

## How scans work

| Signal | Detection |
| --- | --- |
| Links | Literal IP, watched suffix, shortener, internationalized domain, HTTP, credentials-like URL userinfo, displayed destination mismatch, and trusted-domain resemblance. |
| Sender | From-domain resemblance to configured domains, internationalized domains, and differing From/Reply-To domains. |
| Wording | Urgency, credential requests, payment changes, and embedded HTML forms. |
| Attachments | MIME metadata, extensions, double extensions and a few file signatures. Archives are flagged without extraction. |
| Score | Each indicator contributes once. The score is capped at 100. 25–54 prompts review and 55–100 is labelled likely phishing. |
| History | The browser holds a random session cookie. The store keeps its hash, an ID, UTC timestamp, verdict, score, attachment count and rule summaries. The latest 20 are displayed per browser. |

Messages are parsed in memory, with upload size limited to 1 MiB. Original bodies, sender addresses, links and attachments are excluded from the database and request logs. Browser pages render fixed rule descriptions. The scanner never follows a URL or executes an attachment. Local SQLite files and Terraform state are ignored by Git.

The trusted list defaults to `google.com,microsoft.com,paypal.com,apple.com`. Override it with `--trusted-domains` on the CLI or the `TRUSTED_DOMAINS` environment variable on the web app. Sender resemblance is a heuristic. An exact From-domain spoof requires trusted SPF, DKIM or DMARC results from a mail provider that this offline detector does not have. URL checks use a small static watchlist, and attachment checks are triage rather than malware analysis. A low score still warrants care. The Gmail and ElastiCache bonuses are outside this implementation.

## AWS architecture

```mermaid
flowchart LR
    U["Operator IPv4 /32"] --> ALB["Application Load Balancer"]
    ALB --> A["EC2 · AZ 1"]
    ALB --> B["EC2 · AZ 2"]
    A --> DB["RDS PostgreSQL · private subnets"]
    B --> DB
    A --> CW["CloudWatch Logs"]
    B --> CW
    ALB --> M["CloudWatch dashboard and alarms"]
    A --> S["Private S3 release / Secrets Manager"]
    B --> S
```

**Availability.** Two targets, two Availability Zones, and an ELB-aware Auto Scaling group. `/healthz` checks the process; `/readyz` exercises the history table. A shared database fault should surface as a dependency or request error instead of forcing both application instances to be recycled. Single-AZ RDS is the low-cost default and remains a dependency with a single point of failure. `db_multi_az = true` adds a standby when supported by the assignment account and budget.

**Permissions and network.** The ALB accepts only the operator's IPv4 /32. EC2 accepts app traffic only from the ALB and has no SSH ingress. EC2 uses outbound HTTPS and public IPv4 for bootstrap, avoiding NAT gateway hourly costs. RDS is private, storage is encrypted, and the app verifies the RDS certificate and hostname. The role can read the release prefix, fetch one RDS-managed secret and publish to the application log group. The managed RDS user has database administration privileges in this demo to keep bootstrapping self-contained. For a long-running service, use a separate schema owner and a dedicated CRUD-only application role. No password is placed in Terraform, user data or Git.

**Web transport.** Default HTTP is restricted to the operator and is for synthetic demo messages. An issued regional ACM certificate switches the listener to HTTPS and enables a Secure cookie. The certificate's DNS name must point to the ALB. The demo uses HTTP between the ALB and instances inside the VPC.

**Operations.** CloudWatch shows healthy targets, Auto Scaling capacity, CPU, routed requests, 2xx/3xx/4xx/5xx, p95 latency and RDS connection count. Structured logs include request ID, status, route template, duration and instance name. Bootstrap logs are shipped by the same agent once installed. Log retention is seven days. The alarms are visible in CloudWatch and have no notification destinations configured.

**Cost.** Use the assigned Free plan and stop if signup requires a payment method or paid upgrade. Check plan eligibility, region, credits and estimated cost before provisioning. Main cost drivers are the two instances and EBS volumes, RDS and storage, the ALB, public IPv4, secret storage and CloudWatch usage. Basic EC2 metrics, small instances, short log retention, no NAT and prompt cleanup keep the footprint small. AWS Budget alerts are informational. See [AWS Free Tier plans](https://docs.aws.amazon.com/awsaccountbilling/latest/aboutv2/free-tier-plans.html) and the [AWS Pricing Calculator](https://calculator.aws/).

## Deploy for the interview

Read the [demo and cleanup runbook](docs/runbook.md). The [two-page interview guide](docs/interview-guide.pdf) covers the live sequence and design trade-offs.

```sh
terraform -chdir=infra init
terraform -chdir=infra fmt -check -recursive
terraform -chdir=infra validate
terraform -chdir=infra test
```

The Terraform tests use a mocked AWS provider and the actual archive provider. Live AWS deployment is a separate check. See the [evidence checklist](docs/runbook.md#capture-evidence) for screenshots to capture from the actual AWS account.
