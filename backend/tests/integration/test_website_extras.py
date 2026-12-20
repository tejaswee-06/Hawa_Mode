"""Endpoints added for the website: forecast series, ElevenLabs voice (signed URL) and feedback."""
import json

import pytest
from fastapi.testclient import TestClient

from backend.api import app as app_module
from backend.api import extras


@pytest.fixture
def client(fixture_service, tmp_path, monkeypatch):
    monkeypatch.setattr(extras, "PROJECT_ROOT", tmp_path)  # .env and feedback file live in tmp
    monkeypatch.delenv("ELEVENLABS_API_KEY", raising=False)
    monkeypatch.delenv("ELEVENLABS_AGENT_ID", raising=False)
    app_module.set_service(fixture_service)
    with TestClient(app_module.create_app(start_background=False)) as c:
        yield c
    app_module.set_service(None)


def test_forecast_series_is_labelled_and_uses_concentration_unit(client):
    body = client.get("/forecast/series?hours_back=6&hours_ahead=24").json()
    assert body["unit"] == "µg/m³"
    assert body["is_synthetic"] is True and body["data_mode"] == "fixture"
    assert body["points"], "fixture snapshot should provide hourly values"
    p = body["points"][0]
    assert p["min_pm25_ug_m3"] <= p["mean_pm25_ug_m3"] <= p["max_pm25_ug_m3"]
    assert body["resolution"]["spatial_km_approx"] == 45


def test_voice_unconfigured_never_fakes_a_session(client):
    s = client.get("/voice/status").json()
    assert s["configured"] is False and s["api_key_set"] is False
    r = client.get("/voice/signed-url")
    assert r.status_code == 503
    assert "how_to_fix" in r.json()


def test_voice_signed_url_keeps_the_key_server_side(client, tmp_path, monkeypatch):
    (tmp_path / ".env").write_text("ELEVENLABS_API_KEY=\nELEVENLABS_AGENT_ID=\nELEVENLABS_API_KEY=sk_secret\nELEVENLABS_AGENT_ID=agent_x\n")
    seen = {}

    class Resp:
        status_code = 200
        ok = True
        text = ""

        @staticmethod
        def json():
            return {"signed_url": "wss://example.invalid/convai?token=short-lived"}

    def fake_get(url, params, headers, timeout):
        seen.update(url=url, params=params, headers=headers)
        return Resp()

    monkeypatch.setattr(extras.requests, "get", fake_get)
    status = client.get("/voice/status").json()
    assert status["configured"] is True
    assert "sk_secret" not in json.dumps(status)
    r = client.get("/voice/signed-url")
    assert r.status_code == 200
    assert r.json()["signed_url"].startswith("wss://")
    assert "sk_secret" not in r.text
    assert seen["headers"]["xi-api-key"] == "sk_secret" and seen["params"] == {"agent_id": "agent_x"}
    assert seen["url"].endswith("/v1/convai/conversation/get-signed-url")


def test_voice_maps_rejected_key(client, tmp_path, monkeypatch):
    (tmp_path / ".env").write_text("ELEVENLABS_API_KEY=bad\nELEVENLABS_AGENT_ID=agent_x\n")

    class Resp:
        status_code = 401
        ok = False
        text = "unauthorized"

    monkeypatch.setattr(extras.requests, "get", lambda *a, **k: Resp())
    r = client.get("/voice/signed-url")
    assert r.status_code == 502 and "rejected" in r.json()["error"]


def test_feedback_validates_and_saves(client, tmp_path):
    bad = client.post("/feedback", json={"kind": "issue", "name": "", "email": "nope", "message": "short"})
    assert bad.status_code == 422
    ok = client.post("/feedback", json={"kind": "feature", "name": "Sohana", "email": "s@example.com", "message": "Please add bus routes."})
    assert ok.status_code == 201
    saved = (tmp_path / "data" / "feedback" / "feedback.jsonl").read_text(encoding="utf-8").strip().splitlines()
    entry = json.loads(saved[-1])
    assert entry["id"] == ok.json()["id"] and entry["kind"] == "feature"
