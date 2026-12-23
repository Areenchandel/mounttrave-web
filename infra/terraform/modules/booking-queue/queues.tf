# The API puts one message here per booking; the worker takes it and confirms the booking.
resource "aws_sqs_queue" "main" {
  name                       = var.name
  visibility_timeout_seconds = var.visibility_timeout_s
  receive_wait_time_seconds  = 10 # long polling: fewer empty requests
  sqs_managed_sse_enabled    = true

  redrive_policy = jsonencode({
    deadLetterTargetArn = aws_sqs_queue.dead_letter.arn
    maxReceiveCount     = var.max_attempts
  })
}

# Messages that failed every attempt wait here for a person, instead of being retried forever.
resource "aws_sqs_queue" "dead_letter" {
  name                      = "${var.name}-dlq"
  message_retention_seconds = 14 * 24 * 60 * 60 # the maximum, 14 days
  sqs_managed_sse_enabled   = true
}
