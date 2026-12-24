# Settings and secrets for the containers, in SSM Parameter Store (free). server/deploy.sh turns everything under
# /mounttrave/env/ into environment variables. The secrets are "write-only": Terraform passes them on but never
# keeps them in its state file.
ephemeral "random_password" "new" {
  for_each = toset(["db", "jwt"])
  length   = 48
  special  = false # goes into a URL
}

resource "aws_ssm_parameter" "db_password" {
  #checkov:skip=CKV_AWS_337:Encrypted with the free AWS key; an own key costs $1 a month
  name             = "/mounttrave/db-password"
  type             = "SecureString"
  value_wo         = ephemeral.random_password.new["db"].result
  value_wo_version = 1
}

# Read back, instead of using the random value directly: when a run stops halfway, the next one makes a new random
# value, and the database would get a different password than the one stored here.
ephemeral "aws_ssm_parameter" "db_password" {
  arn = aws_ssm_parameter.db_password.arn
}

resource "aws_ssm_parameter" "database_url" {
  #checkov:skip=CKV_AWS_337:Encrypted with the free AWS key; an own key costs $1 a month
  name             = "/mounttrave/env/DATABASE_URL"
  type             = "SecureString"
  value_wo         = "postgresql://mounttrave:${ephemeral.aws_ssm_parameter.db_password.value}@${aws_db_instance.main.endpoint}/mounttrave"
  value_wo_version = 1
}

resource "aws_ssm_parameter" "jwt_secret" {
  #checkov:skip=CKV_AWS_337:Encrypted with the free AWS key; an own key costs $1 a month
  name             = "/mounttrave/env/JWT_SECRET"
  type             = "SecureString"
  value_wo         = ephemeral.random_password.new["jwt"].result
  value_wo_version = 1
}

resource "aws_ssm_parameter" "plain" {
  #checkov:skip=CKV2_AWS_34:Not secret
  for_each = merge({
    QUEUE_URL  = module.booking_queue.queue_url
    AWS_REGION = var.region
  }, var.google_client_id == "" ? {} : { GOOGLE_CLIENT_ID = var.google_client_id })

  name  = "/mounttrave/env/${each.key}"
  type  = "String"
  value = each.value
}
