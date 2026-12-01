variable "cloud_provider" {
  type        = string
  default     = "aws"
  description = "Target cloud hosting for Mission Control: aws | azure"
  validation {
    condition     = contains(["aws", "azure"], var.cloud_provider)
    error_message = "cloud_provider must be 'aws' or 'azure'."
  }
}

variable "environment" {
  type    = string
  default = "production"
}

variable "container_image" {
  type        = string
  description = "Container image URI hosting Mission Control FastAPI + built static React UI."
}

variable "port" {
  type    = number
  default = 8000
}

variable "allowed_cidr_blocks" {
  type        = list(string)
  default     = ["10.0.0.0/8"]
  description = "Corporate VPN / private network CIDRs permitted to access Mission Control."
}
