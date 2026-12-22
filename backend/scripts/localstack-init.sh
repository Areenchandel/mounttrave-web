#!/bin/sh
# Booking queue + dead-letter queue (5 attempts). Idempotent: safe to re-run.
# Runs in the `sqs-init` compose service against $AWS_ENDPOINT_URL (LocalStack).
set -eu
aws() { awslocal "$@"; }
DLQ_URL=$(aws sqs create-queue --queue-name booking-events-dlq --query QueueUrl --output text)
DLQ_ARN=$(aws sqs get-queue-attributes --queue-url "$DLQ_URL" --attribute-names QueueArn --query Attributes.QueueArn --output text)
aws sqs create-queue --queue-name booking-events --attributes "{
  \"VisibilityTimeout\": \"30\",
  \"ReceiveMessageWaitTimeSeconds\": \"10\",
  \"RedrivePolicy\": \"{\\\"deadLetterTargetArn\\\":\\\"${DLQ_ARN}\\\",\\\"maxReceiveCount\\\":\\\"5\\\"}\"
}" >/dev/null
echo "SQS ready: booking-events (DLQ: booking-events-dlq)"
