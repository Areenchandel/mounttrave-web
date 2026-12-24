# `terraform test`: the rules that keep this safe and cheap, checked with a pretend AWS.
mock_provider "aws" {
  mock_resource "aws_sqs_queue" {
    defaults = { arn = "arn:aws:sqs:ap-south-1:000000000000:mock" }
  }
  mock_resource "aws_iam_role" {
    defaults = { arn = "arn:aws:iam::000000000000:role/mock" }
  }
  mock_resource "aws_sns_topic" {
    defaults = { arn = "arn:aws:sns:ap-south-1:000000000000:mock" }
  }
  mock_resource "aws_instance" {
    defaults = { arn = "arn:aws:ec2:ap-south-1:000000000000:instance/i-mock" }
  }
  mock_resource "aws_ssm_parameter" {
    defaults = { arn = "arn:aws:ssm:ap-south-1:000000000000:parameter/mock" }
  }
}

variables {
  alert_email = "test@example.com"
}

run "safe_and_cheap" {
  assert {
    condition     = !aws_db_instance.main.publicly_accessible && aws_db_instance.main.storage_encrypted
    error_message = "The database must be private and encrypted."
  }
  assert {
    condition = (aws_vpc_security_group_ingress_rule.server_from_cloudfront.cidr_ipv4 == null
    && aws_vpc_security_group_ingress_rule.database_from_server.cidr_ipv4 == null)
    error_message = "No firewall rule may let an address range in: only CloudFront, and the server to the database."
  }
  assert {
    condition     = aws_db_instance.main.instance_class == "db.t4g.micro" && !aws_db_instance.main.multi_az && aws_db_instance.main.max_allocated_storage == null
    error_message = "The database must stay on the smallest size and must not grow by itself."
  }
  assert {
    condition     = one(aws_instance.server.credit_specification).cpu_credits == "standard"
    error_message = "'unlimited' can cost extra when the server is busy."
  }
  assert {
    condition     = !aws_budgets_budget.monthly.cost_types[0].include_credit && length(aws_budgets_budget.monthly.notification) == 3
    error_message = "The budget must warn about real usage, before credits."
  }
}
