"""WinDev-Python adapter based on the staged WinPython payload.

Installed distributions are discovered from their own .dist-info / .egg-info
metadata in the staged runtime. Build-Manifest installed_packages is retained
as build intent/context only: in Minimal mode it is empty, and in Full mode it
contains requested packages rather than the complete transitive environment.
No license is inferred from a package name or an unstructured License field.
"""
from __future__ import annotations

import json
import os
import re
from email.parser import BytesParser
from email.policy import compat32
from pathlib import Path
from typing import Any

from engine.license_discovery import classify_legal_filename
from engine.models import ComponentRecord, Discovery, License, Source, normalize_relative_path

MODULE = "WinDev-Python"
_METADATA_FILES = {"METADATA", "PKG-INFO"}


def _load_manifest(manifest_path: Path) -> dict[str, Any]:
    with Path(manifest_path).open("r", encoding="utf-8") as stream:
        manifest = json.load(stream)
    if not isinstance(manifest, dict):
        raise ValueError("Build-Manifest.json must contain a JSON object")
    if manifest.get("module") != MODULE:
        raise ValueError(f"expected {MODULE} manifest, got {manifest.get('module')!r}")
    if not isinstance(manifest.get("runtime"), dict):
        raise ValueError("WinDev-Python Build-Manifest.json must contain runtime metadata")
    if manifest.get("build_status") != "completed":
        raise ValueError("WinDev-Python manifest build_status must be completed")
    if manifest.get("build_mode") not in {"minimal", "full"}:
        raise ValueError("WinDev-Python manifest build_mode must be minimal or full")
    installed = manifest.get("installed_packages")
    if not isinstance(installed, list) or not all(isinstance(x, str) for x in installed):
        raise ValueError("WinDev-Python manifest installed_packages must be a string array")
    return manifest


def _normalize_project_name(value: str) -> str:
    return re.sub(r"[-_.]+", "-", value).casefold()


def _is_within(path: Path, root: Path) -> bool:
    try:
        path.resolve(strict=True).relative_to(root.resolve(strict=True))
        return True
    except (OSError, ValueError):
        return False


def _metadata_candidates(module_root: Path) -> list[tuple[Path, Path, bool]]:
    """Return (metadata file, distribution-info root) pairs in stable order."""
    found: list[tuple[Path, Path, bool]] = []
    for current, dirnames, filenames in os.walk(module_root, followlinks=False):
        current_path = Path(current)
        dirnames[:] = sorted(
            name for name in dirnames
            if name.casefold() != "thirdpartynotices"
            and not (current_path / name).is_symlink()
        )
        for dirname in sorted(list(dirnames), key=str.casefold):
            if not dirname.casefold().endswith((".dist-info", ".egg-info")):
                continue
            info_root = current_path / dirname
            metadata_files = [
                info_root / name for name in sorted(_METADATA_FILES)
                if (info_root / name).is_file() and not (info_root / name).is_symlink()
            ]
            if not metadata_files:
                continue
            # A valid distribution metadata directory must have exactly one
            # primary metadata document, not two competing identities.
            if len(metadata_files) > 1:
                raise ValueError(f"multiple distribution metadata files found in {info_root}")
            found.append((metadata_files[0], info_root, False))
            # Do not recurse into a metadata directory as a second package tree.
            dirnames.remove(dirname)

        # Legacy single-file .egg-info records contain PKG-INFO as a file.
        for filename in sorted(filenames, key=str.casefold):
            path = current_path / filename
            if filename.casefold().endswith(".egg-info") and path.is_file() and not path.is_symlink():
                found.append((path, path.parent, True))

    found.sort(key=lambda item: item[0].relative_to(module_root).as_posix().casefold())
    return found


