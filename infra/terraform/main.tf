# The local environment: the booking queue module, pointed at LocalStack.
#
# LocalStack is a fake AWS that runs in Docker, so this costs nothing and needs no AWS account.
# Three things stop it from ever reaching a real one: the endpoints below, the fake keys, and
# allowed_account_ids (000000000000 is LocalStack's account; no real account has that number).
provider "aws" {
  region              = "ap-south-1"
  access_key          = "test"
  secret_key          = "test"
  allowed_account_ids = ["000000000000"]

  endpoints {
    iam = var.localstack_url
    sqs = var.localstack_url
    sts = var.localstack_url
  }

  default_tags {
    tags = {
      Project   = "mounttrave"
      ManagedBy = "terraform"
    }
  }
}

module "booking_queue" {
  source = "./modules/booking-queue"

  name = "booking-events" # the name QUEUE_URL expects in backend/docker-compose.yml
}
