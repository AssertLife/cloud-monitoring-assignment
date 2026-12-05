# Deploy and demo the detector

Run the commands from the project folder. Have AWS CLI 2.41 or later, Terraform, Python 3.11+, and a browser ready. If you still need an account, run `aws signup --profile assignment`. If the project already exists, run `aws login --profile assignment` and choose it in the browser. This gives the CLI a short-lived session. Terraform creates the separate role used by EC2. [AWS project signup and CLI login](https://docs.aws.amazon.com/accounts/latest/reference/sign-in-new.html)

## Before the interview

1. Check that the account is on the Free plan and has enough credit. Check that the project region allows EC2, ALB, RDS, and Secrets Manager. If signup asks for payment information or an upgrade, check with the recruiter first. [AWS signup](https://docs.aws.amazon.com/accounts/latest/reference/sign-in-new.html)
2. Check which account and region the CLI is using. Copy the example settings and use your current public IPv4 with `/32`. Update it and reapply if you change networks.
   ```sh
   export AWS_PROFILE=assignment
   aws configure get region
   aws sts get-caller-identity
   cp infra/terraform.tfvars.example infra/terraform.tfvars
   ```
3. Put the account ID, project region, and IP in `infra/terraform.tfvars`. Use that same region as `AWS_REGION` for the CLI commands below. Terraform checks the account ID before doing anything in AWS. Keep `db_multi_az = false` for the small demo unless the project and budget allow a standby. Read the plan before you apply and keep using the same account, region, and Terraform state.
   ```sh
   terraform -chdir=infra init
   terraform -chdir=infra plan -out=demo.tfplan
   terraform -chdir=infra show demo.tfplan
   ```
4. You can start RDS before the interview. The targeted apply also creates the database's dependencies. Make a new full plan after this step.
   ```sh
   terraform -chdir=infra apply -target=aws_db_instance.history
   terraform -chdir=infra plan -out=demo.tfplan
   ```

## Run the demo

1. Run `terraform -chdir=infra apply demo.tfplan` on your computer. Terraform waits for two healthy targets on the first run. Give EC2 a few minutes to install packages and start the app. If it takes longer, check the target group and Auto Scaling activity.
2. Check that both targets are healthy, then try the app through the ALB.
   ```sh
   TARGET=$(terraform -chdir=infra output -raw target_group_arn)
   ASG=$(terraform -chdir=infra output -raw autoscaling_group)
   URL=$(terraform -chdir=infra output -raw demo_url)
   aws elbv2 describe-target-health --target-group-arn "$TARGET" \
     --query 'TargetHealthDescriptions[].[Target.Id,TargetHealth.State,TargetHealth.Reason]' --output table
   aws autoscaling describe-auto-scaling-groups --auto-scaling-group-names "$ASG" \
     --query 'AutoScalingGroups[0].Instances[].[InstanceId,AvailabilityZone,LifecycleState,HealthStatus]' --output table
   curl -fsS "$URL/readyz"
   python scripts/smoke.py "$URL" --instances 2
   ```
   If you turned on HTTPS, use the certificate's hostname for `URL` after setting up DNS. The smoke test checks both servers, both sample emails, and the shared history. A separate session tries to open a scan and should get a 404.
3. Open the ALB URL, upload `samples/benign.txt` and `samples/suspicious.txt`, then open the earlier result from history. Refresh to show that both EC2 targets use the same RDS database.
4. In **CloudWatch → Dashboards → phishing-demo**, show two healthy targets, Auto Scaling capacity, EC2 CPU, request count, 2xx, 3xx, and the 4xx from the test. An upload produces a 303 redirect followed by a 200. Give basic EC2 CPU metrics five minutes to show up. The ALB may show gaps when idle. `RequestCount` counts requests the load balancer could route. Compare the target and ELB error counters to see where errors came from. [ALB metric definitions](https://docs.aws.amazon.com/elasticloadbalancing/latest/application/load-balancer-cloudwatch-metrics.html)
5. In **CloudWatch → Logs → Log groups**, open `/demo/phishing-demo`, then a stream ending in `/app`. Find the 404 from the smoke test and compare it with a 200 or 303. You can use the query below in Logs Insights.
   ```text
   fields @timestamp, request_id, instance, method, route, status, duration_ms, error_type
   | filter event = "request"
   | sort @timestamp desc
   | limit 30
   ```
6. If there's time, show what happens when one web server goes away. Wait for both targets to be healthy, then pick exactly one instance from step 2. Keep the desired capacity at two so Auto Scaling brings up a replacement. While it starts, check `/readyz` and reopen a result in the same browser.
   ```sh
   aws autoscaling terminate-instance-in-auto-scaling-group \
     --instance-id i-REPLACE_WITH_ONE_TARGET_ID --no-should-decrement-desired-capacity
   aws elbv2 describe-target-health --target-group-arn "$TARGET"
   ```
   Watch for the new instance and wait until both targets are healthy again. If the database becomes unavailable, `/readyz` reports 503 while a running app still returns 200 on `/healthz`. You can explain this from the health checks without taking RDS down.

## Troubleshooting

| Observation | Check |
| --- | --- |
| Browser times out | Verify the current public IPv4 /32, ALB listener port, and public subnet route. |
| Target is unhealthy | Read the ALB reason code and ASG activity. Use the `/bootstrap` stream. If the log agent failed to install, check EC2 system log or `aws ec2 get-console-output --latest --instance-id ...`. |
| `/healthz` is healthy and `/readyz` is unavailable | Check the RDS status/events, database security groups and RDS certificate settings. Inspect the request error type and bootstrap logs. |
| ALB 5xx grows | Look for target health, deregistration, networking, timeouts or response issues. Target 5xx with a ready target points toward the application or one of its dependencies. |
| CPU or p95 rises | Compare request volume, maximum versus mean CPU, and RDS connections. Check T3 CPU credits per instance. Measure before adding workers, enabling pooling, or choosing a larger instance. |

## Capture evidence

Save screenshots from the live run in `docs/evidence/`. Before sharing, remove account IDs, ARNs, your IP, unrelated resource names, and personal info.

- Browser scan result and history with the synthetic sample.
- Target group showing two healthy targets and ASG instances in distinct AZs.
- Dashboard showing request and error counters with their observed time range.
- CloudWatch per-instance application logs with a real request event.
- Cleanup output and the post-destroy resource checks.

The included local screenshot shows the app on a laptop. Use the live deployment for AWS screenshots.

## Destroy and verify

Save your screenshots and resource IDs before destroying the demo. Check that the CLI still points to the same account and region. Terraform deletes the demo database without a final snapshot.

```sh
aws sts get-caller-identity
terraform -chdir=infra output -json > /tmp/phishing-demo-identifiers.json
terraform -chdir=infra plan -destroy
terraform -chdir=infra destroy
terraform -chdir=infra state list
```

The state list should be empty. Check AWS directly too. A `NotFound` response can be expected. If you get a permissions or region error, fix that before treating the resource as gone.

```sh
aws elbv2 describe-load-balancers --names phishing-demo
aws autoscaling describe-auto-scaling-groups --auto-scaling-group-names phishing-demo
aws rds describe-db-instances --db-instance-identifier phishing-demo
aws ec2 describe-instances --filters Name=tag:Project,Values=phishing-demo \
  Name=instance-state-name,Values=pending,running,stopping,stopped --query 'Reservations[].Instances[].InstanceId'
aws logs describe-log-groups --log-group-name-prefix /demo/phishing-demo
aws cloudwatch list-dashboards --dashboard-name-prefix phishing-demo
aws cloudwatch describe-alarms --alarm-name-prefix phishing-demo
aws s3api list-buckets --query "Buckets[?starts_with(Name, 'phishing-demo-releases-')].Name"
aws ec2 describe-vpcs --filters Name=tag:Project,Values=phishing-demo --query 'Vpcs[].VpcId'
```

AWS should report that the ALB and RDS instance are missing. The other lists should be empty for this demo. Check for retained RDS backups and look at billing again later because usage can arrive late. RDS deletes its managed password secret when it deletes the DB instance. [RDS-managed password lifecycle](https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/rds-secrets-manager.html)
