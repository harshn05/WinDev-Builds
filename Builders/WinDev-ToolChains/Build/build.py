from __future__ import annotations

import argparse
import sys
from pathlib import Path

BUILD_DIR = Path(__file__).resolve().parent
if str(BUILD_DIR) not in sys.path:
    sys.path.insert(0, str(BUILD_DIR))

from windev_toolchains.cli import run


def main() -> int:
    parser = argparse.ArgumentParser(
        prog="WinDev-ToolChains Builder",
        description="Build portable MinGW-w64 and MSVC toolchains, with optional LLVM/Clang.",
    )
    parser.add_argument("action", nargs="?", choices=("build", "plan", "validate", "clean"), default="build")
    parser.add_argument("--repo-root", type=Path, default=Path(__file__).resolve().parents[3])
    parser.add_argument("--output-root", type=Path)
    parser.add_argument("--module-dir", type=Path, help="Explicit module directory to validate")
    parser.add_argument("--keep-work", action="store_true", help="Keep temporary extraction files")
    parser.add_argument("--full", action="store_true", help="Include LLVM/Clang in addition to MinGW and MSVC")
    parser.add_argument("--vs", choices=("2019", "2022", "2026", "latest"), help="Visual Studio channel for portable MSVC")
    parser.add_argument("--msvc-version", help="Explicit MSVC toolset version, e.g. 14.52")
    parser.add_argument("--sdk-version", help="Explicit Windows SDK version, e.g. 28000")
    parser.add_argument(
        "--accept-msvc-license",
        action="store_true",
        help=(
            "Explicitly authorize the upstream portable MSVC script to pass --accept-license. "
            "Use only after reviewing the Microsoft terms and confirming you are authorized to accept them."
        ),
    )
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
