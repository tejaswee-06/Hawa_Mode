"""Local filesystem ObjectStore (same keys as S3: raw/..., curated/...)."""
from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Any

from .base import ObjectStore


class LocalObjectStore(ObjectStore):
    def __init__(self, root: Path | str):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)

    def _path(self, key: str) -> Path:
        key = key.replace("\\", "/").lstrip("/")
        if ".." in key.split("/"):
            raise ValueError(f"unsafe object key {key!r}")
        return self.root.joinpath(*key.split("/"))

    def _atomic_write(self, path: Path, data: bytes) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".tmp-")
        try:
            with os.fdopen(fd, "wb") as fh:
                fh.write(data)
            os.replace(tmp, path)
        except BaseException:
            Path(tmp).unlink(missing_ok=True)
            raise

    def exists(self, key: str) -> bool:
        return self._path(key).exists()

    def put_json(self, key: str, obj: Any) -> None:
        self._atomic_write(self._path(key), json.dumps(obj, separators=(",", ":"), ensure_ascii=False).encode("utf-8"))

    def get_json(self, key: str) -> Any:
        return json.loads(self._path(key).read_text(encoding="utf-8"))

    def put_jsonl(self, key: str, rows: list[dict]) -> None:
        body = "\n".join(json.dumps(r, separators=(",", ":"), ensure_ascii=False) for r in rows)
        self._atomic_write(self._path(key), body.encode("utf-8"))

    def get_jsonl(self, key: str) -> list[dict]:
        text = self._path(key).read_text(encoding="utf-8")
        return [json.loads(line) for line in text.splitlines() if line.strip()]

    def list_keys(self, prefix: str) -> list[str]:
        base = self.root
        out = []
        for p in base.rglob("*"):
            if p.is_file() and not p.name.startswith(".tmp-"):
                key = p.relative_to(base).as_posix()
                if key.startswith(prefix):
                    out.append(key)
        return sorted(out)

    def describe(self) -> str:
        return f"local-filesystem:{self.root}"
