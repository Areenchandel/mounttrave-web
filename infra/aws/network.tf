# One network. The server is in a public subnet, so that it can reach AWS services without a NAT gateway (about
# $40 a month). No visitor can reach it directly: the firewall below only lets CloudFront in.
# The database is in private subnets, which have no route to the internet at all.
locals {
  # Written out instead of asked from AWS: a new zone could change the order, and that would replace the database.
  zones = ["${var.region}a", "${var.region}b"]
}

resource "aws_vpc" "main" {
  #checkov:skip=CKV2_AWS_11:Flow logs are charged per GB
  cidr_block           = "10.0.0.0/16"
  enable_dns_hostnames = true
  tags                 = { Name = "mounttrave" }
}

resource "aws_internet_gateway" "main" {
  vpc_id = aws_vpc.main.id
}

resource "aws_subnet" "public" {
  vpc_id            = aws_vpc.main.id
  cidr_block        = "10.0.0.0/24"
  availability_zone = local.zones[0]
  tags              = { Name = "mounttrave-public" }
}

resource "aws_route_table" "public" {
  vpc_id = aws_vpc.main.id

  route {
    cidr_block = "0.0.0.0/0"
    gateway_id = aws_internet_gateway.main.id
  }
}

resource "aws_route_table_association" "public" {
  subnet_id      = aws_subnet.public.id
  route_table_id = aws_route_table.public.id
}

resource "aws_subnet" "private" {
  count = 2 # RDS insists on two zones, even for one database

  vpc_id            = aws_vpc.main.id
  cidr_block        = "10.0.${10 + count.index}.0/24"
  availability_zone = local.zones[count.index]
  tags              = { Name = "mounttrave-private-${count.index + 1}" }
}

# The network's built-in firewall group, emptied so that nothing can use it by accident.
resource "aws_default_security_group" "unused" {
  vpc_id = aws_vpc.main.id
}

data "aws_ec2_managed_prefix_list" "cloudfront" {
  name = "com.amazonaws.global.cloudfront.origin-facing"
}

resource "aws_security_group" "server" {
  name        = "mounttrave-server"
  description = "HTTP from CloudFront only. No SSH: AWS Systems Manager is used instead"
  vpc_id      = aws_vpc.main.id
}

resource "aws_vpc_security_group_ingress_rule" "server_from_cloudfront" {
  #checkov:skip=CKV_AWS_260:Open to CloudFront's address list only, not to the internet
  security_group_id = aws_security_group.server.id
  description       = "CloudFront"
  prefix_list_id    = data.aws_ec2_managed_prefix_list.cloudfront.id
  ip_protocol       = "tcp"
  from_port         = 80
  to_port           = 80
}

# trivy:ignore:AWS-0104 The server downloads updates and Docker images, and calls AWS services
resource "aws_vpc_security_group_egress_rule" "server_out" {
  security_group_id = aws_security_group.server.id
  description       = "Updates, Docker images, AWS services"
  cidr_ipv4         = "0.0.0.0/0"
  ip_protocol       = "-1"
}

resource "aws_security_group" "database" {
  name        = "mounttrave-database"
  description = "PostgreSQL from the server only"
  vpc_id      = aws_vpc.main.id
}

resource "aws_vpc_security_group_ingress_rule" "database_from_server" {
  security_group_id            = aws_security_group.database.id
  description                  = "API and worker"
  referenced_security_group_id = aws_security_group.server.id
  ip_protocol                  = "tcp"
  from_port                    = 5432
  to_port                      = 5432
}
