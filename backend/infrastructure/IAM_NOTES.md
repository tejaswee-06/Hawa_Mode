# IAM notes (all policies are inline in `template.yaml`, one role per function)

| Role | Allowed (nothing else) |
|---|---|
| `hawamode-collector-role` | logs on its own log group; `s3:PutObject,GetObject` on `raw/*`; `s3:ListBucket` limited to prefix `raw/*`; `lambda:InvokeFunction` on `hawamode-normalizer`; `cloudwatch:PutMetricData` (namespace `HawaMode/Ingestion`) |
| `hawamode-normalizer-role` | logs on its own log group; `s3:GetObject` on `raw/*`; `s3:PutObject` on `curated/*`; `dynamodb:PutItem,BatchWriteItem` on `hawamode-env-snapshots`; PutMetricData (namespace) |
| `hawamode-api-role` | logs on its own log group; `s3:GetObject` on `graphs/*` and `benchmarks/*`; `dynamodb:Query,GetItem` on the table (read-only); PutMetricData (namespace `HawaMode/Api`); **only if enabled**: `bedrock:InvokeModel` for the configured model/inference profile, `secretsmanager:GetSecretValue` on the one ElevenLabs secret |
| `hawamode-scheduler-role` | `lambda:InvokeFunction` on the collector only; trust limited by `aws:SourceAccount` |

The existing bucket `hawa-mode-team-twopointers-2026` is referenced by name and never created, deleted or reconfigured by the stack (no bucket policy, lifecycle or notification changes). Public access is not granted anywhere; the frontend talks only to API Gateway.
