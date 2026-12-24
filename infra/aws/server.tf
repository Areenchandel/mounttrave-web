module "booking_queue" {
  source = "../terraform/modules/booking-queue"

  name         = "mounttrave-bookings"
  create_roles = false
}

# Private store for the Docker image. aws.sh copies the image that CI tested into it.
resource "aws_ecr_repository" "api" {
  #checkov:skip=CKV_AWS_136:Encrypted with the free AWS key; an own key costs $1 a month
  name                 = "mounttrave-api"
  image_tag_mutability = "IMMUTABLE"
  force_delete         = true # images can always be copied again

  image_scanning_configuration {
    scan_on_push = true
  }
}

resource "aws_ecr_lifecycle_policy" "api" {
  repository = aws_ecr_repository.api.name
  policy = jsonencode({
    rules = [{
      rulePriority = 1
      description  = "Keep the last 3 images, enough to go back"
      selection    = { tagStatus = "any", countType = "imageCountMoreThan", countNumber = 3 }
      action       = { type = "expire" }
    }]
  })
}

# What the server may do. It has no keys: AWS hands it short-lived ones through this role.
resource "aws_iam_role" "server" {
  name = "mounttrave-server"
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Action    = "sts:AssumeRole"
      Principal = { Service = "ec2.amazonaws.com" }
    }]
  })
}

resource "aws_iam_role_policy" "server" {
  name = "mounttrave"
  role = aws_iam_role.server.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid    = "BookingQueue" # the calls in backend/app/messaging/sqs_queue.py
        Effect = "Allow"
        Action = [
          "sqs:SendMessage", "sqs:ReceiveMessage", "sqs:DeleteMessage", "sqs:ChangeMessageVisibility", "sqs:GetQueueAttributes",
        ]
        Resource = module.booking_queue.queue_arn
      },
      {
        Sid      = "Settings"
        Effect   = "Allow"
        Action   = "ssm:GetParametersByPath"
        Resource = [for path in ["env", "env/*"] : "arn:aws:ssm:${var.region}:${data.aws_caller_identity.current.account_id}:parameter/mounttrave/${path}"]
      },
      {
        Sid      = "PullImage"
        Effect   = "Allow"
        Action   = ["ecr:BatchGetImage", "ecr:GetDownloadUrlForLayer", "ecr:BatchCheckLayerAvailability"]
        Resource = aws_ecr_repository.api.arn
      },
      {
        Sid      = "RegistryLogin" # AWS only accepts "*" for this one
        Effect   = "Allow"
        Action   = "ecr:GetAuthorizationToken"
        Resource = "*"
      },
      {
        Sid      = "WriteLogs"
        Effect   = "Allow"
        Action   = ["logs:CreateLogStream", "logs:PutLogEvents"]
        Resource = "${aws_cloudwatch_log_group.app.arn}:*"
      },
    ]
  })
}

data "aws_caller_identity" "current" {}

# Lets aws.sh run commands on the server through AWS Systems Manager, so no SSH port or key is needed.
resource "aws_iam_role_policy_attachment" "systems_manager" {
  role       = aws_iam_role.server.name
  policy_arn = "arn:aws:iam::aws:policy/AmazonSSMManagedInstanceCore"
}

resource "aws_iam_instance_profile" "server" {
  name = "mounttrave-server"
  role = aws_iam_role.server.name
}

data "aws_ssm_parameter" "amazon_linux" {
  name = "/aws/service/ami-amazon-linux-latest/al2023-ami-kernel-default-x86_64"
}

resource "aws_instance" "server" {
  #checkov:skip=CKV_AWS_88:Needs a public address to reach AWS without a NAT gateway; only CloudFront can connect to it
  #checkov:skip=CKV_AWS_126:Detailed monitoring is charged
  ami                         = data.aws_ssm_parameter.amazon_linux.insecure_value
  instance_type               = var.server_type
  subnet_id                   = aws_subnet.public.id
  vpc_security_group_ids      = [aws_security_group.server.id]
  associate_public_ip_address = true
  iam_instance_profile        = aws_iam_instance_profile.server.name
  ebs_optimized               = true
  user_data                   = file("${path.module}/server/setup.sh")

  credit_specification {
    cpu_credits = "standard" # slows down when it is busy for long, instead of costing extra
  }

  metadata_options {
    http_tokens                 = "required"
    http_put_response_hop_limit = 2 # containers are one step further away than the server itself
  }

  root_block_device {
    volume_size = 16
    volume_type = "gp3"
    encrypted   = true
  }

  tags = { Name = "mounttrave" }

  lifecycle {
    ignore_changes = [ami, user_data] # a newer Amazon Linux must not replace a running server
  }
}
