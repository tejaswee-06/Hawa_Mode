"""Store the ElevenLabs API key and agent id in backend/.env (local file, never committed).

Run with SETUP_VOICE_ASSISTANT.bat, or:  python scripts/set_voice_keys.py
The API key is typed without being shown on screen.
"""
from __future__ import annotations

import getpass
import re
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ENV = ROOT / ".env"
EXAMPLE = ROOT / ".env.example"


def set_value(text: str, key: str, value: str) -> str:
    line = f"{key}={value}"
    if re.search(rf"^{key}=.*$", text, flags=re.M):
        return re.sub(rf"^{key}=.*$", line, text, flags=re.M)
    return text.rstrip("\n") + f"\n{line}\n"


def main() -> int:
    if not ENV.exists():
        if EXAMPLE.exists():
            shutil.copyfile(EXAMPLE, ENV)
        else:
            ENV.write_text("", encoding="utf-8")
    print("Hawa Assistant (ElevenLabs) set-up")
    print("The key is saved only in backend/.env on this computer. Leave a field empty to keep the current value.\n")
    key = getpass.getpass("ElevenLabs API key (hidden while typing): ").strip()
    agent = input("ElevenLabs Agent ID (looks like agent_...): ").strip()
    text = ENV.read_text(encoding="utf-8")
    if key:
        text = set_value(text, "ELEVENLABS_API_KEY", key)
    if agent:
        if not agent.startswith("agent_"):
            print("Note: agent ids usually start with 'agent_'. Saved anyway.")
        text = set_value(text, "ELEVENLABS_AGENT_ID", agent)
    ENV.write_text(text, encoding="utf-8")
    have_key = bool(re.search(r"^ELEVENLABS_API_KEY=\S+", text, flags=re.M))
    have_agent = bool(re.search(r"^ELEVENLABS_AGENT_ID=\S+", text, flags=re.M))
    print(f"\nAPI key set: {'yes' if have_key else 'NO'} | Agent ID set: {'yes' if have_agent else 'NO'}")
    if not (have_key and have_agent):
        print("Both values are needed. Run this again to add the missing one.")
        return 1
    # Do the rest of the agent work automatically: prompt, first message, 17 client tools, auth, languages.
    import subprocess
    import sys
    print()
    rc = subprocess.call([sys.executable, str(ROOT / "scripts" / "setup_voice_agent.py"), "--force"], cwd=str(ROOT))
    if rc != 0:
        print("The keys are saved. The agent set-up will be retried automatically when the server starts.")
    print("No restart is needed: the server reads backend/.env on every voice request.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
