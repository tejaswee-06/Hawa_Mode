# AWS Winter Hacks evidence checklist (capture AFTER a real deployment; none captured yet)
Run `./scripts/run_remaining.sh you@example.com`, then screenshot (include region ap-south-1 and timestamp in each):
- [ ] CloudFormation stack `hawa-mode-pipeline` CREATE_COMPLETE + Outputs
- [ ] EventBridge Scheduler `hawa-mode-hourly-ingestion` (ENABLED, rate(1 hour)) + invocation history after ≥1 hour
- [ ] Lambda `hawa-mode-collector` Monitor tab + CloudWatch log showing `raw_object_written`
- [ ] Lambda `hawa-mode-normalizer` log showing `normalization_finished`
- [ ] S3 `raw/air_quality/…`, `raw/weather/…`, `raw/manifests/…`, `curated/…/snapshot.jsonl`, `curated/latest.json`, `graphs/<version>/`
- [ ] DynamoDB items (PK `CORRIDOR#BANDRA_GOREGAON#ANCHOR#A03…`) and Table → Additional settings → TTL = `expiresAt` ENABLED
- [ ] IAM roles `CollectorRole`/`NormalizerRole` policies
- [ ] CloudWatch dashboard `hawa-mode-ingestion` + alarm list (8 alarms)
- [ ] Terminal output of `python scripts/smoke_live.py` (all PASS) and `HAWA_LIVE_AWS=1 pytest backend/tests/test_live_aws.py`
- [ ] Terminal output of `python scripts/verify_providers.py` and the graph extraction validation (PASS lines + final stats)
- [ ] Data lineage slide: EventBridge → Lambda → S3 raw → Lambda → DynamoDB + S3 curated → CloudWatch
Do not screenshot credentials/session tokens/account-sensitive pages beyond the account ID if you choose to blur it.
