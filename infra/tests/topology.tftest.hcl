mock_provider "aws" {
  mock_data "aws_availability_zones" {
    defaults = {
      names = ["us-east-1a", "us-east-1b"]
    }
  }
  mock_data "aws_ssm_parameter" {
    defaults = {
      value = "ami-0123456789abcdef0"
    }
  }
}

override_resource {
  target          = aws_subnet.public["a"]
  override_during = plan
  values          = { id = "subnet-00000000000000001" }
}

override_resource {
  target          = aws_subnet.public["b"]
  override_during = plan
  values          = { id = "subnet-00000000000000002" }
}

# Use the real archive provider to exercise the code bundle on every test.
variables {
  assignment_account_id = "123456789012"
  operator_cidr         = "198.51.100.15/32"
}

run "two_zone_default" {
  command = plan

  assert {
    condition     = length(aws_autoscaling_group.app.vpc_zone_identifier) == 2 && aws_autoscaling_group.app.min_size == 2 && aws_autoscaling_group.app.desired_capacity == 2
    error_message = "The application must target two subnets with two instances."
  }

  assert {
    condition     = aws_autoscaling_group.app.health_check_type == "ELB" && aws_lb_target_group.app.health_check[0].path == "/healthz"
    error_message = "Instance repair must use the ALB process health check."
  }

  assert {
    condition     = aws_vpc_security_group_ingress_rule.operator.cidr_ipv4 == var.operator_cidr && aws_lb_listener.web.port == 80
    error_message = "The default demo listener must be limited to the operator's IPv4 address."
  }

  assert {
    condition     = !aws_db_instance.history.publicly_accessible && aws_db_instance.history.storage_encrypted && aws_db_instance.history.manage_master_user_password
    error_message = "The database must be private, encrypted, and use an AWS-managed password."
  }

  assert {
    condition     = !aws_db_instance.history.multi_az && aws_launch_template.app.metadata_options[0].http_tokens == "required"
    error_message = "The default demo must use a single-AZ database and require IMDSv2 on EC2."
  }
}

run "https_and_database_standby" {
  command = plan

  variables {
    db_multi_az         = true
    acm_certificate_arn = "arn:aws:acm:us-east-1:123456789012:certificate/12345678-1234-1234-1234-123456789abc"
  }

  assert {
    condition     = aws_lb_listener.web.protocol == "HTTPS" && aws_vpc_security_group_ingress_rule.operator.from_port == 443
    error_message = "With a certificate, the ALB ingress and listener must both switch to HTTPS."
  }

  assert {
    condition     = aws_db_instance.history.multi_az
    error_message = "The Multi-AZ switch must enable an RDS standby."
  }
}
