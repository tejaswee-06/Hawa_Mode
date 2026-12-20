# Deploying Hawa Mode to AWS (ap-south-1)

Everything below runs in **AWS CloudShell** in the browser, signed in to the **Team TwoPointers** AWS account. Nothing here asks you to copy credentials anywhere: CloudShell already has your identity. Do **not** paste keys or session tokens into chats, files or this repository.

Nothing has been deployed by the build that produced this ZIP. Every step that creates a billable resource is marked **💰** — read it before you run it.

## What gets created

| Resource | Name | Notes |
|---|---|---|
| S3 bucket | **re-used**: `hawa-mode-team-twopointers-2026` | not created, not modified; the stack only reads/writes `graphs/`, `raw/`, `curated/`, `benchmarks/` prefixes |
| DynamoDB table | `hawamode-env-snapshots` | on-demand, TTL on `expiresAt` 💰 (cents) |
| Lambda | `hawamode-api`, `hawamode-collector`, `hawamode-normalizer` | arm64, Python 3.12 💰 (free tier usually covers a demo) |
| API Gateway HTTP API | `$default` stage, `ANY /{proxy+}` | throttled to 20 req/s 💰 |
| EventBridge Scheduler | `hawamode-hourly-ingestion` | hourly collector run 💰 (free tier) |
| CloudWatch | log groups (30-day retention), 7 alarms, `hawamode-overview` dashboard | 💰 alarms ≈ $0.10/alarm/month, dashboard $3/month after the free 3 |
| IAM roles | `hawamode-*-role` | least privilege, one per function |
| Optional | Secrets Manager `hawamode/elevenlabs` 💰 ($0.40/month), Amazon Bedrock calls 💰 (per token), Amplify Hosting 💰 (build minutes + hosting, free tier for a demo) |

## 0. Check where you are

```bash
aws sts get-caller-identity          # the Account must be the Team TwoPointers account
aws configure get region             # must print ap-south-1 (or: export AWS_REGION=ap-south-1)
aws s3api head-bucket --bucket hawa-mode-team-twopointers-2026 && echo "bucket OK"
aws s3 ls s3://hawa-mode-team-twopointers-2026/graphs/latest/   # graph.json should be listed
```

If the account is not the team account, stop: sign in to the right account first.

## 1. Upload and unpack the project

CloudShell → **Actions → Upload file** → choose the Hawa Mode ZIP. Then:

```bash
cd ~ && unzip -q Hawa_Mode_Final.zip -d hawa && cd hawa/HawaMode/backend
```

## 2. Build the Lambda bundles (no AWS changes)

```bash
python3 -m pip install --user --upgrade pip >/dev/null
PYTHON=python3 ./scripts/package_lambda.sh all
# -> build/lambda (ingestion, ~140 KB) and build/lambda_api (~63 MB unzipped, limit 250 MB)
```

## 3. Validate the template (no AWS changes)

```bash
sam validate --lint -t infrastructure/template.yaml --region ap-south-1
```

## 4. Deploy the backend stack 💰

SAM uploads the code to the **existing** bucket under `deploy/sam/` — this avoids SAM creating its own extra bucket.

```bash
sam deploy \
  -t infrastructure/template.yaml \
  --stack-name hawamode-backend \
  --region ap-south-1 \
  --s3-bucket hawa-mode-team-twopointers-2026 --s3-prefix deploy/sam \
  --capabilities CAPABILITY_IAM CAPABILITY_NAMED_IAM CAPABILITY_AUTO_EXPAND \
  --parameter-overrides ProjectName=hawamode DataBucketName=hawa-mode-team-twopointers-2026 AllowedOrigin='*' \
  --confirm-changeset
```

Review the change set it prints (only `hawamode-*` resources should appear) and confirm. Then read the outputs:

```bash
aws cloudformation describe-stacks --stack-name hawamode-backend \
  --query "Stacks[0].Outputs[].[OutputKey,OutputValue]" --output table
export API=$(aws cloudformation describe-stacks --stack-name hawamode-backend \
  --query "Stacks[0].Outputs[?OutputKey=='ApiUrl'].OutputValue" --output text)
```

## 5. First ingestion and smoke test

```bash
aws lambda invoke --function-name hawamode-collector --cli-binary-format raw-in-base64-out \
  --payload '{"force":true}' /tmp/collector.json && cat /tmp/collector.json
sleep 20   # the collector invokes the normalizer asynchronously
curl -s "$API/health"; echo
curl -s "$API/forecast/status" | python3 -m json.tool | head -40
curl -s -X POST "$API/route/compare" -H 'content-type: application/json' \
  -d '{"origin":{"name":"Bandra West"},"destination":{"name":"Goregaon West"}}' | python3 -c \
  "import sys,json;d=json.load(sys.stdin);print(d['status'],round(d['fastest_route']['duration_min'],1),'min',d['comparison']['verdict'])"
```

