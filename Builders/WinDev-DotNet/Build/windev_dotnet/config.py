from __future__ import annotations

import tomllib
from pathlib import Path
from typing import Any


class ConfigError(RuntimeError):
    pass


def load_config(path: Path) -> dict[str, Any]:
    try:
        with path.open("rb") as stream:
            data = tomllib.load(stream)
    except FileNotFoundError as exc:
        raise ConfigError(f"Builder configuration was not found: {path}") from exc
    except tomllib.TOMLDecodeError as exc:
        raise ConfigError(f"Invalid TOML configuration {path}: {exc}") from exc

    for section in ("dotnet", "project", "nuget"):
        if not isinstance(data.get(section), dict):
            raise ConfigError(f"Missing or invalid [{section}] section in {path}")

    required = {
        "dotnet": ("architecture", "release_index_url"),
        "project": ("repository", "branch", "project_path", "raw_url"),
        "nuget": ("source_name", "source_url", "packages_dir", "http_cache_dir", "plugins_cache_dir", "scratch_dir", "restore_rid"),
    }
    for section, keys in required.items():
        for key in keys:
            value = data[section].get(key)
            if not isinstance(value, str) or not value.strip():
                raise ConfigError(f"Missing or empty [{section}].{key} in {path}")

    if data["dotnet"]["architecture"] != "win-x64":
        raise ConfigError("This builder currently supports only the win-x64 .NET SDK archive.")

    return data
