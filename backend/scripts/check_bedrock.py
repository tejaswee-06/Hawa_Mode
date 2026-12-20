"""Verify Amazon Bedrock model availability + permissions in your region BEFORE enabling the advisory.

    set HAWA_ENABLE_BEDROCK=true & set BEDROCK_MODEL_ID=<model or inference-profile id>
    python scripts/check_bedrock.py

Uses your own AWS credentials (AWS SSO / profile / CloudShell role); nothing is stored.
Prints whether the model is listed in the region and whether a tiny test invocation works.
"""
import json

import _bootstrap  # noqa: F401
from backend.config import get_settings
from backend.intelligence.genai.bedrock_client import BedrockAdvisor

s = get_settings()
if not s.bedrock_model_id:
    print("BEDROCK_MODEL_ID is empty. List candidates with:\n"
          f"  aws bedrock list-foundation-models --region {s.region} --by-output-modality TEXT "
          "--query \"modelSummaries[].modelId\"\n  aws bedrock list-inference-profiles --region "
          f"{s.region} --query \"inferenceProfileSummaries[].inferenceProfileId\"")
    raise SystemExit(2)
print(json.dumps(BedrockAdvisor(s.region, s.bedrock_model_id, s.bedrock_timeout_s, s.bedrock_max_tokens).check_access(), indent=2))
