#!/usr/bin/env bash
# Build Lambda bundles for a FUTURE AWS deployment (deployment is postponed; nothing is uploaded).
#   ./scripts/package_lambda.sh            -> build/lambda       (collector + normalizer: stdlib + runtime boto3)
#   ./scripts/package_lambda.sh route      -> build/lambda_route (route API: + numpy, networkx for linux arm64)
set -euo pipefail
cd "$(dirname "$0")/.."
if [[ "${1:-}" == "route" ]]; then
  rm -rf build/lambda_route && mkdir -p build/lambda_route
  cp -r backend build/lambda_route/ && cp -r data/config build/lambda_route/data_config_tmp
  mkdir -p build/lambda_route/data && mv build/lambda_route/data_config_tmp build/lambda_route/data/config
  pip install --platform manylinux2014_aarch64 --only-binary=:all: --python-version 3.12 -t build/lambda_route numpy==2.5.5 networkx==3.7
  find build/lambda_route -name __pycache__ -type d -prune -exec rm -rf {} +
  echo "packaged -> build/lambda_route ($(du -sh build/lambda_route | cut -f1))"
else
  rm -rf build/lambda && mkdir -p build/lambda/backend
  for p in __init__.py config.py logging_utils.py contracts storage ingestion aws; do cp -r "backend/$p" build/lambda/backend/; done
  find build/lambda -name __pycache__ -type d -prune -exec rm -rf {} +
  echo "packaged -> build/lambda ($(du -sh build/lambda | cut -f1))"
fi
