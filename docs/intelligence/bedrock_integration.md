# 6. Bedrock integration

- **Role:** explain precomputed facts in two sentences (English or Hinglish). Never computes costs, changes rankings, invents data, or makes medical statements.
- **Call:** `bedrock-runtime` Converse API via boto3; system prompt carries the guardrails; temperature 0.1; `maxTokens` from env; JSON-only output `{"explanation": "..."}`.
- **Config (env):** `HAWA_ENABLE_BEDROCK`, `AWS_REGION` (default `ap-south-1`), `BEDROCK_MODEL_ID` (**no default – verify first**), `BEDROCK_TIMEOUT_S`, `BEDROCK_MAX_TOKENS`. Credentials only via the standard AWS chain.
- **Verify before depending:** `python scripts/check_bedrock.py` (lists foundation models in the region, then a tiny live invoke) or `GET /health?check_bedrock=true`. Model access is granted per account in the Bedrock console; some models in a region need an *inference-profile* ID rather than a bare model ID.
- **Timeouts:** botocore connect/read timeouts, one attempt, plus a hard wall-clock cap in a worker thread.
- **Validation (`response_validator.py`):** valid JSON · exactly two sentences · length cap · every number traceable to the supplied facts at the precision shown · banned phrases (diagnos*, medical, safer, guarantee, absorbed, clean air…) · no departure language/clock time when no recommendation is supported · coverage limitation disclosed when coverage < 0.8.
- **Fallback:** any exception, timeout, malformed JSON or failed check → deterministic template (same validator applied to it). Response reports `source`, `fallback_reason`, rejected text and per-check results.
- **Logging:** codes and latencies only; a test asserts planted secrets never appear in logs.
- **Status:** integration verified against fake runtimes (success, timeout, access denied, throttling, no credentials, malformed output). **No live Bedrock call was made in this build** – the sandbox had no AWS credentials or network.
