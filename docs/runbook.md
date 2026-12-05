# AWS deployment and live demo

Run from the repository root. Use AWS CLI 2.41 or later, Terraform, Python 3.11+, and a normal browser. For a new assignment account, start with `aws signup --profile assignment` and finish signup in your browser. For an existing assignment project, use `aws login --profile assignment`. These commands create a short-lived CLI session. The EC2 runtime role is provisioned separately. [AWS project signup and CLI login](https://docs.aws.amazon.com/accounts/latest/reference/sign-in-new.html)

## Before the interview

1. Confirm the assignment account is on the Free plan, the expected credit is available, and the target region permits the planned EC2, ALB, RDS and Secrets Manager operations. If AWS asks for payment information or a paid upgrade, confirm the signup path with the recruiter first. AWS says the new signup flow can request payment information. [AWS signup](https://docs.aws.amazon.com/accounts/latest/reference/sign-in-new.html)
2. Check the account, note the region and create machine-local settings. Use your actual current public IPv4 and include `/32`. If the interview network changes, update this value and apply.
   ```sh
   export AWS_PROFILE=assignment
   aws configure get region
   aws sts get-caller-identity
   cp infra/terraform.tfvars.example infra/terraform.tfvars
   ```
3. Edit `infra/terraform.tfvars` with the verified account ID, project region, and IP. An AWS Free project may only allow resources in its assigned region. Export that same value as `AWS_REGION` for the AWS CLI commands below. The Terraform AWS provider refuses to manage a different account. Leave `db_multi_az = false` unless the standby is within the Free plan and time budget. Review the live plan before applying and keep the same account, region, and local Terraform state throughout.
   ```sh
   terraform -chdir=infra init
   terraform -chdir=infra plan -out=demo.tfplan
   terraform -chdir=infra show demo.tfplan
   ```
4. Optional RDS pre-provisioning, per the assignment. The target also creates the dependencies needed by RDS. A full apply then creates or reconciles the rest. Discard any older saved plan after this step and run the full plan again.
   ```sh
   terraform -chdir=infra apply -target=aws_db_instance.history
   terraform -chdir=infra plan -out=demo.tfplan
   ```

## Live sequence

1. From your computer, run `terraform -chdir=infra apply demo.tfplan`. Terraform waits for two healthy targets on initial creation. Cold bootstrap installs packages and dependencies, so allow several minutes. In another terminal, open the EC2 target group and ASG activity if initialization is slow.
2. Verify metrics inputs and use the ALB from your IP.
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
   If you opted into HTTPS, set `URL` to the certificate's hostname after setting up DNS. The smoke test exercises both instances, both fixtures, shared history, and a real 404 from a separate session.
3. Open the ALB URL in the browser. Upload `samples/benign.txt` and `samples/suspicious.txt`; reopen the earlier result from history. Refresh and explain that both EC2 targets use the same RDS store.
4. In **CloudWatch → Dashboards → phishing-demo**, show two healthy targets, Auto Scaling capacity, EC2 CPU, request count, 2xx, 3xx, and the 4xx from the test. Healthy uploads generate a POST redirect and a successful GET. Basic EC2 CPU data uses five-minute periods. Idle ALB metrics may show gaps. `RequestCount` counts requests for which the ALB could choose a target. The target and ELB error counters distinguish where the response originated. [ALB metric definitions](https://docs.aws.amazon.com/elasticloadbalancing/latest/application/load-balancer-cloudwatch-metrics.html)
5. In **CloudWatch → Logs → Log groups**, open `/demo/phishing-demo`, then a stream ending in `/app`. Find the smoke test's 404 and compare it with a 200 or 303. Logs Insights can show the same events after ingestion.
   ```text
   fields @timestamp, request_id, instance, method, route, status, duration_ms, error_type
   | filter event = "request"
   | sort @timestamp desc
   | limit 30
   ```
6. If you have time, demonstrate a single EC2 failure and recovery in the assignment environment. Use the command below only after both targets are healthy. Pick exactly one target instance from step 2; preserve the desired capacity so the ASG replaces it. While the replacement boots, continue using `/readyz` and reopen an earlier result in the same browser.
   ```sh
   aws autoscaling terminate-instance-in-auto-scaling-group \
     --instance-id i-REPLACE_WITH_ONE_TARGET_ID --no-should-decrement-desired-capacity
   aws elbv2 describe-target-health --target-group-arn "$TARGET"
   ```
   Show the new instance and return to two healthy targets. During a shared DB failure, `/readyz` would report 503 while `/healthz` would still return 200. The ALB 5xx counters separate application failures from load balancer failures. This interview sequence does not require intentionally disrupting RDS.

## Troubleshooting

| Observation | Check |
| --- | --- |
| Browser times out | Verify the current public IPv4 /32, ALB listener port, and public subnet route. |
| Target is unhealthy | Read the ALB reason code and ASG activity. Use the `/bootstrap` stream. If the log agent failed to install, check EC2 system log or `aws ec2 get-console-output --latest --instance-id ...`. |
| `/healthz` is healthy and `/readyz` is unavailable | Check the RDS status/events, database security groups and RDS certificate settings. Inspect the request error type and bootstrap logs. |
| ALB 5xx grows | Look for target health, deregistration, networking, timeouts or response issues. Target 5xx with a ready target points toward the application or one of its dependencies. |
| CPU or p95 rises | Compare request volume, maximum versus mean CPU, and RDS connections. Check T3 CPU credits per instance. Measure before adding workers, enabling pooling, or choosing a larger instance. |

## Capture evidence

Put real screenshots in `docs/evidence/` and redact account IDs, ARNs, operator IP, unrelated resource names and any personal information before publication.

- Browser scan result and history with the synthetic sample.
- Target group showing two healthy targets and ASG instances in distinct AZs.
- Dashboard showing request and error counters with their observed time range.
- CloudWatch per-instance application logs with a real request event.
- Cleanup output and the post-destroy resource checks.

A checked-in local browser screenshot is labelled separately. Cloud screenshots should come from the successful live deployment.

## Destroy and verify

Save the identifiers before destruction. Verify each command is running against the same account and region. The disposable DB is configured to delete without a final snapshot. Save the screenshots you need first.

```sh
aws sts get-caller-identity
terraform -chdir=infra output -json > /tmp/phishing-demo-identifiers.json
terraform -chdir=infra plan -destroy
terraform -chdir=infra destroy
terraform -chdir=infra state list
```

The state list should be empty. Verify the service APIs after teardown as well. Inspect any error and distinguish an expected `NotFound` result from an authorization or region problem.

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

The ALB and RDS queries should return their respective not-found errors; the other lists should be empty for this deployment. Check retained RDS backups and review the billing dashboard later for delayed reporting. An RDS-managed master secret is deleted when its DB instance is deleted. [RDS-managed password lifecycle](https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/rds-secrets-manager.html)
