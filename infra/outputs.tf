output "alb_dns" {
  value = aws_lb.public.dns_name
}

output "demo_url" {
  value       = local.uses_https ? "https://<certificate-dns-name>" : "http://${aws_lb.public.dns_name}"
  description = "For HTTPS, create the protected DNS record pointing to alb_dns before opening the site."
}

output "target_group_arn" {
  value = aws_lb_target_group.app.arn
}

output "load_balancer_arn" {
  value = aws_lb.public.arn
}

output "autoscaling_group" {
  value = aws_autoscaling_group.app.name
}

output "database_identifier" {
  value = aws_db_instance.history.identifier
}

output "release_bucket" {
  value = aws_s3_bucket.releases.id
}

output "vpc_id" {
  value = aws_vpc.demo.id
}

output "log_group" {
  value = aws_cloudwatch_log_group.application.name
}

output "dashboard_name" {
  value = aws_cloudwatch_dashboard.demo.dashboard_name
}
