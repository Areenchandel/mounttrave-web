output "queue_url" {
  value = aws_sqs_queue.main.url
}

output "dead_letter_queue_url" {
  value = aws_sqs_queue.dead_letter.url
}

output "api_role_arn" {
  value = aws_iam_role.app["api"].arn
}

output "worker_role_arn" {
  value = aws_iam_role.app["worker"].arn
}
