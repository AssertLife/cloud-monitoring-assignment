variable "region" {
  description = "Use the AWS Region assigned to your project."
  type        = string
  default     = "us-east-1"
}

variable "assignment_account_id" {
  description = "The 12-digit AWS account ID for this assignment."
  type        = string
  validation {
    condition     = can(regex("^[0-9]{12}$", var.assignment_account_id))
    error_message = "Enter the 12-digit ID of the assignment account."
  }
}

variable "operator_cidr" {
  description = "Your current public IPv4 address with /32. Only this address can reach the ALB."
  type        = string
  validation {
    condition     = can(cidrnetmask(var.operator_cidr)) && endswith(var.operator_cidr, "/32")
    error_message = "Enter a single public IPv4 address as an IPv4 /32."
  }
}

variable "acm_certificate_arn" {
  description = "To use HTTPS, enter an issued ACM certificate ARN from the same Region."
  type        = string
  default     = ""
}

variable "db_multi_az" {
  description = "Add an RDS standby in another zone if the account and budget allow it."
  type        = bool
  default     = false
}

variable "db_instance_class" {
  description = "A PostgreSQL instance class available in the assignment account."
  type        = string
  default     = "db.t4g.micro"
}
