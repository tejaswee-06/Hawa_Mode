"""Automatic set-up of the ElevenLabs "Hawa Assistant" agent.

The person only supplies ELEVENLABS_API_KEY and ELEVENLABS_AGENT_ID (in backend/.env).
This module does the rest through the ElevenLabs Agents API:

1. creates or updates every client tool in voice/client_tools.json (matched by name, so
   re-running never duplicates tools) - POST/PATCH /v1/convai/tools;
2. patches the agent: system prompt (voice/agent_system_prompt.txt), first message
   (voice/first_message.txt), English as the base language, the tool ids, and private
   authentication (the website connects with a short-lived signed URL);
3. best-effort extras that depend on the account/plan: Hindi and Marathi language presets
   and the built-in language-detection tool. If ElevenLabs rejects them, the core set-up
   still stands and the response says what was skipped.

A hash of the configuration is stored in data/voice_agent_state.json so the server only
re-provisions when the prompt, tools or agent id change. The API key is sent only to
api.elevenlabs.io in the xi-api-key header and is never logged or returned.
"""
from __future__ import annotations

import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

import requests

from .config import PROJECT_ROOT

API = os.environ.get("ELEVENLABS_API_BASE", "https://api.elevenlabs.io").rstrip("/")
VOICE_DIR = PROJECT_ROOT.parent / "voice"
STATE_FILE = PROJECT_ROOT / "data" / "voice_agent_state.json"
TIMEOUT = 20


class ProvisionError(RuntimeError):
    def __init__(self, message: str, how_to_fix: str | None = None, status: int | None = None):
        super().__init__(message)
        self.how_to_fix = how_to_fix
        self.status = status


def load_agent_files(voice_dir: Path = VOICE_DIR) -> dict[str, Any]:
    tools_doc = json.loads((voice_dir / "client_tools.json").read_text(encoding="utf-8"))
    tools = tools_doc["tools"] if isinstance(tools_doc, dict) else tools_doc
    for t in tools:
        if t.get("type") != "client" or not t.get("name") or not t.get("description"):
            raise ProvisionError(f"Invalid tool definition in voice/client_tools.json: {t.get('name')!r}")
    return {
        "prompt": (voice_dir / "agent_system_prompt.txt").read_text(encoding="utf-8").strip(),
        "first_message": (voice_dir / "first_message.txt").read_text(encoding="utf-8").strip(),
        "tools": tools,
    }


def config_hash(agent_id: str, files: dict) -> str:
    blob = json.dumps({"agent": agent_id, **files}, sort_keys=True, ensure_ascii=False).encode()
    return hashlib.sha256(blob).hexdigest()[:16]


def _req(http: Callable, method: str, path: str, key: str, body: dict | None = None) -> Any:
    try:
        resp = http(method, f"{API}{path}", headers={"xi-api-key": key, "content-type": "application/json"},
                    json=body, timeout=TIMEOUT)
    except requests.RequestException as exc:
        raise ProvisionError("Could not reach ElevenLabs.", "Check the internet connection and try again.") from exc
    if resp.status_code == 401:
        raise ProvisionError("ElevenLabs rejected the API key.",
                             "Create a key with access to ElevenLabs Agents (Conversational AI) and save it again.", 401)
    if resp.status_code == 403:
        raise ProvisionError("The API key is not allowed to manage agents or tools.",
                             "Give the key the Agents/ConvAI read+write permission in ElevenLabs.", 403)
    if resp.status_code == 404 and "/agents/" in path:
        raise ProvisionError("ElevenLabs could not find that agent.",
                             "Check ELEVENLABS_AGENT_ID (it looks like agent_...).", 404)
    if not resp.ok:
        detail = resp.text[:400]
        raise ProvisionError(f"ElevenLabs returned HTTP {resp.status_code} for {method} {path}: {detail}",
                             status=resp.status_code)
    return resp.json() if resp.content else {}


def _list_tools(http, key) -> dict[str, str]:
    """name -> tool id for client tools already in the workspace."""
    out: dict[str, str] = {}
    cursor = None
    for _ in range(20):
        data = _req(http, "GET", "/v1/convai/tools" + (f"?cursor={cursor}" if cursor else ""), key)
        items = data.get("tools", data if isinstance(data, list) else [])
        for t in items:
            cfg = t.get("tool_config") or {}
            if cfg.get("type") == "client" and cfg.get("name") and t.get("id"):
                out.setdefault(cfg["name"], t["id"])
        cursor = data.get("next_cursor") if isinstance(data, dict) else None
        if not cursor or not data.get("has_more", bool(cursor)):
            break
    return out


