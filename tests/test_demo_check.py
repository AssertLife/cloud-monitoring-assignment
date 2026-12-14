"""Exercise preflight and post-deploy decisions without AWS, Terraform or a real server."""
from contextlib import redirect_stdout
from io import StringIO
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
import zipfile

from scripts import demo_check as checks

ACCOUNT, REGION = "test-account", "eu-north-1"
HOST = f"phishing-demo-example.{REGION}.elb.amazonaws.com"
LB = f"arn:aws:elasticloadbalancing:{REGION}:{ACCOUNT}:loadbalancer/app/example"


class CheckTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(redirect_stdout(StringIO()))
        self.aws = self.override("aws")
        self.get = self.override("get")
        self.tf = self.override("terraform")

    def override(self, name, *args):
        return self.enterContext(patch.object(checks, name, *args))


class BeforeTests(CheckTests):
    def setUp(self):
        super().setUp()
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.override("ROOT", root)
        self.override("INFRA", root / "infra")
        checks.INFRA.mkdir()
        (checks.INFRA / "demo.tfplan").touch()
        (root / "requirements.txt").write_text("sample")
        self.bundle = checks.INFRA / "detector.zip"
        with zipfile.ZipFile(self.bundle, "w") as archive:
            archive.writestr("requirements.txt", "sample")
        self.changes = {
            "aws_db_instance.history": {"actions": ["no-op"],
                                        "after": {"address": "db", "publicly_accessible": False}},
            "aws_lb.public": {"actions": ["create"]},
            "aws_s3_object.app": {"actions": ["create", "delete"],
                                  "after": {"source_hash": hashlib.sha256(self.bundle.read_bytes()).hexdigest()}},
            "aws_vpc_security_group_ingress_rule.operator": {
                "actions": ["create"], "after": {"ip_protocol": "tcp", "from_port": 80, "to_port": 80, "cidr_ipv4": "192.0.2.1/32"}},
        }
        self.db = {"DBInstanceStatus": "available", "PubliclyAccessible": False,
                   "Endpoint": {"Address": "db"}, "MasterUserSecret": {"SecretStatus": "active"}}
        self.responses = {"describe-db-instances": {"DBInstances": [self.db]}}
        self.aws.side_effect = lambda service, operation, *args: self.responses.get(operation, [])
        self.get.return_value = b"192.0.2.1\n"
        self.plan = {"applyable": True, "complete": True,
                     "variables": {"assignment_account_id": {"value": ACCOUNT}, "region": {"value": REGION}},
                     "resource_changes": [{"address": name, "mode": "managed", "change": action}
                                          for name, action in self.changes.items()]}

    def check(self):
        checks.check_plan(self.plan, ACCOUNT, REGION)

    def test_only_release_is_replaced(self):
        self.check()
        self.assertEqual([c.args[1] for c in self.aws.call_args_list],
                         ["describe-db-instances", "describe-load-balancers", "describe-target-groups",
                          "describe-auto-scaling-groups"])

    def test_wrong_identity_or_region(self):
        for account, region in (("other", REGION), (ACCOUNT, "other")):
            with self.subTest(region=region), self.assertRaises(checks.CheckFailed):
                checks.check_plan(self.plan, account, region)
        self.get.assert_not_called()
        self.aws.assert_not_called()

    def test_database_replacement(self):
        self.changes["aws_db_instance.history"]["actions"] = ["delete", "create"]
        with self.assertRaises(checks.CheckFailed):
            self.check()

    def test_other_deletion(self):
        self.plan["resource_changes"].append(
            {"address": "aws_vpc.demo", "mode": "managed", "change": {"actions": ["delete"]}})
        with self.assertRaises(checks.CheckFailed):
            self.check()

    def test_new_database_and_existing_name(self):
        self.changes["aws_db_instance.history"]["actions"] = ["create"]
        self.responses["describe-db-instances"] = []
        self.check()
        self.responses["describe-db-instances"] = [checks.NAME]
        with self.assertRaisesRegex(checks.CheckFailed, "database with this name"):
            self.check()

    def test_incomplete_plan_or_broader_network(self):
        with patch.dict(self.plan, complete=False), self.assertRaisesRegex(checks.CheckFailed, "incomplete"):
            self.check()
        self.changes["aws_vpc_security_group_ingress_rule.operator"]["after"]["cidr_ipv4"] = "192.0.2.0/24"
        with self.assertRaisesRegex(checks.CheckFailed, "single IPv4"):
            self.check()
        self.get.assert_not_called()

    def test_state_lock(self):
        (checks.INFRA / ".terraform.tfstate.lock.info").touch()
        with patch.object(checks.sys, "argv", ["demo_check.py"]), \
             patch.dict(checks.os.environ, AWS_PROFILE="test", AWS_REGION=REGION), \
             self.assertRaisesRegex(checks.CheckFailed, "lock"):
            checks.main()
        self.aws.assert_not_called()
        self.tf.assert_not_called()

    def test_missing_plan(self):
        (checks.INFRA / "demo.tfplan").unlink()
        with self.assertRaisesRegex(checks.CheckFailed, "Missing"):
            checks.before(ACCOUNT, REGION)
        self.tf.assert_not_called()

    def test_address_changed(self):
        self.get.return_value = b"192.0.2.2"
        with self.assertRaisesRegex(checks.CheckFailed, "IPv4"):
            self.check()

    def test_modified_source_and_bundle(self):
        (checks.ROOT / "requirements.txt").write_text("different")
        with self.assertRaisesRegex(checks.CheckFailed, "Application"):
            self.check()
        self.bundle.write_bytes(b"bad archive")
        with self.assertRaisesRegex(checks.CheckFailed, "ZIP"):
            self.check()

    def test_partial_deployment(self):
        self.responses["describe-load-balancers"] = [checks.NAME]
        with self.assertRaisesRegex(checks.CheckFailed, "partial deployment"):
            self.check()

    def test_inactive_database(self):
        self.db["DBInstanceStatus"] = "rebooting"
        with self.assertRaisesRegex(checks.CheckFailed, "RDS"):
            self.check()

    def test_lost_state(self):
        self.plan["prior_state"] = {"values": {"root_module": {"resources": [
            {"mode": "managed", "address": "aws_db_instance.history", "values": {"id": "db"}}]}}}
        self.tf.side_effect = ["", json.dumps(self.plan), "{}"]
        with self.assertRaisesRegex(checks.CheckFailed, "inventory"):
            checks.before(ACCOUNT, REGION)


