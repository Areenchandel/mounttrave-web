resource "aws_cloudwatch_log_group" "app" {
  #checkov:skip=CKV_AWS_158:Encrypted with the free AWS key; an own key costs $1 a month
  #checkov:skip=CKV_AWS_338:A year of logs would cost money
  name              = "/mounttrave"
  retention_in_days = 7
}

# trivy:ignore:AWS-0095 Holds only alarm texts, and CloudWatch can't write to a topic that uses the free AWS key
resource "aws_sns_topic" "alerts" {
  #checkov:skip=CKV_AWS_26:Holds only alarm texts, and CloudWatch can't write to a topic that uses the free AWS key
  name = "mounttrave-alerts"
}

resource "aws_sns_topic_subscription" "email" {
  topic_arn = aws_sns_topic.alerts.arn
  protocol  = "email"
  endpoint  = var.alert_email
}

locals {
  alarms = {
    server-broken = {
      text       = "The server fails AWS's health checks."
      namespace  = "AWS/EC2", metric = "StatusCheckFailed", statistic = "Maximum", above = true, limit = 0
      dimensions = { InstanceId = aws_instance.server.id }
    }
    bookings-failed = {
      text       = "A booking failed 5 times and is waiting in the dead-letter queue."
      namespace  = "AWS/SQS", metric = "ApproximateNumberOfMessagesVisible", statistic = "Maximum", above = true, limit = 0
      dimensions = { QueueName = module.booking_queue.dead_letter_queue_name }
    }
    database-almost-full = {
      text       = "The database has less than 2 GB left."
      namespace  = "AWS/RDS", metric = "FreeStorageSpace", statistic = "Minimum", above = false, limit = 2 * 1024 * 1024 * 1024
      dimensions = { DBInstanceIdentifier = aws_db_instance.main.identifier }
    }
  }
}

resource "aws_cloudwatch_metric_alarm" "this" {
  for_each = local.alarms

  alarm_name          = "mounttrave-${each.key}"
  alarm_description   = each.value.text
  namespace           = each.value.namespace
  metric_name         = each.value.metric
  dimensions          = each.value.dimensions
  statistic           = each.value.statistic
  comparison_operator = each.value.above ? "GreaterThanThreshold" : "LessThanThreshold"
  threshold           = each.value.limit
  period              = 300
  evaluation_periods  = 2
  treat_missing_data  = "notBreaching" # no numbers while it is stopped on purpose
  alarm_actions       = [aws_sns_topic.alerts.arn]
}

# Counts what the account uses before credits. Otherwise it would show $0 until the credits are gone.
resource "aws_budgets_budget" "monthly" {
  name         = "mounttrave-monthly"
  budget_type  = "COST"
  time_unit    = "MONTHLY"
  limit_unit   = "USD"
  limit_amount = tostring(var.monthly_budget_usd)

  cost_types {
    include_credit = false
  }

  dynamic "notification" {
    for_each = { half = [50, "ACTUAL"], all = [100, "ACTUAL"], soon = [100, "FORECASTED"] }

    content {
      comparison_operator        = "GREATER_THAN"
      threshold                  = notification.value[0]
      threshold_type             = "PERCENTAGE"
      notification_type          = notification.value[1]
      subscriber_email_addresses = [var.alert_email]
    }
  }
}