def _read_distribution(metadata_path: Path, info_root: Path, module_root: Path, *, legacy_file: bool = False) -> dict[str, Any]:
    if not _is_within(metadata_path, module_root) or not _is_within(info_root, module_root):
        raise ValueError(f"distribution metadata escapes module payload: {metadata_path}")
    raw = metadata_path.read_bytes()
    message = BytesParser(policy=compat32).parsebytes(raw)
    name = message.get("Name")
    version = message.get("Version")
    if not isinstance(name, str) or not name.strip():
        raise ValueError(f"distribution metadata has no Name: {metadata_path}")
    if not isinstance(version, str) or not version.strip():
        raise ValueError(f"distribution metadata has no Version: {metadata_path}")

    info_relative = normalize_relative_path(info_root.relative_to(module_root).as_posix())
    metadata_relative = normalize_relative_path(metadata_path.relative_to(module_root).as_posix())
    evidence = [metadata_relative]

    direct_url_path = info_root / "direct_url.json"
    source_url: str | None = None
    if not legacy_file and direct_url_path.is_file() and not direct_url_path.is_symlink() and _is_within(direct_url_path, module_root):
        try:
            direct_url = json.loads(direct_url_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise ValueError(f"invalid direct_url.json for {name}: {direct_url_path}") from exc
        if isinstance(direct_url, dict) and isinstance(direct_url.get("url"), str):
            source_url = direct_url["url"]
            evidence.append(normalize_relative_path(direct_url_path.relative_to(module_root).as_posix()))

    # Only exact metadata-declared License-File paths and legal files contained
    # within this distribution's own metadata directory are associated.
    legal_paths: set[str] = set()
    for declared in ([] if legacy_file else message.get_all("License-File", [])):
        if not isinstance(declared, str) or not declared.strip():
            continue
        rel = Path(declared.replace("\\", "/"))
        if rel.is_absolute() or any(part in {"", ".", ".."} for part in rel.parts):
            continue
        candidate = (info_root / Path(*rel.parts))
        if candidate.is_file() and not candidate.is_symlink() and _is_within(candidate, info_root):
            legal_paths.add(normalize_relative_path(candidate.relative_to(module_root).as_posix()))

    for current, dirnames, filenames in ([] if legacy_file else os.walk(info_root, followlinks=False)):
        current_path = Path(current)
        dirnames[:] = sorted(
            name for name in dirnames if not (current_path / name).is_symlink()
        )
        for filename in sorted(filenames, key=str.casefold):
            path = current_path / filename
            if path.is_symlink() or not path.is_file():
                continue
            if classify_legal_filename(filename) is not None:
                legal_paths.add(normalize_relative_path(path.relative_to(module_root).as_posix()))

    expression = message.get("License-Expression")
    expression = expression.strip() if isinstance(expression, str) and expression.strip() else None
    legacy_license = message.get("License")
    # The free-form License field is deliberately not copied into expression.
    declared_license = expression is not None or bool(legacy_license and legacy_license.strip())
    status = "needs-review" if declared_license or legal_paths else "unknown"

    return {
        "name": name.strip(),
        "version": version.strip(),
        "key": _normalize_project_name(name),
        "source_url": source_url,
        "evidence": tuple(sorted(set(evidence), key=str.casefold)),
        "license_expression": expression,
        "license_status": status,
        "license_files": tuple(sorted(legal_paths, key=str.casefold)),
        "info_root": info_relative,
    }


def _discover_runtime(module_root: Path, manifest: dict[str, Any]) -> ComponentRecord:
    runtime = manifest["runtime"]
    version = runtime.get("winpython_version")
    version = version.strip() if isinstance(version, str) and version.strip() else None
    evidence: list[str] = []
    manifest_rel = normalize_relative_path(Path(manifest.get("_manifest_path", "Build-Manifest.json")).as_posix())
    if (module_root / "python" / "python.exe").is_file():
        evidence.append("python/python.exe")
    elif (module_root / "python.exe").is_file():
        evidence.append("python.exe")
    else:
        raise FileNotFoundError("staged WinPython interpreter not found (python/python.exe)")
    evidence.append(manifest_rel)
    url = runtime.get("release_url") or runtime.get("archive_url")
    source_url = url if isinstance(url, str) and url else None
    return ComponentRecord.create(
        name=str(runtime.get("distribution") or "WinPython"),
        version=version,
        component_type="python-runtime-distribution",
        module=MODULE,
        source=Source(type="upstream-release" if source_url else None, url=source_url),
        discovery=Discovery(
            method="python-build-manifest+staged-runtime",
            confidence="verified",
            evidence=tuple(sorted(set(evidence), key=str.casefold)),
        ),
        license=License(status="unknown", expression=None, files=()),
        review_required=True,
    )


def discover(
    module_root: Path,
    manifest_path: Path,
    build_context: dict[str, Any] | None = None,
) -> list[ComponentRecord]:
    """Discover WinPython runtime plus installed Python distributions.

    Distribution metadata in the staged payload is authoritative for presence,
    name and version. Manifest installed_packages is only build-intent evidence:
    Minimal mode has no extra pip packages, while Full mode lists requested
    packages and may omit their transitive dependencies.
    """
    root = Path(module_root).resolve(strict=True)
    if not root.is_dir():
        raise NotADirectoryError(root)
    manifest_file = Path(manifest_path).resolve(strict=True)
    if not _is_within(manifest_file, root):
        raise ValueError("Build-Manifest.json must be inside the staged WinDev-Python payload")
    manifest = _load_manifest(manifest_file)
    manifest["_manifest_path"] = manifest_file.relative_to(root).as_posix()

    aggregated: dict[tuple[str, str], dict[str, Any]] = {}
    for metadata_path, info_root, legacy_file in _metadata_candidates(root):
        item = _read_distribution(metadata_path, info_root, root, legacy_file=legacy_file)
        key = (item["key"], item["version"])
        existing = aggregated.get(key)
        if existing is None:
            aggregated[key] = item
            continue
        # Multiple metadata locations for identical name/version are retained
        # as evidence; conflicting license/source metadata is surfaced rather
        # than resolved by choosing one location.
        existing["evidence"] = tuple(sorted(set(existing["evidence"]) | set(item["evidence"]), key=str.casefold))
        existing["license_files"] = tuple(sorted(set(existing["license_files"]) | set(item["license_files"]), key=str.casefold))
        if existing["license_expression"] != item["license_expression"]:
            existing["license_expression"] = None
            existing["license_status"] = "needs-review"
        elif item["license_status"] == "needs-review":
            existing["license_status"] = "needs-review"
        if existing["source_url"] != item["source_url"]:
            existing["source_url"] = None

    records: list[ComponentRecord] = [_discover_runtime(root, manifest)]
    for key in sorted(aggregated):
        item = aggregated[key]
        records.append(ComponentRecord.create(
            name=item["name"],
            version=item["version"],
            component_type="python-distribution",
            module=MODULE,
            source=Source(type="direct-url" if item["source_url"] else None, url=item["source_url"]),
            discovery=Discovery(
                method="python-dist-info-metadata+staged-payload",
                confidence="verified",
                evidence=item["evidence"],
            ),
            license=License(
                status=item["license_status"],
                expression=item["license_expression"],
                files=item["license_files"],
            ),
            review_required=True,
        ))
    return records
