"""Read-only checks for this project's HTTP demo. No deployment or sample uploads."""
import argparse
import hashlib
import http.client
from ipaddress import IPv4Address, IPv4Network
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[1]
INFRA = ROOT / "infra"
NAME = "phishing-demo"


class CheckFailed(Exception):
    """An actionable failure, safe to show during a screen share."""


def require(condition, message):
    if not condition:
        raise CheckFailed(message)


def run(*args):
    try:
        result = subprocess.run(
            args, cwd=ROOT, capture_output=True, text=True, timeout=30,
            env=dict(os.environ, AWS_PAGER="", AWS_MAX_ATTEMPTS="2", CHECKPOINT_DISABLE="1"),
        )
    except FileNotFoundError:
        raise CheckFailed(f"{args[0]} is missing. Check your PATH.") from None
    if result.returncode:
        # Avoid printing raw plan data, credentials, ARNs or account IDs.
        error = result.stderr.lower()
        if "expired" in error or "login session" in error or "locate credentials" in error:
            raise CheckFailed("Check the AWS profile and sign in again.")
        if "accessdenied" in error or "unauthorizedoperation" in error:
            raise CheckFailed(f"Access denied for {args[2]}. Verify the account and permissions.")
        if "notfound" in error:
            raise CheckFailed(f"{args[2]}: resource not found. Check the deployment and region.")
        raise CheckFailed(f"{args[0]} {args[2]} failed. Review the individual check in the runbook.")
    return result.stdout


def aws(service, operation, *params):
    return json.loads(run("aws", service, operation, *params, "--output", "json",
                          "--cli-connect-timeout", "5", "--cli-read-timeout", "8"))


def terraform(*args):
    return run("terraform", "-chdir=infra", *args)


def get(host, path, *, tls=False):
    # Do not follow redirects to a login portal or send uploads to an unverified host.
    conn = (http.client.HTTPSConnection if tls else http.client.HTTPConnection)(host, timeout=7)
    try:
        conn.request("GET", path)
        response = conn.getresponse()
        require(response.status == 200, f"{path} returned HTTP {response.status}. See runbook step 6.")
        return response.read(8192)
    finally:
        conn.close()


def check_bundle(filename, expected_hash):
    require(hashlib.sha256(filename.read_bytes()).hexdigest() == expected_hash,
            "The release ZIP differs from the saved plan. Review a new plan.")
    with zipfile.ZipFile(filename) as package:
        sources = {"requirements.txt"} | {
            p.relative_to(ROOT).as_posix()
            for pattern in ("app/**/*.py", "app/templates/*.html", "app/static/*.css")
            for p in ROOT.glob(pattern)
        }
        require(set(package.namelist()) == sources and
                all(package.read(name) == (ROOT / name).read_bytes() for name in sources),
                "Application files differ from the ZIP.")


def inventory(state):
    root = state.get("values", {}).get("root_module", {})
    return {r["address"]: r["values"].get("id") for r in root.get("resources", [])
            if r.get("mode") == "managed"}


def check_plan(plan, account, region):
    require(plan.get("applyable", True) and plan.get("complete", True) and not plan.get("errored"),
            "The plan is incomplete, empty or contains errors.")
    inputs = plan["variables"]
    require(inputs["assignment_account_id"]["value"] == account and inputs["region"]["value"] == region,
            "The plan, AWS account or region do not match.")
    resources = {r["address"]: r["change"] for r in plan["resource_changes"] if r["mode"] == "managed"}
    db = resources["aws_db_instance.history"]
    require(resources["aws_lb.public"]["actions"] == ["create"],
            "This precheck is for a new ALB. Review partial deployments manually.")
    require(db["actions"] in (["no-op"], ["create"]) and db["after"]["publicly_accessible"] is False,
            "Unexpected database change or public database. Stop and inspect the plan.")
    for address, change in resources.items():
        if "delete" in change["actions"]:
            require(address == "aws_s3_object.app" and change["actions"] == ["create", "delete"],
                    "Unexpected deletion or replacement. Inspect the full plan.")
    rule = resources["aws_vpc_security_group_ingress_rule.operator"]["after"]
    network = IPv4Network(rule["cidr_ipv4"])
    require(rule["ip_protocol"] == "tcp" and rule["from_port"] == rule["to_port"] == 80
            and network.prefixlen == 32,
            "This check covers the repository's single IPv4 address and HTTP listener only.")
    check_bundle(INFRA / "detector.zip", resources["aws_s3_object.app"]["after"]["source_hash"])
    address = IPv4Address(get("checkip.amazonaws.com", "/", tls=True).decode().strip())
    require(address in network, "Current IPv4 differs from the saved /32. Review operator_cidr and re-plan.")
    if db["actions"] == ["no-op"]:
        info = aws("rds", "describe-db-instances", "--db-instance-identifier", NAME)["DBInstances"][0]
        require(info["DBInstanceStatus"] == "available" and info["PubliclyAccessible"] is False
                and info["Endpoint"]["Address"] == db["after"]["address"]
                and info["MasterUserSecret"]["SecretStatus"] == "active",
                "Check RDS availability, endpoint, access and managed secret status.")
    else:
        require(aws("rds", "describe-db-instances", "--query",
                    f"DBInstances[?DBInstanceIdentifier=='{NAME}'].DBInstanceIdentifier") == [],
                "A database with this name exists. Check the selected workspace and state.")
    for service, operation, key, field in (
        ("elbv2", "describe-load-balancers", "LoadBalancers", "LoadBalancerName"),
        ("elbv2", "describe-target-groups", "TargetGroups", "TargetGroupName"),
        ("autoscaling", "describe-auto-scaling-groups", "AutoScalingGroups", "AutoScalingGroupName"),
    ):
        require(aws(service, operation, "--query", f"{key}[?{field}=='{NAME}'].{field}") == [],
                f"An existing resource was found by {operation}. Check for a partial deployment.")
    counts = [sum(action in item["actions"] for item in resources.values())
              for action in ("create", "update", "delete")]
    print("Plan: %d add / %d update / %d delete" % tuple(counts))


