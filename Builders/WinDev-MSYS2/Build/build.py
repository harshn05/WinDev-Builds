from __future__ import annotations

import argparse
import sys
from pathlib import Path

# Ensure the builder's own directory is importable,
# including when running with embedded Python.
BUILD_DIR = Path(__file__).resolve().parent
if str(BUILD_DIR) not in sys.path:
    sys.path.insert(0, str(BUILD_DIR))

from windev_msys2.cli import run


def main() -> int:
    parser = argparse.ArgumentParser(
        prog="WinDev-MSYS2 Builder",
        description="Build a fresh MSYS2 runtime in an isolated staging directory.",
    )
    parser.add_argument(
        "action", nargs="?", choices=("build", "plan", "validate", "clean"),
        default="build",
    )
    parser.add_argument("--repo-root", type=Path, default=Path(__file__).resolve().parents[3])
    parser.add_argument("--output-root", type=Path)
    parser.add_argument("--keep-work", action="store_true", help="Keep the extracted working installation")
    parser.add_argument("--full", action="store_true", help="Install all configured packages and full WinDev integrations")
    args = parser.parse_args()
    try:
        return run(args)
    except KeyboardInterrupt:
        print("\n[WinDev] Cancelled by user.")
        return 130
    except Exception as exc:
        print(f"[WinDev][ERROR] {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
