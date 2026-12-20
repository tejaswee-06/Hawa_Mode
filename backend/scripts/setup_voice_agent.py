"""Configure your ElevenLabs agent for Hawa Mode automatically.

    python scripts/setup_voice_agent.py            # uses ELEVENLABS_API_KEY / ELEVENLABS_AGENT_ID from backend/.env
    python scripts/setup_voice_agent.py --force    # re-apply even if nothing changed

Creates/updates the 17 client tools from voice/client_tools.json, sets the system prompt and first
message from voice/ and turns on private (signed-URL) authentication. Safe to run again: tools are
matched by name, so nothing is duplicated. The key is read from backend/.env and is never printed.
"""
from __future__ import annotations

import argparse
import sys

import _bootstrap  # noqa: F401


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--force", action="store_true")
    a = ap.parse_args()
    from backend.api.extras import _voice_config
    from backend.voice_agent import ProvisionError, provision

    key, agent = _voice_config()
    print("Hawa Assistant - configuring your ElevenLabs agent...")
    try:
        rep = provision(key, agent, force=a.force)
    except ProvisionError as exc:
        print(f"\n[FAILED] {exc}")
        if exc.how_to_fix:
            print(f"How to fix: {exc.how_to_fix}")
        return 1
    if rep.get("skipped"):
        print(f"Already configured ({rep.get('configured_at')}). Use --force to apply again.")
        return 0
    print(f"\n[OK] Agent {rep['agent_id']} configured.")
    print(f"  tools created: {len(rep['tools_created'])}, updated: {len(rep['tools_updated'])} (total {rep['tool_count']})")
    print(f"  authentication: {rep['auth']}")
    for k, v in rep["extras"].items():
        print(f"  {k}: {v}")
    print("\nOpen Hawa Mode and press the microphone in the bottom dock (or Alt+V).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
