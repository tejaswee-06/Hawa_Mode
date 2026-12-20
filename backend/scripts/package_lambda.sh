#!/usr/bin/env bash
# Build AWS Lambda bundles (linux arm64, Python 3.12). Nothing is uploaded or deployed by this script.
#   ./scripts/package_lambda.sh          -> build/lambda      collector + normalizer (stdlib + boto3 from the runtime)
#   ./scripts/package_lambda.sh api      -> build/lambda_api  whole FastAPI app via Mangum (+ numpy, networkx, fastapi, mangum, requests)
#   ./scripts/package_lambda.sh all      -> both, plus zip files and a size report
# Excluded on purpose: tests, fixtures, CPCB datasets, models, reports, .venv, caches, .env and secrets.
set -euo pipefail
cd "$(dirname "$0")/.."
PY=${PYTHON:-python3}
PIP="$PY -m pip"
# Lambda python3.12 runs on Amazon Linux 2023 (glibc 2.34): manylinux_2_28 wheels are compatible.
ARCH=${LAMBDA_ARCH:-aarch64}   # LAMBDA_ARCH=x86_64 builds a bundle you can smoke-test on an x86 PC
PLAT=(--platform manylinux_2_28_${ARCH} --platform manylinux2014_${ARCH} --implementation cp --python-version 3.12 --only-binary=:all:)

clean() { find "$1" \( -name __pycache__ -o -name "*.pyc" \) -prune -exec rm -rf {} + 2>/dev/null || true; }

build_ingest() {
  rm -rf build/lambda && mkdir -p build/lambda/backend
  for p in __init__.py config.py logging_utils.py contracts storage ingestion aws; do cp -r "backend/$p" build/lambda/backend/; done
  rm -rf build/lambda/backend/aws/lambdas/api_handler.py build/lambda/backend/aws/lambdas/route_api_handler.py
  clean build/lambda
  echo "ingestion bundle -> build/lambda ($(du -sh build/lambda | cut -f1))"
}

build_api() {
  rm -rf build/lambda_api && mkdir -p build/lambda_api/backend build/lambda_api/data
  cp backend/__init__.py backend/config.py backend/logging_utils.py backend/voice_agent.py build/lambda_api/backend/
  for p in api contracts storage ingestion aws routing exposure geospatial departure benchmark; do cp -r "backend/$p" build/lambda_api/backend/; done
  # advisory (Bedrock + deterministic fallback) only - the CPCB ML stack is too large for a zip Lambda
  mkdir -p build/lambda_api/backend/intelligence
  cp backend/intelligence/__init__.py backend/intelligence/advisory_bridge.py backend/intelligence/strategy.py build/lambda_api/backend/intelligence/
  cp -r backend/intelligence/genai build/lambda_api/backend/intelligence/
  cp -r data/config build/lambda_api/data/config
  mkdir -p build/lambda_api/voice && cp ../voice/*.txt ../voice/*.json build/lambda_api/voice/ 2>/dev/null || true
  $PIP install "${PLAT[@]}" -q -t build/lambda_api \
    numpy==2.5.5 networkx==3.7 fastapi==0.168.3 pydantic==2.14.4 mangum==0.22.0 requests==2.34.2 tzdata==2026.6
  # boto3/botocore are provided by the Lambda Python runtime
  rm -rf build/lambda_api/boto3* build/lambda_api/botocore* build/lambda_api/s3transfer* build/lambda_api/bin
  clean build/lambda_api
  echo "API bundle -> build/lambda_api ($(du -sh build/lambda_api | cut -f1) unzipped; Lambda limit 250 MB)"
}

case "${1:-ingest}" in
  api) build_api ;;
  all)
    build_ingest; build_api
    (cd build/lambda && zip -qr ../hawamode-ingestion.zip .)
    (cd build/lambda_api && zip -qr ../hawamode-api.zip .)
    ls -la build/*.zip
    ;;
  *) build_ingest ;;
esac
