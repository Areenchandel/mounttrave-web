variable "name" {
  description = "Queue name. The dead-letter queue and the roles are named after it."
  type        = string
}

variable "visibility_timeout_s" {
  description = "How long a message stays hidden while a worker handles it."
  type        = number
  default     = 30
}

variable "max_attempts" {
  description = "Failed attempts before a message moves to the dead-letter queue."
  type        = number
  default     = 5
}

variable "create_roles" {
  description = "Make the ECS roles in iam.tf. infra/aws has one server with one role, so it turns this off."
  type        = bool
  default     = true
}
