variable "localstack_url" {
  description = "Where LocalStack listens. compose.yml sets it to http://localstack:4566."
  type        = string
  default     = "http://localhost:4566"

  validation {
    condition     = contains(["http://localhost:4566", "http://localstack:4566"], var.localstack_url)
    error_message = "Only LocalStack is allowed here, so that this can never create paid AWS resources."
  }
}
