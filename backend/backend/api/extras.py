"""Extra endpoints added for the Hawa Mode website (frontend integration).

- GET  /forecast/series   hourly modelled PM2.5 + weather along the corridor, straight from the snapshot store
- GET  /voice/status      is the ElevenLabs voice agent configured on this server? (never returns secrets)
- GET  /voice/signed-url  short-lived signed URL so the browser can talk to the ElevenLabs agent
- POST /feedback          contact / issue / feature / feedback messages, saved to a local JSONL file

The ElevenLabs API key stays on the server. The browser only ever receives the signed URL,
which ElevenLabs issues for one conversation and which expires shortly afterwards.
"""
from __future__ import annotations

import json
import os
import re
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from statistics import mean
from typing import Callable, Literal, Optional
from zoneinfo import ZoneInfo

import requests
from fastapi import APIRouter, Query, Request
from pydantic import BaseModel, Field, field_validator

from ..config import MODEL_RESOLUTION, PROJECT_ROOT, TIMEZONE
from .service import ServiceError

ELEVENLABS_SIGNED_URL = "https://api.elevenlabs.io/v1/convai/conversation/get-signed-url"
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _env_file_values(keys: tuple[str, ...]) -> dict[str, str]:
    """Read keys straight from backend/.env (last non-empty value wins), so edits apply without a restart."""
    out: dict[str, str] = {}
    path = PROJECT_ROOT / ".env"
    if not path.exists():
        return out
    for raw in path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        k, v = k.strip(), v.strip().strip('"').strip("'")
        if k in keys and v:
            out[k] = v
    return out


_SECRET_CACHE: dict[str, str] = {}


def _secret_values() -> dict[str, str]:
    """AWS deployment: read the ElevenLabs key + agent id from Secrets Manager (cached per Lambda container)."""
    arn = (os.environ.get("HAWA_ELEVENLABS_SECRET_ARN") or "").strip()
    if not arn:
        return {}
    if not _SECRET_CACHE:
        try:
            import boto3
            raw = boto3.client("secretsmanager").get_secret_value(SecretId=arn)["SecretString"]
            _SECRET_CACHE.update({k: str(v) for k, v in json.loads(raw).items() if v})
        except Exception:  # noqa: BLE001 - voice stays "not configured"; never log the secret
            return {}
    return _SECRET_CACHE


def _voice_config() -> tuple[str, str]:
    keys = ("ELEVENLABS_API_KEY", "ELEVENLABS_AGENT_ID")
    file_vals = {**_secret_values(), **_env_file_values(keys)}
    # A non-empty process environment variable wins over the file.
    key = (os.environ.get(keys[0]) or "").strip() or file_vals.get(keys[0], "")
    agent = (os.environ.get(keys[1]) or "").strip() or file_vals.get(keys[1], "")
    return key, agent


