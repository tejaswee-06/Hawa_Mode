# AWS deployment guide (region ap-south-1)

**Status: nothing here has been deployed or run against real AWS.** Everything below is the exact procedure.

## Prerequisites
Python 3.11+, AWS CLI v2, AWS SAM CLI, credentials via SSO/profile (`aws configure sso`; never access keys in files).
Caller needs permission to create: CloudFormation stacks, IAM roles, Lambda, S3, DynamoDB, EventBridge Scheduler, CloudWatch alarms/dashboards, SNS (if AlarmEmail), Logs.

## Steps
```bash
export AWS_PROFILE=<your-profile> HAWA_REGION=ap-south-1
pip install -r requirements-dev.txt && make test           # 61 passed, 2 skipped expected
./scripts/deploy.sh you@example.com                         # package -> sam validate --lint -> sam deploy
python scripts/smoke_live.py                                # invokes collector, checks S3/DynamoDB/TTL/schedule/alarms
python -m backend.geospatial.extract_graph --out-dir data/graph --upload-s3   # live Overpass extraction + upload to graphs/<version>/
HAWA_LIVE_AWS=1 python -m pytest backend/tests/test_live_aws.py -v
```
Stack creates: bucket `hawa-mode-<acct>-ap-south-1` (retained on delete), table `hawa-mode-env-snapshots` (TTL `expiresAt`), Lambdas `hawa-mode-collector` / `hawa-mode-normalizer`, schedule `hawa-mode-hourly-ingestion` (`rate(1 hour)`), 8 alarms, dashboard `hawa-mode-ingestion`. Pause ingestion: redeploy with `ScheduleState=DISABLED`. Remove after the demo: `aws cloudformation delete-stack` (bucket is retained by design; empty & delete manually — **only with your explicit decision**).

## Evidence to screenshot (masterplan §18)
EventBridge schedule + invocation history; Lambda invocation/CloudWatch logs; S3 `raw/`, `curated/`; DynamoDB items + TTL setting; CloudWatch dashboard `hawa-mode-ingestion`; IAM role policies.

## Cost
Per hour: 2 Open-Meteo calls, 2 Lambda runs (<10 s each), ~240 DynamoDB writes (on-demand), 4 small S3 puts. Raw objects expire after `RawRetentionDays` (90). Set an AWS Budget alert.

## Troubleshooting
| Symptom | Likely cause / fix |
|---|---|
| Collector `HTTP 400 … reason` | A request parameter is not accepted (unverified-in-sandbox items: `domains=cams_global`, `past_days`, `forecast_days`). Check the `reason` in the log; adjust `air_quality_request` / `weather_request` params in `open_meteo_client.py`. |
| `timezone mismatch` / `expected N locations` | Provider returned a different offset or a single object; open the log line `provider_fetch_failed`, inspect the raw payload. |
| `unexpected pm2_5 unit` | Provider unit string changed; update accepted units in `normalizer.py` after confirming it is µg/m³. |
| HTTP 429 | Client retries with backoff and honours `Retry-After`; if persistent, lower cadence (`ScheduleExpression=rate(3 hours)`). |
| Normalizer never runs | S3 notification not created (stack failed?) — check bucket Event notifications and the Lambda resource policy; run `aws lambda invoke … --payload '{"manifest_key":"raw/manifests/…/manifest.json"}'`. |
| `AccessDenied` on S3/DynamoDB | Policies are prefix/table scoped; confirm bucket/table env vars match the stack outputs. |
| Items remain after expiry | Expected: TTL deletion is asynchronous (can lag hours). Use `DynamoStore` readers which reject expired items. |
| No metrics | Namespace `HawaMode/Ingestion`, dimension `Function=collector|normalizer`; metrics appear after the first invocation. |
| `NoSuccessfulIngestion` alarm in first 3 h | `TreatMissingData=breaching` by design; clears after successful runs. |
| Graph extraction fails/unreachable | Increase `--buffer-deg`; check destination snap distance (`--max-snap-m`); Overpass rate limits → retry later. |

One-shot: `AWS_PROFILE=<profile> ./scripts/run_remaining.sh you@example.com` runs tests, provider verification, graph extraction, deploy, graph upload and live smoke tests in order.
