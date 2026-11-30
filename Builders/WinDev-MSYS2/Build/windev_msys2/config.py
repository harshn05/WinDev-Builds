from __future__ import annotations

import tomllib
from pathlib import Path


def load_config(path: Path) -> dict:
    with path.open("rb") as stream:
        data = tomllib.load(stream)

    installer = data.get("installer", {})
    build = data.get("build", {})
    packages = data.get("packages", {}).get("names", [])
    validation = data.get("validation", {}).get("required_paths", [])

    for key in ("version", "url", "filename"):
        if not installer.get(key):
            raise ValueError(f"Missing installer.{key} in {path}")
    if not packages or not all(isinstance(x, str) and x.strip() for x in packages):
        raise ValueError("packages.names must contain at least one non-empty package name")
    if len(packages) != len(set(packages)):
        raise ValueError("packages.names contains duplicate package names")
    if not validation:
        raise ValueError("validation.required_paths must not be empty")

    return {
        "installer": installer,
        "build": {
            "update_system": bool(build.get("update_system", True)),
            "remove_pacman_cache": bool(build.get("remove_pacman_cache", True)),
            "initialize_shell": bool(build.get("initialize_shell", True)),
        },
        "packages": packages,
        "required_paths": validation,
    }
