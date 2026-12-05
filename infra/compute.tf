data "aws_ssm_parameter" "ami" {
  name = "/aws/service/ami-amazon-linux-latest/al2023-ami-kernel-default-x86_64"
}

data "archive_file" "app" {
  type        = "zip"
  output_path = "${path.module}/detector.zip"

  dynamic "source" {
    for_each = setunion(
      fileset("${path.module}/..", "app/**/*.py"),
      fileset("${path.module}/..", "app/templates/*.html"),
      fileset("${path.module}/..", "app/static/*.css"),
      toset(["requirements.txt"])
    )
    content {
      filename = source.value
      content  = file("${path.module}/../${source.value}")
    }
  }
}

resource "aws_s3_bucket" "releases" {
  bucket_prefix = "${local.name}-releases-"
}

resource "aws_s3_bucket_public_access_block" "releases" {
  bucket                  = aws_s3_bucket.releases.id
  block_public_acls       = true
  ignore_public_acls      = true
  block_public_policy     = true
  restrict_public_buckets = true
}

resource "aws_s3_object" "app" {
  bucket                 = aws_s3_bucket.releases.id
  key                    = "detector-${data.archive_file.app.output_sha256}.zip"
  source                 = data.archive_file.app.output_path
  source_hash            = data.archive_file.app.output_sha256
  server_side_encryption = "AES256"
  lifecycle {
    create_before_destroy = true
  }
}

resource "aws_iam_role" "app" {
  name_prefix = "${local.name}-ec2-"
  assume_role_policy = jsonencode({
    Version   = "2012-10-17"
    Statement = [{ Effect = "Allow", Principal = { Service = "ec2.amazonaws.com" }, Action = "sts:AssumeRole" }]
  })
}

resource "aws_iam_instance_profile" "app" {
  name_prefix = "${local.name}-ec2-"
  role        = aws_iam_role.app.name
}

resource "aws_iam_role_policy" "app" {
  name = "detector-release-credentials-logs"
  role = aws_iam_role.app.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      { Effect = "Allow", Action = ["s3:GetObject"], Resource = "${aws_s3_bucket.releases.arn}/detector-*.zip" },
      { Effect = "Allow", Action = ["secretsmanager:GetSecretValue"], Resource = aws_db_instance.history.master_user_secret[0].secret_arn },
      { Effect = "Allow", Action = ["logs:CreateLogStream", "logs:PutLogEvents"], Resource = "${aws_cloudwatch_log_group.application.arn}:log-stream:*" },
      { Effect = "Allow", Action = ["logs:DescribeLogStreams"], Resource = "${aws_cloudwatch_log_group.application.arn}:*" }
    ]
  })
}

resource "aws_lb" "public" {
  name                       = local.name
  load_balancer_type         = "application"
  security_groups            = [aws_security_group.alb.id]
  subnets                    = [for subnet in aws_subnet.public : subnet.id]
  drop_invalid_header_fields = true
}

resource "aws_lb_target_group" "app" {
  name                 = local.name
  port                 = local.app_port
  protocol             = "HTTP"
  vpc_id               = aws_vpc.demo.id
  deregistration_delay = 30
  health_check {
    path                = "/healthz"
    matcher             = "200"
    interval            = 15
    timeout             = 5
    healthy_threshold   = 2
    unhealthy_threshold = 2
  }
}

resource "aws_lb_listener" "web" {
  load_balancer_arn = aws_lb.public.arn
  port              = local.web_port
  protocol          = local.uses_https ? "HTTPS" : "HTTP"
  certificate_arn   = local.uses_https ? var.acm_certificate_arn : null
  ssl_policy        = local.uses_https ? "ELBSecurityPolicy-TLS13-1-2-2021-06" : null
  default_action {
    type             = "forward"
    target_group_arn = aws_lb_target_group.app.arn
  }
}

resource "aws_launch_template" "app" {
  name_prefix   = "${local.name}-"
  image_id      = data.aws_ssm_parameter.ami.value
  instance_type = "t3.micro"
  user_data = base64encode(templatefile("${path.module}/bootstrap.sh.tftpl", {
    region        = var.region
    release_uri   = "s3://${aws_s3_bucket.releases.id}/${aws_s3_object.app.key}"
    release_sha   = data.archive_file.app.output_sha256
    db_host       = aws_db_instance.history.address
    db_name       = aws_db_instance.history.db_name
    db_secret_arn = aws_db_instance.history.master_user_secret[0].secret_arn
    log_group     = aws_cloudwatch_log_group.application.name
    secure_cookie = local.uses_https ? "1" : "0"
    app_port      = local.app_port
  }))

  iam_instance_profile {
    arn = aws_iam_instance_profile.app.arn
  }

  network_interfaces {
    associate_public_ip_address = true
    security_groups             = [aws_security_group.app.id]
    delete_on_termination       = true
  }

  metadata_options {
    http_endpoint               = "enabled"
    http_tokens                 = "required"
    http_put_response_hop_limit = 1
  }

  credit_specification {
    cpu_credits = "standard"
  }

  block_device_mappings {
    device_name = "/dev/xvda"
    ebs {
      encrypted             = true
      delete_on_termination = true
      volume_type           = "gp3"
      volume_size           = 8
    }
  }
}

resource "aws_autoscaling_group" "app" {
  name                      = local.name
  min_size                  = 2
  max_size                  = 2
  desired_capacity          = 2
  vpc_zone_identifier       = [for subnet in aws_subnet.public : subnet.id]
  target_group_arns         = [aws_lb_target_group.app.arn]
  health_check_type         = "ELB"
  health_check_grace_period = 480
  wait_for_capacity_timeout = "15m"
  min_elb_capacity          = 2
  enabled_metrics           = ["GroupInServiceInstances", "GroupDesiredCapacity"]

  launch_template {
    id      = aws_launch_template.app.id
    version = aws_launch_template.app.latest_version
  }

  instance_refresh {
    strategy = "Rolling"
    preferences {
      min_healthy_percentage = 50
      max_healthy_percentage = 100
      instance_warmup        = 240
    }
  }

  tag {
    key                 = "Name"
    value               = local.name
    propagate_at_launch = true
  }

  tag {
    key                 = "Project"
    value               = local.name
    propagate_at_launch = true
  }

  depends_on = [
    aws_iam_role_policy.app,
    aws_lb_listener.web,
    aws_route_table_association.public,
    aws_route_table_association.database,
    aws_vpc_security_group_ingress_rule.app_from_alb,
    aws_vpc_security_group_ingress_rule.database_from_app,
    aws_vpc_security_group_egress_rule.alb_to_app,
    aws_vpc_security_group_egress_rule.app_to_database,
    aws_vpc_security_group_egress_rule.app_https,
  ]
}
