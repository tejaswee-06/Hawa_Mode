#!/usr/bin/env bash
# Build the Lambda bundle (stdlib + boto3 from the runtime only; osmnx/geopandas are NOT shipped).
set -euo pipefail
cd "$(dirname "$0")/.."
rm -rf build/lambda && mkdir -p build/lambda/backend
for p in __init__.py config.py contracts.py logging_utils.py ingestion aws lambdas; do cp -r "backend/$p" build/lambda/backend/; done
find build/lambda -name __pycache__ -type d -prune -exec rm -rf {} +
echo "packaged -> build/lambda ($(du -sh build/lambda | cut -f1))"
