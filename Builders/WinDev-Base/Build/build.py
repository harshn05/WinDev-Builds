from __future__ import annotations

import argparse
import sys
from pathlib import Path

from windev_build.cli import run


def main() -> int:
    parser = argparse.ArgumentParser(
        prog="WinDev-Base Builder",
        description="Build/update WinDev-Base in a staging directory.",
    )
    parser.add_argument("action", nargs="?", choices=("build", "plan", "validate", "freeze-vscode"), default="build")
    parser.add_argument("--repo-root", type=Path, default=Path(__file__).resolve().parents[3])
    parser.add_argument("--output-root", type=Path)
    parser.add_argument("--jobs", type=int, default=4, help="Maximum concurrent package downloads (default: 4)")
    parser.add_argument("--include-optional", action="store_true", help="Fail the build if optional packages fail")
    parser.add_argument("--keep-work", action="store_true", help="Preserve the staging candidate when a build fails")
    parser.add_argument(
        "--full",
        action="store_true",
        help="Include all enabled packages, including optional packages",
    )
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