def before(account, region):
    plan_path = INFRA / "demo.tfplan"
    require(plan_path.is_file(), "Missing infra/demo.tfplan. Review the setup and saved plan.")
    terraform("validate", "-no-color")
    plan = json.loads(terraform("show", "-json", plan_path.name))
    active = json.loads(terraform("show", "-json"))
    require(inventory(plan.get("prior_state", {})) == inventory(active),
            "The current inventory differs from the plan. Check the workspace and state.")
    check_plan(plan, account, region)
    print("PRECHECK OK | Review the full plan and current state before applying.")


def live(account, region):
    outputs = json.loads(terraform("output", "-json"))
    require(all(key in outputs for key in ("load_balancer_arn", "demo_url", "target_group_arn", "autoscaling_group")),
            "Terraform outputs missing. Wait for a successful deployment.")
    lb = aws("elbv2", "describe-load-balancers", "--names", NAME)["LoadBalancers"][0]
    arn, host = lb["LoadBalancerArn"], lb["DNSName"]
    require(lb["State"]["Code"] == "active" and arn == outputs["load_balancer_arn"]["value"]
            and arn.split(":")[3:5] == [region, account]
            and re.fullmatch(r"phishing-demo-[a-z0-9-]+\." + re.escape(region) + r"\.elb\.amazonaws\.com", host)
            and outputs["demo_url"]["value"] == f"http://{host}",
            "ALB and Terraform outputs do not match. Do not use an old address.")
    tg = aws("elbv2", "describe-target-groups", "--names", NAME)["TargetGroups"][0]
    require(arn in tg["LoadBalancerArns"] and tg["TargetGroupArn"] == outputs["target_group_arn"]["value"],
            "Unexpected target group.")
    targets = aws("elbv2", "describe-target-health", "--target-group-arn",
                  tg["TargetGroupArn"])["TargetHealthDescriptions"]
    for entry in targets:
        health = entry["TargetHealth"]
        print("Target:", health["State"], health.get("Reason", ""))
    require(len(targets) == 2 and all(t["TargetHealth"]["State"] == "healthy" for t in targets),
            "Expected two healthy targets. Check target health and startup logs.")
    groups = aws("autoscaling", "describe-auto-scaling-groups", "--auto-scaling-group-names", NAME)["AutoScalingGroups"]
    require(len(groups) == 1 and outputs["autoscaling_group"]["value"] == NAME
            and groups[0]["DesiredCapacity"] == 2 and tg["TargetGroupArn"] in groups[0]["TargetGroupARNs"],
            "Check the Auto Scaling group, target group and desired capacity.")
    instances = groups[0]["Instances"]
    require(len(instances) == 2 and len({i["AvailabilityZone"] for i in instances}) == 2
            and all(i["LifecycleState"] == "InService" and i["HealthStatus"] == "Healthy" for i in instances)
            and {i["InstanceId"] for i in instances} == {t["Target"]["Id"] for t in targets},
            "Check instance IDs, availability zones and Auto Scaling activity.")
    require(json.loads(get(host, "/healthz")).get("status") == "ok", "Application health check failed.")
    ready = json.loads(get(host, "/readyz"))
    require(ready.get("status") == "ready" and ready.get("history") == "available",
            "History is unavailable. Check the database path.")
    print(f"LIVE OK | two healthy targets in two zones | history available\nhttp://{host}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["before", "live"], default="before", nargs="?")
    args = parser.parse_args()
    region = os.getenv("AWS_REGION") or os.getenv("AWS_DEFAULT_REGION")
    require(region and os.getenv("AWS_PROFILE"), "Select AWS_PROFILE and AWS_REGION in this terminal.")
    require(not (INFRA / ".terraform.tfstate.lock.info").exists(),
            "Another Terraform operation may be running. Do not bypass the lock.")
    account = aws("sts", "get-caller-identity")["Account"]
    (before if args.mode == "before" else live)(account, region)


if __name__ == "__main__":
    try:
        main()
    except CheckFailed as exc:
        sys.exit(f"STOP | {exc}")
    except (subprocess.TimeoutExpired, TimeoutError, ConnectionError, http.client.HTTPException):
        sys.exit("STOP | Timeout or network error. Check Wi-Fi, DNS and reachability.")
    except (KeyError, ValueError, IndexError, TypeError, AttributeError, OSError, zipfile.BadZipFile):
        sys.exit("STOP | Unexpected files or response. Review the manual checks in the runbook.")
