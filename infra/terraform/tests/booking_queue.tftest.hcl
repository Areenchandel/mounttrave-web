# `terraform test`: fast checks of the rules that matter, with a pretend AWS (no Docker, no network calls).
mock_provider "aws" {
  mock_resource "aws_sqs_queue" {
    defaults = { arn = "arn:aws:sqs:ap-south-1:000000000000:mock" }
  }
}

variables {
  name = "test"
}

run "failed_messages_reach_the_dead_letter_queue" {
  module {
    source = "./modules/booking-queue"
  }

  assert {
    condition     = jsondecode(aws_sqs_queue.main.redrive_policy).maxReceiveCount == 5
    error_message = "A message must move to the dead-letter queue after 5 attempts."
  }
  assert {
    condition     = aws_sqs_queue.dead_letter.message_retention_seconds == 1209600
    error_message = "Failed messages must be kept for 14 days."
  }
}

run "roles_have_least_privilege" {
  module {
    source = "./modules/booking-queue"
  }

  assert {
    condition = toset(jsondecode(aws_iam_role_policy.app["api"].policy).Statement[0].Action) == toset([
      "sqs:SendMessage", "sqs:GetQueueAttributes",
    ])
    error_message = "The API may only send messages and read the queue's attributes."
  }
  assert {
    condition = alltrue([
      for p in aws_iam_role_policy.app : alltrue([
        for s in jsondecode(p.policy).Statement : s.Resource == aws_sqs_queue.main.arn && !strcontains(jsonencode(s.Action), "*")
      ])
    ])
    error_message = "No wildcards: every permission must be on the booking queue only."
  }
}
