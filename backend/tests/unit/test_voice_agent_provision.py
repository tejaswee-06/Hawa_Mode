"""ElevenLabs agent auto-provisioning (no network: a fake HTTP layer records every call)."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from backend.voice_agent import ProvisionError, config_hash, load_agent_files, provision

VOICE = Path(__file__).resolve().parents[3] / "voice"


class FakeResp:
    def __init__(self, status=200, body=None):
        self.status_code, self._body = status, body if body is not None else {}
        self.ok = 200 <= status < 300
        self.content = json.dumps(self._body).encode()
        self.text = self.content.decode()

    def json(self):
        return self._body


class FakeEleven:
    def __init__(self, existing=None, reject_presets=False, status_override=None):
        self.calls = []
        self.tools = dict(existing or {})  # id -> config
        self.agent = {"conversation_config": {"agent": {"prompt": {"tool_ids": ["tool_user_webhook"]}}}}
        self.reject_presets = reject_presets
        self.status_override = status_override

    def __call__(self, method, url, headers=None, json=None, timeout=None):
        assert headers["xi-api-key"] == "sk_test"
        path = url.split("elevenlabs.io", 1)[1]
        self.calls.append((method, path, json))
        if self.status_override:
            return FakeResp(self.status_override, {"detail": "nope"})
        if method == "GET" and path.startswith("/v1/convai/tools"):
            return FakeResp(200, {"tools": [{"id": i, "tool_config": c} for i, c in self.tools.items()], "has_more": False})
        if method == "POST" and path == "/v1/convai/tools":
            tid = f"tool_{len(self.tools) + 1}"
            self.tools[tid] = json["tool_config"]
            return FakeResp(200, {"id": tid})
        if method == "PATCH" and path.startswith("/v1/convai/tools/"):
            self.tools[path.rsplit("/", 1)[1]] = json["tool_config"]
            return FakeResp(200, {"id": path.rsplit("/", 1)[1]})
        if method == "GET" and path.startswith("/v1/convai/agents/"):
            return FakeResp(200, self.agent)
        if method == "PATCH" and path.startswith("/v1/convai/agents/"):
            if self.reject_presets and "language_presets" in json.get("conversation_config", {}):
                return FakeResp(422, {"detail": "unsupported language"})
            return FakeResp(200, {})
        return FakeResp(404)


def test_agent_files_are_consistent():
    files = load_agent_files(VOICE)
    names = [t["name"] for t in files["tools"]]
    assert len(names) == len(set(names)) == 17
    for required in ("get_app_context", "navigate_to_page", "plan_route", "compare_routes", "evaluate_departure",
                     "get_forecast_status", "get_route_insights", "get_benchmark", "select_route", "get_accessibility_settings"):
        assert required in names
    for t in files["tools"]:
        assert t["expects_response"] is True  # the agent waits for the app to confirm
    for name in names:
        assert name in files["prompt"]  # every tool is taught in the prompt
    assert "medical" in files["prompt"].lower()


def test_provision_creates_tools_patches_agent_and_keeps_foreign_tools(tmp_path):
    fake = FakeEleven()
    rep = provision("sk_test", "agent_123", http=fake, voice_dir=VOICE, state_file=tmp_path / "s.json")
    assert rep["status"] == "ok" and rep["tool_count"] == 17 and len(rep["tools_created"]) == 17
    core = [c for c in fake.calls if c[0] == "PATCH" and c[1] == "/v1/convai/agents/agent_123" and "platform_settings" in (c[2] or {})][0][2]
    agent = core["conversation_config"]["agent"]
    assert agent["prompt"]["tool_ids"][0] == "tool_user_webhook"  # user's own tool kept
    assert len(agent["prompt"]["tool_ids"]) == 18
    assert core["platform_settings"]["auth"]["enable_auth"] is True
    assert "Hawa Assistant" in agent["prompt"]["prompt"] and agent["first_message"]
    assert rep["extras"]["language_preset_hi"] == "added"
    assert "sk_test" not in json.dumps(rep)


def test_provision_is_idempotent_and_updates_by_name(tmp_path):
    files = load_agent_files(VOICE)
    existing = {"tool_a": {**files["tools"][0]}, "tool_b": {**files["tools"][1]}}
    fake = FakeEleven(existing=existing)
    rep = provision("sk_test", "agent_1", http=fake, voice_dir=VOICE, state_file=tmp_path / "s.json")
    assert set(rep["tools_updated"]) == {files["tools"][0]["name"], files["tools"][1]["name"]}
    assert len(rep["tools_created"]) == 15
    n = len(fake.calls)
    again = provision("sk_test", "agent_1", http=fake, voice_dir=VOICE, state_file=tmp_path / "s.json")
    assert again["skipped"] is True and len(fake.calls) == n  # nothing re-sent when nothing changed
    assert again["hash"] == config_hash("agent_1", files)


def test_optional_language_presets_never_break_core_setup(tmp_path):
    rep = provision("sk_test", "agent_1", http=FakeEleven(reject_presets=True), voice_dir=VOICE, state_file=tmp_path / "s.json")
    assert rep["status"] == "ok"
    assert rep["extras"]["language_preset_hi"].startswith("skipped")


@pytest.mark.parametrize("status,fix", [(401, "key"), (403, "permission")])
def test_auth_errors_are_explained(tmp_path, status, fix):
    with pytest.raises(ProvisionError) as e:
        provision("sk_test", "agent_1", http=FakeEleven(status_override=status), voice_dir=VOICE, state_file=tmp_path / "s.json")
    assert fix in (e.value.how_to_fix or "").lower()


def test_missing_credentials():
    with pytest.raises(ProvisionError):
        provision("", "agent_1", http=FakeEleven(), voice_dir=VOICE)


def test_voice_endpoints(fixture_service, monkeypatch):
    from fastapi.testclient import TestClient
    from backend.api import app as app_module
    monkeypatch.setenv("ELEVENLABS_API_KEY", "")
    monkeypatch.setenv("ELEVENLABS_AGENT_ID", "")
    monkeypatch.setattr("backend.api.extras._env_file_values", lambda keys: {})
    app_module.set_service(fixture_service)
    with TestClient(app_module.create_app(start_background=False)) as c:
        cfg = c.get("/voice/agent-config").json()
        assert len(cfg["tools"]) == 17 and cfg["configured_on_server"] is False
        assert "api_key" not in json.dumps(cfg).lower().replace("api_key_set", "")
        r = c.post("/voice/provision")
        assert r.status_code == 400 and "required" in r.json()["error"]
        st = c.get("/voice/status").json()
        assert st["configured"] is False and "agent_provisioned" in st
    app_module.set_service(None)
