from __future__ import annotations

import argparse
import sys
from pathlib import Path

if sys.version_info < (3, 11):
    print("[WinDev][ERROR] Python 3.11 or newer is required.", file=sys.stderr)
    raise SystemExit(2)

BUILD_DIR = Path(__file__).resolve().parent
if str(BUILD_DIR) not in sys.path:
    sys.path.insert(0, str(BUILD_DIR))

from windev_dotnet.lifecycle import run


def main() -> int:
    parser = argparse.ArgumentParser(
        prog="WinDev-DotNet Builder",
        description="Build the portable .NET SDK and MicrostructureStudio NuGet environment.",
    )
    parser.add_argument(
        "action",
        nargs="?",
        choices=("build", "plan", "validate", "clean"),
        default="build",
    )
    parser.add_argument("--repo-root", type=Path, default=Path(__file__).resolve().parents[3])
    parser.add_argument("--full", action="store_true", help="Install and cache MicrostructureStudio NuGet dependencies")
    parser.add_argument("--output-root", type=Path)
    parser.add_argument("--module-dir", type=Path, help="Module directory to validate")
    parser.add_argument("--project-file", type=Path, help="Use a local MicrostructureStudio .csproj instead of downloading main")
    parser.add_argument("--keep-work", action="store_true", help="Keep temporary project and NuGet restore files")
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
