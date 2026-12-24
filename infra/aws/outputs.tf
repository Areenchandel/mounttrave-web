output "api_url" {
  value = "https://${aws_cloudfront_distribution.api.domain_name}"
}

output "region" {
  value = var.region
}

output "image_repository" {
  value = aws_ecr_repository.api.repository_url
}

output "server_id" {
  value = aws_instance.server.id
}

output "database_id" {
  value = aws_db_instance.main.identifier
}
