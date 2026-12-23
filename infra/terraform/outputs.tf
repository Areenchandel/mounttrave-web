output "queue_url" {
  description = "QUEUE_URL for the API and the worker."
  value       = module.booking_queue.queue_url
}

output "dead_letter_queue_url" {
  value = module.booking_queue.dead_letter_queue_url
}

output "api_role_arn" {
  value = module.booking_queue.api_role_arn
}

output "worker_role_arn" {
  value = module.booking_queue.worker_role_arn
}
