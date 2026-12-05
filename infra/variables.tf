variable "region" {
  description = "AWS Region for all resources and any optional ACM certificate."
  type        = string
  default     = "us-east-1"
}

variable "assignment_account_id" {
  description = "12-digit ID of the verified assignment-only AWS account."
  type        = string
  validation {
    condition     = can(regex("^[0-9]{12}$", var.assignment_account_id))
    error_message = "Enter the 12-digit ID of the assignment account."
  }
}

variable "operator_cidr" {
  description = "Operator's current public IPv4 address with /32; ALB access is limited to it."
  type        = string
  validation {
    condition     = can(cidrnetmask(var.operator_cidr)) && endswith(var.operator_cidr, "/32")
    error_message = "Enter a single public IPv4 address as an IPv4 /32."
  }
}

variable "acm_certificate_arn" {
  description = "Optional issued ACM certificate ARN for HTTPS. Use the certificate's DNS name for the ALB."
  type        = string
  default     = ""
}

variable "db_multi_az" {
  description = "Enable an RDS standby in another AZ if the account and demo budget allow it."
  type        = bool
  default     = false
}

variable "db_instance_class" {
  description = "RDS PostgreSQL instance class available to the assignment account."
  type        = string
  default     = "db.t4g.micro"
}
