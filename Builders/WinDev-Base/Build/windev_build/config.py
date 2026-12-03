from __future__ import annotations

import tomllib
from pathlib import Path

from .models import Package


def load_config(path: Path) -> tuple[list[Package], list[str]]:
    with path.open("rb") as stream:
        raw = tomllib.load(stream)

    packages = [
        Package.from_dict(name, data)
        for name, data in raw.get("packages", {}).items()
    ]
    required_paths = list(raw.get("validation", {}).get("required_directories", []))
    return packages, required_paths