Evidence for judges: Lambda → *hawamode-collector* → Monitor; S3 → `raw/` and `curated/` objects; DynamoDB → *hawamode-env-snapshots* → Explore items + *Additional settings → TTL*; EventBridge → Schedules → *hawamode-hourly-ingestion*; CloudWatch → Dashboards → *hawamode-overview*.

## 6. Publish the benchmark (optional, no new resources)

Run the 100-OD benchmark on your PC against the real graph (`python scripts\run_benchmark.py --pairs 100 --seed 42`), upload `backend/reports/benchmark/benchmark_latest_live.json` in CloudShell, then:

```bash
aws s3 cp benchmark_latest_live.json s3://hawa-mode-team-twopointers-2026/benchmarks/benchmark_latest_live.json
curl -s "$API/benchmark" | python3 -m json.tool | head -20
```

## 7. Voice assistant in the deployed site (optional) 💰 $0.40/month

Type the values yourself in CloudShell (they never leave your account):

```bash
read -s -p "ElevenLabs API key: " K; echo; read -p "Agent ID (agent_...): " A
aws secretsmanager create-secret --name hawamode/elevenlabs \
  --secret-string "{\"ELEVENLABS_API_KEY\":\"$K\",\"ELEVENLABS_AGENT_ID\":\"$A\"}" --query ARN --output text
unset K A
```

Re-run step 4 adding `ElevenLabsSecretArn=<the ARN>` to `--parameter-overrides`. The agent itself is configured once by `SETUP_VOICE_ASSISTANT.bat` on your PC (or `python scripts/setup_voice_agent.py`).

## 8. Amazon Bedrock advisory (optional) 💰 per call

Check which models your account can use in ap-south-1 before choosing one:

```bash
aws bedrock list-foundation-models --region ap-south-1 --by-output-modality TEXT --query "modelSummaries[].modelId"
aws bedrock list-inference-profiles --region ap-south-1 --query "inferenceProfileSummaries[].inferenceProfileId"
HAWA_ENABLE_BEDROCK=true BEDROCK_MODEL_ID=<id> python3 scripts/check_bedrock.py   # needs: pip install --user boto3 pydantic
```

Request model access in the Bedrock console if needed, then re-run step 4 with `EnableBedrock=true BedrockModelId=<id>`. If Bedrock is slow, denied or returns invalid text, the API automatically uses the deterministic explanation — routing never depends on it.

## 9. Frontend on AWS Amplify Hosting 💰

1. Push this project to the team GitHub repository (without `.env` files — `.gitignore` already excludes them).
2. Amplify console → **Create new app → GitHub** → pick the repo/branch → tick **My app is a monorepo** → app root `frontend` (the root `amplify.yml` is detected).
3. **Environment variables**: `VITE_API_BASE_URL` = the `ApiUrl` from step 4 (no trailing slash).
4. Deploy. Then add the single-page-app rewrite so `/app/routes` works on refresh:

```bash
aws amplify update-app --app-id <your-amplify-app-id> --region ap-south-1 --custom-rules \
 '[{"source":"</^[^.]+$|\\.(?!(css|gif|ico|jpg|js|png|txt|svg|woff|woff2|ttf|map|json|webp)$)([^.]+$)/>","target":"/index.html","status":"200"}]'
```

5. Lock CORS to the Amplify URL: re-run step 4 with `AllowedOrigin=https://main.<app-id>.amplifyapp.com`.

## 10. Remove everything after the demo

```bash
sam delete --stack-name hawamode-backend --region ap-south-1
# The shared bucket is NOT deleted. Optionally remove only what this project wrote:
# aws s3 rm s3://hawa-mode-team-twopointers-2026/raw/ --recursive
# aws s3 rm s3://hawa-mode-team-twopointers-2026/curated/ --recursive
# aws s3 rm s3://hawa-mode-team-twopointers-2026/deploy/sam/ --recursive
aws secretsmanager delete-secret --secret-id hawamode/elevenlabs --recovery-window-in-days 7   # if created
```

The `rm` and `delete` commands are irreversible after their recovery windows: run them only when you mean it.

## Notes

- The API Lambda is the same FastAPI app as the local server (via Mangum), so the API contract is identical. It ships without pandas/scikit-learn to stay small: the CPCB station-forecast endpoints answer 503 with an explanation there; everything route-related works.
- `HAWA_STORAGE_BACKEND=aws`: the graph is downloaded once per Lambda container from `graphs/latest/graph.json`; snapshots are read from DynamoDB; expired rows are treated as stale even before TTL deletes them.
- Ingestion cost control: the collector skips a duplicate fetch in the same UTC hour; raw objects are small JSON files. Consider an S3 lifecycle rule on `raw/` (a bucket-level change — agree it with the bucket owner first).
