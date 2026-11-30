from __future__ import annotations

import argparse
import sys
from pathlib import Path

# Make the builder package importable regardless of the caller's working directory
# or how the repository was launched (Build.cmd, direct Python, or IDE).
BUILD_DIR = Path(__file__).resolve().parent
if str(BUILD_DIR) not in sys.path:
    sys.path.insert(0, str(BUILD_DIR))

from windev_python.cli import run


def main() -> int:
    parser = argparse.ArgumentParser(
        prog="WinDev-Python Builder",
        description="Discover, download, install and validate the WinPython runtime.",
    )
    parser.add_argument("action", nargs="?", choices=("build", "plan", "validate"), default="build")
    parser.add_argument("--repo-root", type=Path, default=Path(__file__).resolve().parents[3])
    parser.add_argument("--output-root", type=Path)
    parser.add_argument("--keep-work", action="store_true", help="Keep extracted build work files")
    args = parser.parse_args()
    try:
        return run(args)
    except KeyboardInterrupt:
        print("\n[WinDev] Cancelled by user.")
        return 130
    except Exception as exc:
        print(f"[WinDev][ERROR] {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
