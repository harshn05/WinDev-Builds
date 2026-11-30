from __future__ import annotations

import os
import subprocess
from pathlib import Path


def run_msys_command(msys_root: Path, command: str, logger, *, allow_failure=False) -> int:
    bash = msys_root / "usr" / "bin" / "bash.exe"
    if not bash.is_file():
        raise RuntimeError(f"MSYS2 Bash not found: {bash}")

    env = os.environ.copy()
    env["MSYSTEM"] = "MSYS"
    env["CHERE_INVOKING"] = "1"
    env["MSYS2_PATH_TYPE"] = "inherit"
    logger.info("MSYS2: %s", command)
    completed = subprocess.run(
        [str(bash), "--login", "-c", command],
        cwd=msys_root,
        env=env,
        check=False,
    )
    if completed.returncode and not allow_failure:
        raise RuntimeError(
            f"MSYS2 command failed ({completed.returncode}): {command}"
        )
    return completed.returncode


def initialize(msys_root: Path, logger) -> None:
    # First login initializes MSYS2's filesystem and runtime state.
    run_msys_command(msys_root, " ", logger)


def update_system(msys_root: Path, logger) -> None:
    # A core update can terminate its own shell. Run a fresh login shell for
    # the second pass, matching the official MSYS2 CI update pattern.
    for pass_number in (1, 2):
        logger.info("MSYS2 system update pass %d/2", pass_number)
        run_msys_command(
            msys_root, "pacman --noconfirm -Syuu", logger, allow_failure=True
        )
    # Verify that pacman is operational and its local database can be queried.
    run_msys_command(msys_root, "pacman -Q pacman", logger)


def install_packages(msys_root: Path, packages: list[str], logger) -> None:
    package_args = " ".join(packages)
    run_msys_command(
        msys_root,
        f"pacman --noconfirm --needed -S {package_args}",
        logger,
    )


def query_packages(msys_root: Path, logger) -> str:
    bash = msys_root / "usr" / "bin" / "bash.exe"
    env = os.environ.copy()
    env.update({"MSYSTEM": "MSYS", "CHERE_INVOKING": "1"})
    completed = subprocess.run(
        [str(bash), "--login", "-c", "pacman -Q"],
        cwd=msys_root,
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    if completed.returncode:
        raise RuntimeError("Could not obtain pacman -Q installed package inventory")
    return completed.stdout
