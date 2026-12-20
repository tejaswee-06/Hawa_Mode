"""Live smoke test AFTER deployment: invoke collector, wait for normalizer, verify S3 + DynamoDB + TTL + alarms.
   HAWA_BUCKET / HAWA_TABLE default to the stack's names. Prints evidence you can screenshot for the submission."""
import json
import os
import sys
import time

import boto3

REGION = os.environ.get("HAWA_REGION", "ap-south-1")
PROJECT = os.environ.get("HAWA_PROJECT", "hawa-mode")
acct = boto3.client("sts", region_name=REGION).get_caller_identity()["Account"]
BUCKET = os.environ.get("HAWA_BUCKET", f"{PROJECT}-{acct}-{REGION}")
TABLE = os.environ.get("HAWA_TABLE", f"{PROJECT}-env-snapshots")

lam, s3, ddb, cw, sch = (boto3.client(n, region_name=REGION) for n in ("lambda", "s3", "dynamodb", "cloudwatch", "scheduler"))
ok = True


def step(name, passed, detail=""):
    global ok
    ok &= bool(passed)
    print(("PASS " if passed else "FAIL ") + name, detail)


r = lam.invoke(FunctionName=f"{PROJECT}-collector", Payload=json.dumps({"force": True}).encode())
body = json.loads(r["Payload"].read())
step("collector invoke", "FunctionError" not in r and body.get("status") in ("ok", "partial"), json.dumps(body)[:300])
mkey = body.get("manifest_key")
if mkey:
    time.sleep(15)  # S3 event -> normalizer
    latest = json.loads(s3.get_object(Bucket=BUCKET, Key="curated/latest.json")["Body"].read())
    step("curated/latest.json written by normalizer", latest.get("records", 0) > 0, str(latest))
    step("raw object exists", s3.list_objects_v2(Bucket=BUCKET, Prefix="raw/air_quality/")["KeyCount"] > 0)
    n = ddb.scan(TableName=TABLE, Select="COUNT", Limit=100)["Count"]
    step("DynamoDB items present", n > 0, f"{n}+ items")
ttl = ddb.describe_time_to_live(TableName=TABLE)["TimeToLiveDescription"]
step("DynamoDB TTL enabled on expiresAt", ttl["TimeToLiveStatus"] in ("ENABLED", "ENABLING") and ttl["AttributeName"] == "expiresAt", str(ttl))
sc = sch.get_schedule(Name=f"{PROJECT}-hourly-ingestion")
step("EventBridge schedule", sc["State"] == "ENABLED", sc["ScheduleExpression"])
step("CloudWatch alarms present", len(cw.describe_alarms(AlarmNamePrefix=PROJECT)["MetricAlarms"]) >= 8)
sys.exit(0 if ok else 1)
