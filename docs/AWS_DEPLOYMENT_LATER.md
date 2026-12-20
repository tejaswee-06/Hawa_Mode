# AWS deployment — POSTPONED (kept for later)

**Status: nothing has been deployed. No AWS account, credentials or MCP were used to build this package.**

What is kept:
- `infrastructure/template.yaml` (SAM; `cfn-lint` clean). It contains:
  - S3 bucket and DynamoDB table with `expiresAt` TTL
  - collector and normalizer Lambdas, plus the EventBridge hourly schedule
  - route API Lambda and HTTP API
  - IAM roles (least privilege), CloudWatch alarms and dashboard
- `infrastructure/IAM_NOTES.md`
- `backend/aws/` (S3, DynamoDB and CloudWatch adapters, Lambda handlers)
- `scripts/package_lambda.sh` (ingestion bundle; `route` builds the route bundle with numpy + networkx for arm64)

When the team decides to deploy (region `ap-south-1`):
1. Configure credentials through AWS SSO or a profile. Never put access keys in files.
2. Run `./scripts/package_lambda.sh` and `./scripts/package_lambda.sh route`.
3. `sam validate --lint -t infrastructure/template.yaml`, then `sam deploy --guided -t infrastructure/template.yaml`.
4. Upload the graph: `python -m backend.geospatial.extract_graph --out-dir data/graph --upload-s3`. This writes `graphs/<version>/` and `graphs/latest/`.
5. Set `HAWA_STORAGE_BACKEND=aws`, `HAWA_BUCKET`, `HAWA_TABLE` to run the same code against AWS.
6. Run the evidence checks in the original guide (`archive/original_workstreams/rahul/docs/AWS_DEPLOYMENT.md` and `AWS_EVIDENCE_CHECKLIST.md`).

Cost discipline: serverless only; set an AWS Budget alert; delete the stack after the demo.
