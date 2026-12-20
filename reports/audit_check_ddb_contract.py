"""Audit check: does Tejaswee's DynamoDB reader accept Rahul's DynamoDB writer output? (moto, no real AWS)"""
import json, os, sys
from datetime import datetime, timezone
os.environ.update(AWS_DEFAULT_REGION="ap-south-1", AWS_ACCESS_KEY_ID="x", AWS_SECRET_ACCESS_KEY="x")
import boto3
from moto import mock_aws
RAHUL = "/home/claude/src/rahul/hawa-mode"; TEJ = "/home/claude/src/tej/Hawa_Mode_Tejaswee"
with mock_aws():
    ddb = boto3.resource("dynamodb", region_name="ap-south-1")
    t = ddb.create_table(TableName="T", KeySchema=[{"AttributeName":"PK","KeyType":"HASH"},{"AttributeName":"SK","KeyType":"RANGE"}],
        AttributeDefinitions=[{"AttributeName":"PK","AttributeType":"S"},{"AttributeName":"SK","AttributeType":"S"}], BillingMode="PAY_PER_REQUEST")
    sys.path.insert(0, RAHUL)
    from backend.aws.dynamodb_storage import DynamoStore
    recs = [json.loads(l) for l in open(f"{RAHUL}/data/fixtures/normalized_snapshot_SYNTHETIC.jsonl")]
    print("rahul write:", DynamoStore(t).put_records(recs, datetime.now(timezone.utc), 6))
    item = t.scan()["Items"][0]; print("rahul item keys:", sorted(item))
    for m in [k for k in sys.modules if k == "backend" or k.startswith("backend.")]: del sys.modules[m]
    sys.path[0] = TEJ
    os.environ.update(SNAPSHOT_TABLE="T", ANCHOR_IDS="A01,A02,A03,A04,A05")
    from backend.api import lambda_handler as lh
    try:
        lh._latest_samples(None); print("TEJ READER: OK")
    except Exception as e:
        print("TEJ READER FAILS:", type(e).__name__, e)
