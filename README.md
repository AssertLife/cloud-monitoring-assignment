# Email phishing detector

**[מדריך ההרצה בעברית](docs/runbook.md)** · [דמו במק שהוכן מראש](docs/runbook.md#prepared-mac) · [ניטור](docs/runbook.md#monitor) · [פתרון תקלות](docs/runbook.md#problems)

Give it a `.txt` or `.eml` file and it shows a risk score and what triggered it. Run it from the terminal or upload the file in the browser. The AWS setup runs the same app on two EC2 instances behind an Application Load Balancer and saves scan history in RDS PostgreSQL.

## Try it locally

Use Python 3.11 or later. The two samples use made-up email content, including the attachment.

```sh
python3 -m app.detector samples/suspicious.txt
python3 -m app.detector samples/benign.txt --json

python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
flask --app app.web:create_app init-db
gunicorn --bind 127.0.0.1:8000 'app.web:create_app()'
```

Open **http://127.0.0.1:8000** and upload both samples. The suspicious email should get **100/100** and the normal one should get **0/100**. Click an earlier result in **Scan history** to open it again.

The web app saves scan summaries in SQLite locally. To try PostgreSQL locally, set `DATABASE_URL` before running `init-db`. The CLI prints one report per run.

[Local demo screenshot](docs/local-demo.png)

```sh
python -m unittest discover -s tests -v
python scripts/smoke.py http://127.0.0.1:8000
# Use an empty test database to include the PostgreSQL test.
TEST_DATABASE_URL='postgresql://localhost/test_history' python -m unittest discover -s tests -v
```

## What the scan checks

| Check | What can add points |
| --- | --- |
| Links | An IP address, a shortener, a domain suffix on the watchlist, HTTP, user info before the host, or a domain that resembles a trusted one. Internationalized domain names also get flagged. HTML links are also checked for a mismatch between the text and destination. |
| Sender | A domain close to one on the trusted list, an internationalized domain name, or a Reply-To domain different from the From domain. |
| Wording | Pressure to act fast, requests for login or payment details, or a form embedded in the email. |
| Attachments | File extensions, double extensions such as `.pdf.exe`, and a few signatures. Archives are flagged without unpacking them. |

Each rule adds points once. The total stops at 100. A score of 25–54 means **Review recommended**. From 55 up, the result is **Likely phishing**.

The upload limit is 1 MiB. The tool processes the email in memory and never follows links or runs files. The database saves the time, score, result, attachment count, and rules that fired. A random cookie lets the browser reopen its own scans. The last 20 appear in the history list. The email, sender address, and attachment contents stay out of history and request logs.

The default trusted domains are `google.com,microsoft.com,paypal.com,apple.com`. Set `--trusted-domains` for a CLI run or `TRUSTED_DOMAINS` for the web app. The scan can spot a lookalike domain. To authenticate the exact From domain you need trusted SPF, DKIM, or DMARC results from a mail provider. The attachment check also has a limited scope. It checks metadata and signatures, so a low score is a reason to keep using your judgment. Gmail and ElastiCache are optional parts of the assignment and are outside this project.

## How it runs on AWS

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

**Availability.** Two EC2 targets run in separate Availability Zones. Auto Scaling replaces a target that fails its ALB health checks. `/healthz` checks the process. `/readyz` also checks that the app can read the history table. If RDS is down, the app can report the database error without losing both web servers to replacements. The default single-AZ RDS instance is still a single point of failure. Set `db_multi_az = true` to add a standby if the account and budget allow it.

**Access.** The ALB accepts only your public IPv4 address. EC2 accepts app traffic from the ALB and has no SSH ingress. EC2 uses public IPv4 and outbound HTTPS to install packages without a NAT gateway. RDS is private and encrypted, and the app verifies the database hostname and certificate. The EC2 role can read the S3 release, fetch one RDS-managed secret, and send logs to one log group. The demo uses the managed RDS admin to set up the table. A long-running app should have a separate, limited database user. No password goes into Terraform, user data, or Git.

**HTTP and HTTPS.** The default HTTP listener is for made-up demo data. Give Terraform an issued regional ACM certificate to switch the public listener to HTTPS and set the secure cookie option. Point the certificate's DNS name at the ALB. Traffic from the ALB to the app uses HTTP inside the VPC.

**Monitoring.** CloudWatch shows target health, EC2 capacity and CPU, request counts and status codes, p95 latency, and RDS connections. Request logs show the route, status, latency, request ID, and instance. The same agent ships startup logs. Logs are kept for seven days. Check the alarms in CloudWatch during the demo.

**Cost.** Use the AWS Free plan. Check the available credit, region, and estimate first. The main costs are EC2 and its disks, RDS and its storage, the ALB, public IPv4, secret storage, and CloudWatch. Two small instances, basic metrics, short log retention, and no NAT keep the setup small. Destroy it when the demo is over. [AWS Free plans](https://docs.aws.amazon.com/awsaccountbilling/latest/aboutv2/free-tier-plans.html) · [Pricing calculator](https://calculator.aws/)

## Run the live demo

Use the [AWS runbook](docs/runbook.md) for deploy, troubleshooting, and cleanup. The [interview guide](docs/interview-guide.pdf) is a short version for the walkthrough.

```sh
terraform -chdir=infra init
terraform -chdir=infra fmt -check -recursive
terraform -chdir=infra validate
terraform -chdir=infra test
```

The Terraform tests use a mock AWS provider and build the real deployment ZIP. The [evidence checklist](docs/runbook.md#capture-evidence) covers what to capture during an AWS run.