class FeedbackIn(BaseModel):
    kind: Literal["general", "issue", "feature", "feedback"]
    name: str = Field(min_length=1, max_length=80)
    email: str = Field(min_length=3, max_length=200)
    message: str = Field(min_length=10, max_length=4000)
    page: Optional[str] = Field(default=None, max_length=200)
    rating: Optional[int] = Field(default=None, ge=1, le=5)

    @field_validator("email")
    @classmethod
    def _email(cls, v: str) -> str:
        v = v.strip()
        if not EMAIL_RE.match(v):
            raise ValueError("Enter a valid email address.")
        return v

    @field_validator("name", "message")
    @classmethod
    def _strip(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("This field is required.")
        return v


def build_router(get_service: Callable) -> APIRouter:
    router = APIRouter()

    # ------------------------------------------------------------------ forecast series
    @router.get("/forecast/series", tags=["data"])
    def forecast_series(hours_back: int = Query(6, ge=0, le=48), hours_ahead: int = Query(24, ge=1, le=72)):
        """Hourly corridor PM2.5 (model estimate, µg/m³) and weather from the stored snapshot.

        Values are the Open-Meteo/CAMS model (~45 km grid) at the corridor anchors, averaged per hour
        over anchors with a valid record. They are not street-level measurements.
        """
        svc = get_service()
        now = datetime.now(timezone.utc)
        if svc.settings.data_mode == "fixture":
            svc.refresh_fixture_snapshot(now=now)
        recs = svc._mode_filter(svc.snapshots.query_all(now - timedelta(hours=hours_back),
                                                        now + timedelta(hours=hours_ahead), now))
        tz = ZoneInfo(TIMEZONE)
        hours: dict[str, list[dict]] = {}
        for r in recs:
            if r.get("quality_flag") != "valid" or r.get("pm2_5_ug_m3") is None:
                continue
            hours.setdefault(r["valid_time_utc"], []).append(r)

        def wx(rows, key):
            vals = [((r.get("weather") or {}).get(key) or {}).get("value") for r in rows]
            vals = [v for v in vals if isinstance(v, (int, float))]
            return round(mean(vals), 1) if vals else None

        points = []
        for t in sorted(hours):
            rows = hours[t]
            pm = [float(r["pm2_5_ug_m3"]) for r in rows]
            dt = datetime.strptime(t, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
            points.append({
                "valid_time_utc": t,
                "valid_time_local": dt.astimezone(tz).strftime("%Y-%m-%dT%H:%M%z"),
                "is_past": dt <= now,
                "mean_pm25_ug_m3": round(mean(pm), 1),
                "min_pm25_ug_m3": round(min(pm), 1),
                "max_pm25_ug_m3": round(max(pm), 1),
                "anchors_valid": len(rows),
                "temperature_c": wx(rows, "temperature_2m"),
                "relative_humidity_pct": wx(rows, "relative_humidity_2m"),
                "wind_speed_kmh": wx(rows, "wind_speed_10m"),
            })
        sources = sorted({str(r.get("source")) for r in recs if r.get("source")})
        is_synthetic = any("SYNTHETIC" in str(r.get("source", "")).upper() for r in recs) or svc.settings.data_mode == "fixture"
        return {
            "data_mode": svc.settings.data_mode,
            "is_synthetic": is_synthetic,
            "unit": "µg/m³",
            "points": points,
            "sources": sources,
            "retrieved_at_max": max((r["retrieved_at"] for r in recs), default=None),
            "resolution": MODEL_RESOLUTION,
            "note": ("Hourly mean of the modelled PM2.5 at the corridor anchors (Open-Meteo / CAMS global, ~45 km grid). "
                     "A regional model estimate, not a street-level measurement."),
        }

    # ------------------------------------------------------------------ voice agent
    @router.get("/voice/status", tags=["voice"])
    def voice_status():
        key, agent = _voice_config()
        from ..voice_agent import agent_state
        st = agent_state() or {}
        return {"configured": bool(key and agent), "api_key_set": bool(key), "agent_id_set": bool(agent),
                "provider": "ElevenLabs Agents",
                "agent_provisioned": st.get("status") == "ok" and st.get("agent_id") == agent,
                "agent_provisioned_at": st.get("configured_at"),
                "how_to_fix": None if (key and agent) else
                "Add ELEVENLABS_API_KEY and ELEVENLABS_AGENT_ID to backend/.env, then restart the server."}

    @router.get("/voice/agent-config", tags=["voice"])
    def voice_agent_config():
        """What the server configures on the ElevenLabs agent (prompt + tools). Never returns secrets."""
        from ..voice_agent import agent_state, load_agent_files
        files = load_agent_files()
        key, agent = _voice_config()
        return {"configured_on_server": bool(key and agent),
                "agent_id_set": bool(agent),
                "tools": [{"name": t["name"], "description": t["description"]} for t in files["tools"]],
                "first_message": files["first_message"],
                "prompt_chars": len(files["prompt"]),
                "last_provisioning": agent_state()}

    @router.post("/voice/provision", tags=["voice"])
    def voice_provision(request: Request, force: bool = Query(False)):
        """Create/update the client tools and the agent prompt on ElevenLabs. Local requests only."""
        from ..voice_agent import ProvisionError, provision
        host = (request.client.host if request.client else "") or ""
        if host not in {"127.0.0.1", "::1", "localhost", "testclient"} and os.environ.get("HAWA_ALLOW_REMOTE_PROVISION") != "true":
            raise ServiceError(403, "Agent set-up can only be started from this computer.")
        key, agent = _voice_config()
        try:
            return provision(key, agent, force=force)
        except ProvisionError as exc:
            raise ServiceError(502 if exc.status else 400, str(exc), how_to_fix=exc.how_to_fix) from exc

    @router.get("/voice/signed-url", tags=["voice"])
    def voice_signed_url():
        key, agent = _voice_config()
        if not key or not agent:
            raise ServiceError(503, "The voice assistant is not configured on this server.",
                               how_to_fix="Add ELEVENLABS_API_KEY and ELEVENLABS_AGENT_ID to backend/.env, then restart.")
        try:
            resp = requests.get(ELEVENLABS_SIGNED_URL, params={"agent_id": agent},
                                headers={"xi-api-key": key}, timeout=10)
        except requests.RequestException as exc:
            raise ServiceError(502, "Could not reach ElevenLabs.", how_to_fix="Check this computer's internet connection.",
                               detail=type(exc).__name__) from exc
        if resp.status_code == 401:
            raise ServiceError(502, "ElevenLabs rejected the API key.",
                               how_to_fix="Check ELEVENLABS_API_KEY in backend/.env (it needs the Agents/ConvAI permission).")
        if resp.status_code in (404, 422):
            raise ServiceError(502, "ElevenLabs could not find that agent.",
                               how_to_fix="Check ELEVENLABS_AGENT_ID in backend/.env.")
        if not resp.ok:
            raise ServiceError(502, f"ElevenLabs returned HTTP {resp.status_code}.",
                               how_to_fix="Try again in a moment.", detail=resp.text[:300])
        signed = (resp.json() or {}).get("signed_url")
        if not signed:
            raise ServiceError(502, "ElevenLabs did not return a signed URL.")
        return {"signed_url": signed, "connection_type": "websocket"}

    # ------------------------------------------------------------------ feedback
    @router.post("/feedback", tags=["feedback"], status_code=201)
    def feedback(body: FeedbackIn):
        folder = PROJECT_ROOT / "data" / "feedback"
        folder.mkdir(parents=True, exist_ok=True)
        entry = {"id": uuid.uuid4().hex[:12], "received_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                 **body.model_dump()}
        with open(folder / "feedback.jsonl", "a", encoding="utf-8") as fh:
            fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
        return {"status": "saved", "id": entry["id"],
                "stored_in": "data/feedback/feedback.jsonl on the Hawa Mode server"}

    return router


def feedback_file() -> Path:
    return PROJECT_ROOT / "data" / "feedback" / "feedback.jsonl"
