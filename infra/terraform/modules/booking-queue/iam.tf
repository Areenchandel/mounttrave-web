# One role per program, each with only the SQS calls its code makes
# (backend/app/messaging/sqs_queue.py) and only on the booking queue.
locals {
  permissions = {
    api = [
      "sqs:SendMessage",        # publish a new booking
      "sqs:GetQueueAttributes", # /readyz and the status page
    ]
    worker = [
      "sqs:ReceiveMessage",
      "sqs:DeleteMessage",           # booking done
      "sqs:ChangeMessageVisibility", # retry later
      "sqs:SendMessage",             # re-publish a booking stuck in PENDING
    ]
  }
}

resource "aws_iam_role" "app" {
  for_each = var.create_roles ? local.permissions : {}

  name = "${var.name}-${each.key}"

  # Who may use the role: containers on ECS, the AWS service that would run the backend's Docker image.
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Action    = "sts:AssumeRole"
      Principal = { Service = "ecs-tasks.amazonaws.com" }
    }]
  })
}

resource "aws_iam_role_policy" "app" {
  for_each = aws_iam_role.app

  name = "booking-queue"
  role = each.value.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect   = "Allow"
      Action   = local.permissions[each.key]
      Resource = aws_sqs_queue.main.arn
    }]
  })
}
