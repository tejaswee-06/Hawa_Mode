# IAM notes (policies are defined inline in `template.yaml`)
| Role | Allowed |
|---|---|
| CollectorRole | logs on own group; `s3:PutObject,GetObject` on `raw/*`; `s3:ListBucket` with `s3:prefix=raw/*`; `cloudwatch:PutMetricData` (namespace `HawaMode/Ingestion`) |
| NormalizerRole | logs on own group; `s3:GetObject` `raw/*`; `s3:PutObject` `curated/*`; `dynamodb:PutItem,BatchWriteItem` on the snapshot table; PutMetricData (namespace) |
| SchedulerRole | `lambda:InvokeFunction` on the collector only; trust limited by `aws:SourceAccount` |
For Tejaswee's route Lambda add (in her stack): `dynamodb:Query,GetItem` on the table, `s3:GetObject` on `graphs/*` and `curated/*`.

## Route API Lambda (added during integration)
- `s3:GetObject` on `graphs/*` only (reads `graphs/latest/graph.json`).
- `dynamodb:Query`, `dynamodb:GetItem` on the snapshot table only. No write permissions.
- The bundle needs `numpy` and `networkx` (build with `scripts/package_lambda.sh route`, or a Lambda layer).
