"""Pre-flight checks used by RUN_HAWA_MODE.bat.

    python scripts/check_setup.py --graph     exit 0 = real graph present, 2 = missing, 3 = invalid
    python scripts/check_setup.py --python    exit 0 = supported Python version
    python scripts/check_setup.py --port 8000 exit 0 = port free, 4 = in use
"""
import argparse
import socket
import sys

import _bootstrap  # noqa: F401
from _bootstrap import ROOT

SUPPORTED = ((3, 12), (3, 13), (3, 14))


def check_graph() -> int:
    path = ROOT / "data" / "graph" / "graph.json"
    if not path.exists():
        print(f"[MISSING] Real Mumbai road graph not found: {path}")
        return 2
    try:
        from backend.geospatial.graph_loader import load_graph
        g = load_graph(path)
    except Exception as exc:  # noqa: BLE001
        print(f"[INVALID] {path}: {type(exc).__name__}: {exc}")
        return 3
    if g.meta.get("is_fixture"):
        print(f"[INVALID] {path} is labelled as a FIXTURE graph, not the real Mumbai graph.")
        return 3
    print(f"[OK] Road graph {g.graph_version}: {g.n_nodes} nodes, {g.n_edges} edges (extracted {g.meta.get('extracted_at')})")
    return 0


def check_python() -> int:
    v = sys.version_info[:2]
    if v in SUPPORTED:
        print(f"[OK] Python {sys.version.split()[0]}")
        return 0
    print(f"[ERROR] Python {sys.version.split()[0]} is not supported. Install Python 3.12 (64-bit) from https://www.python.org/downloads/")
    return 1


def check_port(port: int) -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(1)
        in_use = s.connect_ex(("127.0.0.1", port)) == 0
    if in_use:
        print(f"[ERROR] Port {port} is already in use (another Hawa Mode window or another program).")
        return 4
    print(f"[OK] Port {port} is free")
    return 0


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--graph", action="store_true")
    ap.add_argument("--python", action="store_true")
    ap.add_argument("--port", type=int)
    a = ap.parse_args()
    if a.python:
        raise SystemExit(check_python())
    if a.graph:
        raise SystemExit(check_graph())
    if a.port:
        raise SystemExit(check_port(a.port))
    ap.print_help()
