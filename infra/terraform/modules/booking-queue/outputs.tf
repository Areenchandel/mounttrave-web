output "queue_arn" {
  value = aws_sqs_queue.main.arn
}

output "queue_url" {
  value = aws_sqs_queue.main.url
}

output "dead_letter_queue_name" {
  value = aws_sqs_queue.dead_letter.name
}

output "dead_letter_queue_url" {
  value = aws_sqs_queue.dead_letter.url
}

output "api_role_arn" {
  value = one([for k, r in aws_iam_role.app : r.arn if k == "api"])
}

output "worker_role_arn" {
  value = one([for k, r in aws_iam_role.app : r.arn if k == "worker"])
}
