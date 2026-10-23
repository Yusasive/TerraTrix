#!/bin/bash
# Creates the local equivalents of the AWS resources in ARCHITECTURE §5 and §10.1.
set -euo pipefail

for bucket in tt-raw-local tt-processed-local tt-reports-local tt-uploads-local; do
  awslocal s3 mb "s3://${bucket}" || true
done

for queue in tt-batch tt-pdf tt-webhook tt-email tt-maintenance; do
  awslocal sqs create-queue --queue-name "${queue}-dlq" >/dev/null
  dlq_arn=$(awslocal sqs get-queue-attributes --queue-url "http://localhost:4566/000000000000/${queue}-dlq" \
    --attribute-names QueueArn --query 'Attributes.QueueArn' --output text)
  awslocal sqs create-queue --queue-name "${queue}" \
    --attributes "{\"RedrivePolicy\":\"{\\\"deadLetterTargetArn\\\":\\\"${dlq_arn}\\\",\\\"maxReceiveCount\\\":\\\"3\\\"}\"}" >/dev/null
done

awslocal kms create-key --description "tt-coords-local" >/dev/null
echo "LocalStack resources ready."
