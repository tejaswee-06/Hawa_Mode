#!/usr/bin/env bash
# Usage: AWS_PROFILE=<profile> ./scripts/deploy.sh [AlarmEmail]
# Requires: AWS CLI v2 + AWS SAM CLI, credentials with permission to create the stack's resources.
set -euo pipefail
cd "$(dirname "$0")/.."
REGION="${HAWA_REGION:-ap-south-1}"
STACK="${HAWA_STACK:-hawa-mode-pipeline}"
./scripts/package_lambda.sh
sam validate --template-file infrastructure/template.yaml --region "$REGION" --lint
sam deploy --template-file infrastructure/template.yaml --stack-name "$STACK" --region "$REGION" \
  --capabilities CAPABILITY_IAM --resolve-s3 --no-fail-on-empty-changeset \
  --parameter-overrides "AlarmEmail=${1:-}"
echo "Deployed. Next: python scripts/smoke_live.py"
