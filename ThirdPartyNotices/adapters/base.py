"""WinDev-Base adapter for builder-managed packages in a staged payload.

The adapter treats the staged module payload as the existence check and the
Build-Manifest plus packages.toml as supporting identity/version evidence.
It does not infer SPDX identifiers or claim that a discovered legal file
necessarily governs a package.
"""
from __future__ import annotations

import json
from pathlib import Path
import tomllib
from typing import Any

from engine.license_discovery import discover_legal_files
from engine.models import ComponentRecord, Discovery, License, Source, normalize_relative_path

MODULE = "WinDev-Base"


def load_package_specs(config_path: Path) -> dict[str, dict[str, Any]]:
    """Load package metadata from the Base builder's packages.toml."""
    path = Path(config_path)
    with path.open("rb") as stream:
        data = tomllib.load(stream)
    packages = data.get("packages")
    if not isinstance(packages, dict):
        raise ValueError("Base package configuration must contain a [packages] table")
    return {str(name): dict(spec) for name, spec in packages.items() if isinstance(spec, dict)}


def _load_manifest(manifest_path: Path) -> dict[str, Any]:
    path = Path(manifest_path)
    with path.open("r", encoding="utf-8") as stream:
        manifest = json.load(stream)
    if not isinstance(manifest, dict):
        raise ValueError("Build-Manifest.json must contain a JSON object")
    if manifest.get("module") != MODULE:
        raise ValueError(f"expected {MODULE} manifest, got {manifest.get('module')!r}")
    if not isinstance(manifest.get("packages"), list):
        raise ValueError("Base build manifest must contain a packages array")
    return manifest


def _payload_evidence(module_root: Path, destination: str) -> str | None:
    """Return a safe payload-relative evidence path if the destination exists."""
    relative = normalize_relative_path(destination)
    candidate = Path(module_root).joinpath(*relative.split("/"))
    try:
        resolved_root = Path(module_root).resolve(strict=True)
        resolved_candidate = candidate.resolve(strict=True)
        resolved_candidate.relative_to(resolved_root)
    except (OSError, ValueError):
        return None
    if not (resolved_candidate.is_file() or resolved_candidate.is_dir()):
        return None
    return relative


def discover(
    module_root: Path,
    manifest_path: Path,
    build_context: dict[str, Any],
) -> list[ComponentRecord]:
    """Discover installed Base builder packages that are present in the payload.

    Required build_context keys:
      package_specs: mapping from package name to its packages.toml table.

    Optional keys:
      package_config_path: path to packages.toml (used when package_specs absent).

    Packages that were not installed, have no matching configuration, or have
    no corresponding staged destination are omitted rather than guessed.
    """
    root = Path(module_root).resolve(strict=True)
    if not root.is_dir():
        raise NotADirectoryError(root)
    manifest = _load_manifest(Path(manifest_path))

    package_specs = build_context.get("package_specs")
    if package_specs is None:
        config_path = build_context.get("package_config_path")
        if config_path is None:
            raise ValueError("build_context requires package_specs or package_config_path")
        package_specs = load_package_specs(Path(config_path))
    if not isinstance(package_specs, dict):
        raise ValueError("build_context.package_specs must be a mapping")

    legal_files = discover_legal_files(root)
    package_rows: list[tuple[dict[str, Any], dict[str, Any], str]] = []
    for item in manifest["packages"]:
        if not isinstance(item, dict) or item.get("status") != "Installed":
            continue
        name = item.get("name")
        spec = package_specs.get(name) if isinstance(name, str) else None
        if not isinstance(spec, dict):
            continue
        destination = spec.get("destination")
        if not isinstance(destination, str) or not destination.strip():
            continue
        evidence = _payload_evidence(root, destination)
        if evidence is None:
            continue
        package_rows.append((item, spec, evidence))

    # A destination shared by multiple packages cannot safely attribute a legal
    # file to one package. Keep the component records, but leave that association
    # for review rather than duplicating or guessing it.
    destination_counts: dict[str, int] = {}
    for _, _, destination in package_rows:
        key = destination.casefold()
        destination_counts[key] = destination_counts.get(key, 0) + 1

    records: list[ComponentRecord] = []
    for item, spec, destination in sorted(package_rows, key=lambda row: str(row[0]["name"]).casefold()):
        name = str(item["name"])
        version_value = item.get("version")
        version = version_value if isinstance(version_value, str) and version_value.strip() else None
        install_type = str(spec.get("install_type", ""))
        associated_legal: list[str] = []
        # Only directory-style destinations provide a meaningful package root.
        # File destinations and shared directories are not used for attribution.
        if install_type in {"program_folder", "zip_merge", "archive_merge", "zip_select", "msys2_select"} and destination_counts[destination.casefold()] == 1:
            prefix = destination.rstrip("/").casefold() + "/"
            associated_legal = [
                path.relative_to(root).as_posix()
                for path, _kind in legal_files
                if path.relative_to(root).as_posix().casefold().startswith(prefix)
            ]

        source_url = item.get("url")
        source = Source(type="url" if isinstance(source_url, str) and source_url else None,
                        url=source_url if isinstance(source_url, str) and source_url else None)
        records.append(ComponentRecord.create(
            name=name,
            version=version,
            component_type="package",
            module=MODULE,
            source=source,
            discovery=Discovery(
                method="base-build-manifest+staged-payload",
                confidence="verified",
                evidence=(destination,),
            ),
            license=License(
                status="needs-review" if associated_legal else "unknown",
                expression=None,
                files=tuple(sorted(associated_legal, key=str.casefold)),
            ),
            review_required=True,
        ))
    return records
