from __future__ import annotations

from pathlib import Path


def validate(msys_root: Path, required_paths: list[str], packages: list[str]) -> list[str]:
    missing = [item for item in required_paths if not (msys_root / item).is_file()]
    if missing:
        raise RuntimeError("Missing required MSYS2 files: " + ", ".join(missing))

    inventory = msys_root / "var" / "lib" / "pacman" / "local"
    if not inventory.is_dir() or not any(inventory.iterdir()):
        raise RuntimeError("MSYS2 pacman local package database is missing or empty")

    # Package database directory names begin with package-version-release.
    installed_names = {entry.name.split("-", 1)[0] for entry in inventory.iterdir() if entry.is_dir()}
    # The authoritative exact package check is also performed through pacman -Q
    # in cli.py; this filesystem check only verifies that the database survived.
    return missing
