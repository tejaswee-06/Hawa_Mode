"""Build a ZIP for AWS Lambda's route API.

Default mode installs NetworkX from PyPI. Use --reuse-installed when running in
an offline environment that already has a compatible NetworkX installed. Boto3
is supplied by the AWS Lambda Python runtime; requirements.txt installs it for
local development and tests.
"""
from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", default="build/hawa-mode-route-lambda.zip")
    parser.add_argument(
        "--reuse-installed",
        action="store_true",
        help="Copy the currently installed NetworkX package instead of downloading it.",
    )
    args = parser.parse_args()

    if sys.version_info < (3, 11):
        raise SystemExit("Use Python 3.11+; Python 3.13 is recommended to match template.yaml.")

    build_root = ROOT / "build" / "lambda_package"
    if build_root.exists():
        shutil.rmtree(build_root)
    build_root.mkdir(parents=True)

    if args.reuse_installed:
        try:
            import networkx
        except ImportError as exc:
            raise SystemExit("NetworkX is not installed. Install requirements-lambda.txt first.") from exc
        installed_package = Path(networkx.__file__).resolve().parent
        shutil.copytree(installed_package, build_root / "networkx")
        print(f"Reused installed NetworkX {networkx.__version__} from {installed_package}")
    else:
        subprocess.run(
            [sys.executable, "-m", "pip", "install", "--upgrade", "-r", str(ROOT / "requirements-lambda.txt"), "-t", str(build_root)],
            check=True,
        )

    shutil.copytree(ROOT / "backend", build_root / "backend", ignore=shutil.ignore_patterns("__pycache__", "*.ipynb"))

    output = ROOT / args.output
    output.parent.mkdir(parents=True, exist_ok=True)
    if output.exists():
        output.unlink()
    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
        for path in build_root.rglob("*"):
            if path.is_file():
                archive.write(path, path.relative_to(build_root).as_posix())
    print(f"Created {output} ({output.stat().st_size:,} bytes)")
    print("Lambda handler: backend.api.lambda_handler.lambda_handler")
    print("Boto3 is resolved from the AWS Lambda Python runtime.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
