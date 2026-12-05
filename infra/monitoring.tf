resource "aws_cloudwatch_log_group" "application" {
  name              = "/demo/${local.name}"
  retention_in_days = 7
}

locals {
  alb_dim = { LoadBalancer = aws_lb.public.arn_suffix }
  target_dims = merge(local.alb_dim, {
    TargetGroup = aws_lb_target_group.app.arn_suffix
  })
}

resource "aws_cloudwatch_metric_alarm" "capacity" {
  alarm_name          = "${local.name}-fewer-than-two-healthy"
  alarm_description   = "Check target health reason codes, ASG activity and per-instance bootstrap logs."
  namespace           = "AWS/ApplicationELB"
  metric_name         = "HealthyHostCount"
  dimensions          = local.target_dims
  statistic           = "Minimum"
  period              = 60
  evaluation_periods  = 2
  threshold           = 2
  comparison_operator = "LessThanThreshold"
  treat_missing_data  = "breaching"
}

resource "aws_cloudwatch_metric_alarm" "errors" {
  for_each = {
    target = { metric = "HTTPCode_Target_5XX_Count", dimensions = local.target_dims }
    alb    = { metric = "HTTPCode_ELB_5XX_Count", dimensions = local.alb_dim }
  }
  alarm_name          = "${local.name}-${each.key}-5xx"
  alarm_description   = "Inspect ALB metrics, /readyz and the application request logs."
  namespace           = "AWS/ApplicationELB"
  metric_name         = each.value.metric
  dimensions          = each.value.dimensions
  statistic           = "Sum"
  period              = 60
  evaluation_periods  = 1
  threshold           = 3
  comparison_operator = "GreaterThanOrEqualToThreshold"
  treat_missing_data  = "notBreaching"
}

resource "aws_cloudwatch_dashboard" "demo" {
  dashboard_name = local.name
  dashboard_body = jsonencode({
    start = "-PT1H"
    widgets = [
      {
        type = "metric", x = 0, y = 0, width = 12, height = 6
        properties = {
          title = "Healthy targets and Auto Scaling capacity", region = var.region, period = 60, view = "timeSeries"
          metrics = [
            ["AWS/ApplicationELB", "HealthyHostCount", "LoadBalancer", local.alb_dim.LoadBalancer, "TargetGroup", local.target_dims.TargetGroup, { stat = "Minimum" }],
            ["AWS/AutoScaling", "GroupInServiceInstances", "AutoScalingGroupName", aws_autoscaling_group.app.name, { stat = "Average" }],
            ["AWS/AutoScaling", "GroupDesiredCapacity", "AutoScalingGroupName", aws_autoscaling_group.app.name, { stat = "Average" }]
          ]
          yAxis = { left = { min = 0 } }
        }
      },
      {
        type = "metric", x = 12, y = 0, width = 12, height = 6
        properties = {
          title = "EC2 CPU utilization (ASG average and max)", region = var.region, period = 300, view = "timeSeries"
          metrics = [
            ["AWS/EC2", "CPUUtilization", "AutoScalingGroupName", aws_autoscaling_group.app.name, { stat = "Average", label = "Average CPU" }],
            ["AWS/EC2", "CPUUtilization", "AutoScalingGroupName", aws_autoscaling_group.app.name, { stat = "Maximum", label = "Maximum CPU" }]
          ]
          yAxis = { left = { min = 0, max = 100 } }
        }
      },
      {
        type = "metric", x = 0, y = 6, width = 12, height = 6
        properties = {
          title = "Routed requests, success and redirects", region = var.region, period = 60, stat = "Sum"
          metrics = [
            ["AWS/ApplicationELB", "RequestCount", "LoadBalancer", local.alb_dim.LoadBalancer],
            ["AWS/ApplicationELB", "HTTPCode_Target_2XX_Count", "LoadBalancer", local.alb_dim.LoadBalancer, "TargetGroup", local.target_dims.TargetGroup],
            ["AWS/ApplicationELB", "HTTPCode_Target_3XX_Count", "LoadBalancer", local.alb_dim.LoadBalancer, "TargetGroup", local.target_dims.TargetGroup]
          ]
        }
      },
      {
        type = "metric", x = 12, y = 6, width = 12, height = 6
        properties = {
          title = "Failures by source and status class", region = var.region, period = 60, stat = "Sum"
          metrics = [
            ["AWS/ApplicationELB", "HTTPCode_Target_4XX_Count", "LoadBalancer", local.alb_dim.LoadBalancer, "TargetGroup", local.target_dims.TargetGroup],
            ["AWS/ApplicationELB", "HTTPCode_Target_5XX_Count", "LoadBalancer", local.alb_dim.LoadBalancer, "TargetGroup", local.target_dims.TargetGroup],
            ["AWS/ApplicationELB", "HTTPCode_ELB_4XX_Count", "LoadBalancer", local.alb_dim.LoadBalancer],
            ["AWS/ApplicationELB", "HTTPCode_ELB_5XX_Count", "LoadBalancer", local.alb_dim.LoadBalancer]
          ]
        }
      },
      {
        type = "metric", x = 0, y = 12, width = 12, height = 6
        properties = {
          title = "ALB target response time (p95)", region = var.region, period = 60, stat = "p95"
          metrics = [
            ["AWS/ApplicationELB", "TargetResponseTime", "LoadBalancer", local.alb_dim.LoadBalancer, "TargetGroup", local.target_dims.TargetGroup]
          ]
        }
      },
      {
        type = "metric", x = 12, y = 12, width = 12, height = 6
        properties = {
          title = "RDS connections", region = var.region, period = 60, stat = "Average"
          metrics = [
            ["AWS/RDS", "DatabaseConnections", "DBInstanceIdentifier", aws_db_instance.history.identifier]
          ]
        }
      }
    ]
  })
}