def provision(api_key: str, agent_id: str, *, http: Callable | None = None, voice_dir: Path = VOICE_DIR,
              force: bool = False, state_file: Path = STATE_FILE) -> dict[str, Any]:
    """Configure the agent. Returns a report (never contains the key)."""
    if not api_key or not agent_id:
        raise ProvisionError("ELEVENLABS_API_KEY and ELEVENLABS_AGENT_ID are both required.",
                             "Run SETUP_VOICE_ASSISTANT.bat (or add both to backend/.env).")
    http = http or requests.request
    files = load_agent_files(voice_dir)
    digest = config_hash(agent_id, files)
    if not force and state_file.exists():
        try:
            prev = json.loads(state_file.read_text(encoding="utf-8"))
            if prev.get("hash") == digest and prev.get("status") == "ok":
                return {**prev, "skipped": True, "reason": "agent already configured with this prompt and these tools"}
        except (OSError, ValueError):
            pass

    existing = _list_tools(http, api_key)
    tool_ids, created, updated = [], [], []
    for t in files["tools"]:
        body = {"tool_config": t}
        if t["name"] in existing:
            tid = existing[t["name"]]
            _req(http, "PATCH", f"/v1/convai/tools/{tid}", api_key, body)
            updated.append(t["name"])
        else:
            tid = _req(http, "POST", "/v1/convai/tools", api_key, body).get("id")
            if not tid:
                raise ProvisionError(f"ElevenLabs did not return an id for tool {t['name']}.")
            created.append(t["name"])
        tool_ids.append(tid)

    # Keep any non-Hawa tools the person attached themselves (e.g. a webhook) on the agent.
    agent = _req(http, "GET", f"/v1/convai/agents/{agent_id}", api_key)
    prompt_cfg = (((agent.get("conversation_config") or {}).get("agent") or {}).get("prompt") or {})
    ours = set(tool_ids) | {existing.get(t["name"]) for t in files["tools"]}
    keep = [i for i in (prompt_cfg.get("tool_ids") or []) if i not in ours]

    core = {
        "conversation_config": {
            "agent": {
                "first_message": files["first_message"],
                "language": "en",
                "prompt": {"prompt": files["prompt"], "tool_ids": keep + tool_ids},
            },
        },
        "platform_settings": {"auth": {"enable_auth": True}},
    }
    _req(http, "PATCH", f"/v1/convai/agents/{agent_id}", api_key, core)

    extras: dict[str, str] = {}
    presets = {
        "hi": "नमस्ते, मैं हवा असिस्टेंट हूँ। बताइए आप कहाँ जा रहे हैं, जैसे “बांद्रा से गोरेगांव शाम 6 बजे”।",
        "mr": "नमस्कार, मी हवा असिस्टंट. तुम्ही कुठे जात आहात ते सांगा, उदाहरणार्थ “वांद्रे ते गोरेगाव संध्याकाळी 6 वाजता”.",
    }
    def _preset(codes):
        _req(http, "PATCH", f"/v1/convai/agents/{agent_id}", api_key, {"conversation_config": {"language_presets": {
            c: {"overrides": {"agent": {"first_message": presets[c], "language": c}}} for c in codes}}})

    try:
        _preset(list(presets))
        extras.update({f"language_preset_{c}": "added" for c in presets})
    except ProvisionError:
        for c in presets:  # some plans/models support Hindi but not Marathi: try one at a time
            try:
                _preset([c])
                extras[f"language_preset_{c}"] = "added"
            except ProvisionError as exc:
                extras[f"language_preset_{c}"] = f"skipped ({exc.status or 'error'}): your plan or voice model may not support it"
    try:
        _req(http, "PATCH", f"/v1/convai/agents/{agent_id}", api_key, {"conversation_config": {"agent": {"prompt": {
            "built_in_tools": {"language_detection": {"type": "system", "name": "language_detection",
                                                      "description": "Switch language when the user speaks Hindi or Marathi.",
                                                      "params": {"system_tool_type": "language_detection"}}}}}}})
        extras["language_detection"] = "enabled"
    except ProvisionError as exc:
        extras["language_detection"] = f"skipped ({exc.status or 'error'})"

    report = {
        "status": "ok",
        "hash": digest,
        "agent_id": agent_id,
        "configured_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "tools_created": created,
        "tools_updated": updated,
        "tool_count": len(tool_ids),
        "other_tools_kept": len(keep),
        "auth": "private (signed URL)",
        "extras": extras,
    }
    try:
        state_file.parent.mkdir(parents=True, exist_ok=True)
        state_file.write_text(json.dumps(report, indent=2), encoding="utf-8")
    except OSError:
        pass
    return report


def agent_state() -> dict | None:
    try:
        return json.loads(STATE_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
