variable "alert_email" {
  description = "Gets the budget warnings and the alarms. aws.sh asks for it and keeps it out of Git."
  type        = string
}

variable "region" {
  type    = string
  default = "ap-south-1" # Mumbai
}

variable "monthly_budget_usd" {
  description = "Emails go out at 50 % and 100 % of this, counted before credits."
  type        = number
  default     = 40
}

variable "server_type" {
  description = "Must be an x86 type: CI builds and tests the image for x86."
  type        = string
  default     = "t3.micro"
}

variable "extra_env" {
  description = "More settings for the API and the worker, by name. Not for secrets: the values are kept in the state file."
  type        = map(string)
  default     = {}
}
