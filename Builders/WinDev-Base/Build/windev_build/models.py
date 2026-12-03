from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class Package:
    name: str
    enabled: bool
    required: bool
    source_type: str
    source: str
    asset_pattern: str
    install_type: str
    destination: str
    preserve: tuple[str, ...] = ()
    include: tuple[str, ...] = ()
    rename: dict[str, str] | None = None
    executable: str = ""
    strip_root: bool = False
    notes: str = ""
    architecture: str = "x64"

    @classmethod
    def from_dict(cls, name: str, data: dict[str, Any]) -> "Package":
        return cls(
            name=name,
            enabled=bool(data.get("enabled", True)),
            required=bool(data.get("required", False)),
            source_type=str(data["source_type"]),
            source=str(data["source"]),
            asset_pattern=str(data.get("asset_pattern", "")),
            install_type=str(data["install_type"]),
            destination=str(data.get("destination", "")),
            preserve=tuple(data.get("preserve", [])),
            include=tuple(data.get("include", [])),
            rename=dict(data.get("rename", {})),
            executable=str(data.get("executable", "")),
            strip_root=bool(data.get("strip_root", False)),
            notes=str(data.get("notes", "")),
            architecture=str(data.get("architecture", "x64")),
        )


@dataclass
class ResolvedPackage:
    package: Package
    version: str
    url: str
    asset_name: str
    download_path: Path | None = None
    sha256: str | None = None
    status: str = "Pending"
    error: str | None = None
