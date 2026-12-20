"""Exit 0 if the pinned requirements file(s) were already installed into this venv (hash marker), else 1.
    python scripts/check_requirements.py requirements.txt [requirements-dev.txt] [--mark]"""
import hashlib
import sys
from pathlib import Path

files = [a for a in sys.argv[1:] if not a.startswith("--")]
mark = "--mark" in sys.argv
h = hashlib.sha256()
for f in files:
    h.update(Path(f).read_bytes())
h.update(sys.version.encode())
marker = Path(sys.prefix) / ("hawa_installed_" + "_".join(Path(f).stem for f in files) + ".sha256")
if mark:
    marker.write_text(h.hexdigest(), encoding="utf-8")
    sys.exit(0)
sys.exit(0 if marker.exists() and marker.read_text(encoding="utf-8").strip() == h.hexdigest() else 1)
