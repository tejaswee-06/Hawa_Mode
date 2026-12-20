"""Local initialisation (idempotent): folders, .env from .env.example, SQLite snapshot store."""
import shutil

import _bootstrap  # noqa: F401
from _bootstrap import ROOT


def main() -> int:
    for d in ("data/graph", "data/raw", "data/curated", "data/fixtures", "reports/benchmark", "reports/ml", "logs"):
        (ROOT / d).mkdir(parents=True, exist_ok=True)
    env, example = ROOT / ".env", ROOT / ".env.example"
    if not env.exists() and example.exists():
        shutil.copyfile(example, env)
        print("created .env from .env.example")
    from backend.config import get_settings
    from backend.storage.factory import make_snapshot_store
    s = get_settings()
    store = make_snapshot_store(s)
    print(f"data mode: {s.data_mode} | storage: {s.storage_backend} | snapshots: {store.describe()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
