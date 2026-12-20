"""AWS readiness checks that need no AWS account: SAM template rules + the Lambda API adapter."""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
TEMPLATE = ROOT / "infrastructure" / "template.yaml"


def test_template_reuses_existing_bucket_and_prefix():
    t = TEMPLATE.read_text(encoding="utf-8")
    assert "Type: AWS::S3::Bucket" not in t                      # never creates a second bucket
    assert "Default: hawa-mode-team-twopointers-2026" in t        # the team's existing bucket
    assert "Default: graphs/latest/graph.json" in t
    assert 'AllowedPattern: "^hawamode' in t                      # every resource name starts with hawamode
    assert "NotificationConfiguration" not in t                   # existing bucket notifications untouched
    assert "TimeToLiveSpecification: {AttributeName: expiresAt, Enabled: true}" in t
    assert "AWS::Scheduler::Schedule" in t and "RetentionInDays: 30" in t
    assert "Action: s3:*" not in t and "Action: [s3:*" not in t  # no wildcard S3 actions


@pytest.mark.skipif(shutil.which("cfn-lint") is None, reason="cfn-lint not installed (pip install -r requirements-dev.txt)")
def test_template_passes_cfn_lint():
    res = subprocess.run(["cfn-lint", str(TEMPLATE)], capture_output=True, text=True)
    assert res.returncode == 0, res.stdout + res.stderr


def _event(method, path, body=None):
    return {"version": "2.0", "routeKey": "$default", "rawPath": path, "rawQueryString": "",
            "headers": {"content-type": "application/json", "host": "api.example"},
            "requestContext": {"http": {"method": method, "path": path, "sourceIp": "1.2.3.4", "protocol": "HTTP/1.1",
                                        "userAgent": "pytest"}, "stage": "$default", "domainName": "api.example",
                               "accountId": "1", "apiId": "x", "requestId": "r", "time": "t", "timeEpoch": 0},
            "body": json.dumps(body) if body else None, "isBase64Encoded": False}


def test_mangum_api_handler_serves_the_same_contract(fixture_service, monkeypatch):
    pytest.importorskip("mangum")
    from backend.api import app as app_module
    app_module.set_service(fixture_service)
    import importlib
    import backend.aws.lambdas.api_handler as h
    importlib.reload(h)
    try:
        r = h.handler(_event("POST", "/route/compare", {"origin": {"name": "Bandra West"},
                                                         "destination": {"name": "Goregaon West"}}), None)
        body = json.loads(r["body"])
        assert r["statusCode"] == 200 and body["fastest_route"]["duration_min"] > 0
        assert body["advisory"]["source"] in {"deterministic_fallback", "bedrock"}
        assert h.handler(_event("GET", "/forecast/status"), None)["statusCode"] == 200
        assert h.handler(_event("GET", "/benchmark"), None)["statusCode"] in (200, 404)
    finally:
        app_module.set_service(None)


def test_collector_chains_normalizer(monkeypatch):
    from backend.aws.lambdas import collector_handler as ch
    calls = []

    class FakeLambda:
        def invoke(self, **kw):
            calls.append(kw)

    monkeypatch.setenv("HAWA_NORMALIZER_FUNCTION", "hawamode-normalizer")
    monkeypatch.setitem(ch._clients, "lambda", FakeLambda())
    res = {"status": "ok", "manifest_key": "raw/manifests/x/manifest.json"}
    ch._chain_normalizer(res, "ap-south-1")
    assert calls and calls[0]["InvocationType"] == "Event"
    assert json.loads(calls[0]["Payload"])["manifest_key"] == "raw/manifests/x/manifest.json"
    calls.clear()
    ch._chain_normalizer({"status": "failed", "manifest_key": "k"}, "ap-south-1")
    assert not calls