class LiveTests(CheckTests):
    def setUp(self):
        super().setUp()
        self.outputs = {"load_balancer_arn": {"value": LB}, "demo_url": {"value": "http://" + HOST},
                        "target_group_arn": {"value": "tg"}, "autoscaling_group": {"value": checks.NAME}}
        self.instances = [{"InstanceId": i, "AvailabilityZone": REGION + i,
                           "LifecycleState": "InService", "HealthStatus": "Healthy"} for i in "ab"]
        self.targets = [{"Target": {"Id": i}, "TargetHealth": {"State": "healthy"}} for i in "ab"]
        self.responses = {
            "describe-load-balancers": {"LoadBalancers": [
                {"State": {"Code": "active"}, "LoadBalancerArn": LB, "DNSName": HOST}]},
            "describe-target-groups": {"TargetGroups": [{"TargetGroupArn": "tg", "LoadBalancerArns": [LB]}]},
            "describe-target-health": {"TargetHealthDescriptions": self.targets},
            "describe-auto-scaling-groups": {"AutoScalingGroups": [
                {"DesiredCapacity": 2, "TargetGroupARNs": ["tg"], "Instances": self.instances}]},
        }
        self.tf.side_effect = lambda *args: json.dumps(self.outputs)
        self.aws.side_effect = lambda service, op, *args: self.responses[op]
        self.get.side_effect = [b'{"status":"ok"}', b'{"status":"ready","history":"available"}']

    def test_two_zones_and_history(self):
        checks.live(ACCOUNT, REGION)
        self.assertEqual([c.args for c in self.get.call_args_list], [(HOST, "/healthz"), (HOST, "/readyz")])

    def test_stale_url_is_never_requested(self):
        self.outputs["demo_url"]["value"] = "http://old.invalid"
        with self.assertRaisesRegex(checks.CheckFailed, "ALB"):
            checks.live(ACCOUNT, REGION)
        self.get.assert_not_called()

    def test_unhealthy_target(self):
        self.targets[0]["TargetHealth"]["State"] = "initial"
        with self.assertRaisesRegex(checks.CheckFailed, "two healthy"):
            checks.live(ACCOUNT, REGION)
        self.get.assert_not_called()

    def test_wrong_group(self):
        self.responses["describe-target-groups"]["TargetGroups"][0]["LoadBalancerArns"] = ["other"]
        with self.assertRaisesRegex(checks.CheckFailed, "target group"):
            checks.live(ACCOUNT, REGION)
        self.get.assert_not_called()

    def test_same_zone_or_different_servers(self):
        for field, value in (("AvailabilityZone", REGION + "a"), ("InstanceId", "missing")):
            with self.subTest(field=field), patch.dict(self.instances[1], {field: value}):
                with self.assertRaisesRegex(checks.CheckFailed, "instance IDs"):
                    checks.live(ACCOUNT, REGION)

    def test_health_alone_is_insufficient(self):
        self.get.side_effect = [b'{"status":"ok"}', b'{"status":"unavailable","dependency":"history"}']
        with self.assertRaisesRegex(checks.CheckFailed, "History"):
            checks.live(ACCOUNT, REGION)


if __name__ == "__main__":
    unittest.main()
