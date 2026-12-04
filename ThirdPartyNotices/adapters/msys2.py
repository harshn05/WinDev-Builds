"""WinDev-MSYS2 adapter based on the staged pacman local package database.

The staged payload is authoritative for installed package presence. The
Build-Manifest inventory is cross-checked, while pacman desc/files metadata
provides package identity and file-ownership evidence. License values from
pacman are retained only as review signals; they are not converted to SPDX.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from engine.license_discovery import discover_legal_files
from engine.models import ComponentRecord, Discovery, License, Source, normalize_relative_path

MODULE = "WinDev-MSYS2"
PACMAN_DB_RELATIVE = Path("var/lib/pacman/local")


def _parse_pacman_fields(path: Path) -> dict[str, list[str]]:
    """Parse pacman desc/files records into their named multi-value fields."""
    fields: dict[str, list[str]] = {}
    current: str | None = None
    for raw_line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = raw_line.strip("\r")
        if line.startswith("%") and line.endswith("%") and len(line) > 2:
            current = line[1:-1]
            fields.setdefault(current, [])
        elif current is not None and line:
            fields[current].append(line)
    return fields


def _one(fields: dict[str, list[str]], key: str, *, required: bool = False) -> str | None:
    values = fields.get(key, [])
    if not values:
        if required:
            raise ValueError(f"pacman metadata is missing %{key}%")
        return None
    if len(values) > 1:
        raise ValueError(f"pacman metadata has multiple values for %{key}%")
    return values[0]


def _safe_package_paths(values: list[str]) -> set[str]:
    paths: set[str] = set()
    for value in values:
        # Pacman file lists use POSIX paths. Directory entries end in '/';
        # only files can own legal-file contents.
        candidate = value.rstrip("/")
        if not candidate:
            continue
        try:
            paths.add(normalize_relative_path(candidate))
        except ValueError:
            # A malformed or non-payload path is not usable ownership evidence.
            continue
    return paths


def _manifest_inventory(manifest_path: Path) -> dict[str, str]:
    with Path(manifest_path).open("r", encoding="utf-8") as stream:
        manifest = json.load(stream)
    if not isinstance(manifest, dict):
        raise ValueError("Build-Manifest.json must contain a JSON object")
    if manifest.get("module") != MODULE:
        raise ValueError(f"expected {MODULE} manifest, got {manifest.get('module')!r}")
    rows = manifest.get("installed_packages")
    if not isinstance(rows, list):
        raise ValueError("MSYS2 Build-Manifest.json must contain installed_packages")
    inventory: dict[str, str] = {}
    for row in rows:
        if not isinstance(row, str):
            raise ValueError("installed_packages entries must be strings")
        parts = row.split(maxsplit=1)
        if len(parts) != 2:
            raise ValueError(f"invalid installed_packages entry: {row!r}")
        name, version = parts
        if name in inventory:
            raise ValueError(f"duplicate installed package in manifest: {name}")
        inventory[name] = version
    return inventory


def _load_local_packages(module_root: Path) -> list[dict[str, Any]]:
    db_root = module_root / PACMAN_DB_RELATIVE
    if not db_root.is_dir():
        raise FileNotFoundError(f"pacman local package database not found: {db_root}")

    packages: list[dict[str, Any]] = []
    for package_dir in sorted((p for p in db_root.iterdir() if p.is_dir()), key=lambda p: p.name.casefold()):
        desc_path = package_dir / "desc"
        files_path = package_dir / "files"
        if not desc_path.is_file():
            raise ValueError(f"pacman package record is missing desc: {package_dir}")
        desc = _parse_pacman_fields(desc_path)
        name = _one(desc, "NAME", required=True)
        version = _one(desc, "VERSION", required=True)
        if not name or not version:
            raise ValueError(f"pacman package record has empty identity: {desc_path}")
        file_fields = _parse_pacman_fields(files_path) if files_path.is_file() else {}
        packages.append({
            "name": name,
            "version": version,
            "url": _one(desc, "URL"),
            "license_metadata": tuple(desc.get("LICENSE", [])),
            "desc_path": desc_path,
            "files_path": files_path if files_path.is_file() else None,
            "owned_paths": _safe_package_paths(file_fields.get("FILES", [])),
        })

    if not packages:
        raise ValueError("pacman local package database is empty")
    names = [item["name"] for item in packages]
    if len(names) != len(set(names)):
        raise ValueError("pacman local package database contains duplicate package names")
    return packages


def discover(
    module_root: Path,
    manifest_path: Path,
    build_context: dict[str, Any] | None = None,
) -> list[ComponentRecord]:
    """Discover every installed MSYS2 package from staged pacman metadata.

    The staged pacman local database determines package presence, name and
    version. The manifest's pacman -Q inventory must match exactly to detect
    stale or inconsistent evidence. Legal files are attributed only when the
    pacman file list identifies that exact payload-relative file as owned by
    exactly one package.
    """
    root = Path(module_root).resolve(strict=True)
    if not root.is_dir():
        raise NotADirectoryError(root)
    manifest_inventory = _manifest_inventory(Path(manifest_path))
    packages = _load_local_packages(root)

    payload_inventory = {item["name"]: item["version"] for item in packages}
    if payload_inventory != manifest_inventory:
        missing_from_payload = sorted(set(manifest_inventory) - set(payload_inventory))
        missing_from_manifest = sorted(set(payload_inventory) - set(manifest_inventory))
        version_mismatches = sorted(
            name for name in set(payload_inventory) & set(manifest_inventory)
            if payload_inventory[name] != manifest_inventory[name]
        )
        raise ValueError(
            "pacman local database does not match Build-Manifest installed_packages; "
            f"missing_from_payload={missing_from_payload}, "
            f"missing_from_manifest={missing_from_manifest}, "
            f"version_mismatches={version_mismatches}"
        )

    legal_files = discover_legal_files(root)
    legal_by_key = {
        path.relative_to(root).as_posix().casefold(): path.relative_to(root).as_posix()
        for path, _kind in legal_files
    }
    owners: dict[str, set[str]] = {}
    for package in packages:
        for owned_path in package["owned_paths"]:
            key = owned_path.casefold()
            if key in legal_by_key:
                owners.setdefault(key, set()).add(package["name"])

    records: list[ComponentRecord] = []
    for package in packages:
        owned_legal = sorted(
            (
                legal_by_key[key]
                for key, package_owners in owners.items()
                if package["name"] in package_owners and len(package_owners) == 1
            ),
            key=str.casefold,
        )
        evidence = [
            package["desc_path"].relative_to(root).as_posix(),
        ]
        if package["files_path"] is not None:
            evidence.append(package["files_path"].relative_to(root).as_posix())
        url = package["url"]
        license_status = "needs-review" if package["license_metadata"] or owned_legal else "unknown"
        records.append(ComponentRecord.create(
            name=package["name"],
            version=package["version"],
            component_type="package",
            module=MODULE,
            source=Source(type="upstream" if url else "pacman", url=url),
            discovery=Discovery(
                method="pacman-local-database+staged-payload",
                confidence="verified",
                evidence=tuple(sorted(evidence, key=str.casefold)),
            ),
            license=License(
                status=license_status,
                expression=None,
                files=tuple(owned_legal),
            ),
            review_required=True,
        ))
    return records
