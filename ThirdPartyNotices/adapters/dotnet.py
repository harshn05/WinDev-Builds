"""WinDev-DotNet adapter for the staged .NET SDK and portable NuGet cache.

The SDK manifest and PackageInventory.json are separate evidence sources and
are validated independently. Minimal mode intentionally has no NuGet payload.
Full mode inventories only package folders actually listed and present in the
staged portable cache. License metadata is retained as a review signal, never
as an automatic legal conclusion.
"""
from __future__ import annotations

import json
from pathlib import Path
import re
import xml.etree.ElementTree as ET
from typing import Any

from engine.license_discovery import discover_legal_files
from engine.models import ComponentRecord, Discovery, License, Source, normalize_relative_path

MODULE = "WinDev-DotNet"


def _read_json(path: Path, label: str) -> dict[str, Any]:
    try:
        with path.open("r", encoding="utf-8") as stream:
            data = json.load(stream)
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"could not read {label}: {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError(f"{label} must contain a JSON object")
    return data


def _load_sdk_manifest(path: Path) -> dict[str, Any]:
    data = _read_json(path, "DotNet Build-Manifest.json")
    if data.get("module") != MODULE:
        raise ValueError(f"expected {MODULE} manifest, got {data.get('module')!r}")
    if data.get("build_status") != "completed":
        raise ValueError("DotNet manifest build_status must be completed")
    if not isinstance(data.get("build_id"), str) or not data["build_id"].strip():
        raise ValueError("DotNet manifest build_id is missing")
    if not isinstance(data.get("sdk"), dict):
        raise ValueError("DotNet manifest must contain sdk metadata")
    if not isinstance(data.get("nuget"), dict):
        raise ValueError("DotNet manifest must contain nuget metadata")
    if not isinstance(data.get("project"), dict):
        raise ValueError("DotNet manifest must contain project metadata")
    if data["nuget"].get("build_mode") not in {"minimal", "full"}:
        raise ValueError("DotNet manifest nuget.build_mode must be minimal or full")
    sdk_version = data["sdk"].get("version")
    if not isinstance(sdk_version, str) or not sdk_version.strip():
        raise ValueError("DotNet manifest sdk.version is missing")
    validation = data.get("validation")
    if not isinstance(validation, dict) or validation.get("status") != "passed":
        raise ValueError("DotNet manifest validation status must be passed")
    return data


def _load_package_inventory(path: Path, *, build_mode: str, sdk_version: str) -> dict[str, Any]:
    data = _read_json(path, "NuGet PackageInventory.json")
    if data.get("schema_version") != 1:
        raise ValueError("unsupported NuGet PackageInventory schema_version")
    if data.get("build_mode") != build_mode:
        raise ValueError("PackageInventory build_mode does not match DotNet manifest")
    if data.get("sdk_version") != sdk_version:
        raise ValueError("PackageInventory sdk_version does not match DotNet manifest")
    for key in ("packages", "sdk_provided_packs"):
        if not isinstance(data.get(key), list):
            raise ValueError(f"PackageInventory {key} must be an array")
    if data.get("package_count") != len(data["packages"]):
        raise ValueError("PackageInventory package_count does not match packages array")
    if build_mode == "minimal" and data["packages"]:
        raise ValueError("Minimal DotNet PackageInventory must not contain NuGet packages")
    return data


def _is_within(path: Path, root: Path) -> bool:
    try:
        path.resolve(strict=True).relative_to(root.resolve(strict=True))
        return True
    except (OSError, ValueError):
        return False


def _safe_existing_path(root: Path, relative: str, *, directory: bool | None = None) -> Path:
    normalized = normalize_relative_path(relative)
    candidate = root.joinpath(*normalized.split("/"))
    try:
        resolved_root = root.resolve(strict=True)
        resolved = candidate.resolve(strict=True)
        resolved.relative_to(resolved_root)
    except (OSError, ValueError) as exc:
        raise FileNotFoundError(f"staged DotNet path is missing or escapes payload: {relative}") from exc
    if directory is True and not resolved.is_dir():
        raise FileNotFoundError(f"expected staged directory: {relative}")
    if directory is False and not resolved.is_file():
        raise FileNotFoundError(f"expected staged file: {relative}")
    return resolved


def _case_insensitive_child(parent: Path, name: str) -> Path | None:
    if not parent.is_dir():
        return None
    matches = [p for p in parent.iterdir() if p.name.casefold() == name.casefold()]
    if len(matches) > 1:
        raise ValueError(f"ambiguous case-insensitive path {name!r} under {parent}")
    return matches[0] if matches else None


def _validate_package_row(item: Any, label: str) -> tuple[str, str]:
    if not isinstance(item, dict):
        raise ValueError(f"{label} entries must be objects")
    package_id = item.get("id")
    version = item.get("version")
    if not isinstance(package_id, str) or not package_id.strip():
        raise ValueError(f"{label} entry is missing id")
    if not isinstance(version, str) or not version.strip():
        raise ValueError(f"{label} entry is missing version")
    return package_id.strip(), version.strip()


def _parse_nuspec(path: Path, expected_id: str, expected_version: str) -> tuple[str | None, str | None]:
    """Return (expression, declared license-file path) from exact nuspec metadata."""
    try:
        root = ET.parse(path).getroot()
    except (ET.ParseError, OSError) as exc:
        raise ValueError(f"invalid NuGet nuspec {path}: {exc}") from exc

    def child_text(parent: ET.Element, local_name: str) -> str | None:
        for child in parent:
            if child.tag.rsplit("}", 1)[-1].casefold() == local_name.casefold():
                return (child.text or "").strip() or None
        return None

    metadata = next((node for node in root.iter() if node.tag.rsplit("}", 1)[-1].casefold() == "metadata"), None)
    if metadata is None:
        raise ValueError(f"NuGet nuspec has no metadata element: {path}")
    actual_id = child_text(metadata, "id")
    actual_version = child_text(metadata, "version")
    if not actual_id or actual_id.casefold() != expected_id.casefold():
        raise ValueError(f"NuGet nuspec id does not match inventory for {expected_id}: {path}")
    if not actual_version or actual_version.casefold() != expected_version.casefold():
        raise ValueError(f"NuGet nuspec version does not match inventory for {expected_id}: {path}")

    license_node = next((node for node in metadata if node.tag.rsplit("}", 1)[-1].casefold() == "license"), None)
    if license_node is None:
        # Older packages may use a free-form <licenseUrl>; it is not an SPDX expression.
        return None, None
    license_type = (license_node.attrib.get("type") or "").strip().casefold()
    value = (license_node.text or "").strip()
    if license_type == "expression":
        return (value or None), None
    if license_type == "file":
        return None, value or None
    return None, None


def _package_legal_paths(package_root: Path, module_root: Path, legal_files: list[tuple[Path, str]]) -> tuple[str, ...]:
    prefix = package_root.resolve(strict=True)
    results = []
    for path, _kind in legal_files:
        try:
            rel_inside = path.resolve(strict=True).relative_to(prefix)
        except ValueError:
            continue
        results.append(normalize_relative_path(path.relative_to(module_root).as_posix()))
    return tuple(sorted(set(results), key=str.casefold))


def _component(
    *, name: str, version: str | None, component_type: str,
    module_root: Path, source_url: str | None, method: str,
    evidence: tuple[str, ...], license_files: tuple[str, ...] = (),
    license_expression: str | None = None, notices: tuple[str, ...] = (),
    source_type: str = "official-dotnet-sdk",
) -> ComponentRecord:
    needs_review = bool(license_files or license_expression)
    return ComponentRecord.create(
        name=name,
        version=version,
        component_type=component_type,
        module=MODULE,
        source=Source(type=source_type if source_url else None, url=source_url),
        discovery=Discovery(method=method, confidence="verified", evidence=tuple(sorted(set(evidence), key=str.casefold))),
        license=License(
            status="needs-review" if needs_review else "unknown",
            expression=license_expression,
            files=license_files,
        ),
        notices=notices,
        review_required=True,
    )


def discover(
    module_root: Path,
    manifest_path: Path,
    build_context: dict[str, Any] | None = None,
) -> list[ComponentRecord]:
    """Discover the staged .NET SDK, SDK-provided packs and NuGet packages."""
    root = Path(module_root).resolve(strict=True)
    if not root.is_dir():
        raise NotADirectoryError(root)
    manifest_file = Path(manifest_path).resolve(strict=True)
    if not _is_within(manifest_file, root):
        raise ValueError("DotNet Build-Manifest.json must be inside the staged module payload")

    manifest = _load_sdk_manifest(manifest_file)
    sdk = manifest["sdk"]
    nuget = manifest["nuget"]
    mode = nuget["build_mode"]
    sdk_version = sdk["version"].strip()
    inventory_path = _safe_existing_path(root, "NuGet/PackageInventory.json", directory=False)
    inventory = _load_package_inventory(inventory_path, build_mode=mode, sdk_version=sdk_version)

    # Confirm the SDK binary and selected SDK directory exist in this payload.
    _safe_existing_path(root, "dotnet.exe", directory=False)
    sdk_dir = _safe_existing_path(root, f"sdk/{sdk_version}", directory=True)
    _safe_existing_path(root, "LICENSE.txt", directory=False)
    _safe_existing_path(root, "ThirdPartyNotices.txt", directory=False)

    legal_files = discover_legal_files(root)
    all_sdk_legal = tuple(sorted((
        path.relative_to(root).as_posix()
        for path, kind in legal_files
        if path.relative_to(root).as_posix().casefold() in {"license.txt", "thirdpartynotices.txt"}
    ), key=str.casefold))
    license_roots = tuple(p for p in all_sdk_legal if Path(p).name.casefold() == "license.txt")
    notice_roots = tuple(p for p in all_sdk_legal if Path(p).name.casefold() == "thirdpartynotices.txt")
    sdk_record = _component(
        name="Microsoft .NET SDK",
        version=sdk_version,
        component_type="dotnet-sdk",
        module_root=root,
        source_url=sdk.get("archive_url") if isinstance(sdk.get("archive_url"), str) else None,
        method="dotnet-sdk-manifest+staged-payload",
        evidence=("dotnet.exe", f"sdk/{sdk_version}", "Build-Manifest.json", "NuGet/PackageInventory.json"),
        license_files=license_roots,
        notices=notice_roots,
    )
    records: list[ComponentRecord] = [sdk_record]

    # Model installed shared frameworks separately when they are present.
    shared_root = root / "shared"
    if shared_root.is_dir():
        for framework_dir in sorted((p for p in shared_root.iterdir() if p.is_dir() and not p.is_symlink()), key=lambda p: p.name.casefold()):
            for version_dir in sorted((p for p in framework_dir.iterdir() if p.is_dir() and not p.is_symlink() and _is_within(p, root)), key=lambda p: p.name.casefold()):
                rel = normalize_relative_path(version_dir.relative_to(root).as_posix())
                framework_legal = _package_legal_paths(version_dir, root, legal_files)
                records.append(_component(
                    name=f"{framework_dir.name} shared framework",
                    version=version_dir.name,
                    component_type="dotnet-shared-framework",
                    module_root=root,
                    source_url=sdk.get("archive_url"),
                    method="dotnet-sdk-shared-framework+staged-payload",
                    evidence=(rel, f"shared/{framework_dir.name}"),
                    license_files=framework_legal,
                ))

    # SDK-provided packs are not NuGet package-cache folders. The inventory
    # records their identity; the staged packs tree verifies their presence.
    seen_pack_keys: set[tuple[str, str]] = set()
    for item in inventory["sdk_provided_packs"]:
        package_id, version = _validate_package_row(item, "sdk_provided_packs")
        key = (package_id.casefold(), version.casefold())
        if key in seen_pack_keys:
            raise ValueError(f"duplicate SDK-provided pack in PackageInventory: {package_id}/{version}")
        seen_pack_keys.add(key)
        pack_root = _case_insensitive_child(root / "packs", package_id)
        pack_dir = _case_insensitive_child(pack_root, version) if pack_root else None
        if pack_dir is None or not pack_dir.is_dir() or not _is_within(pack_dir, root):
            raise FileNotFoundError(f"SDK-provided pack is missing from staged payload: packs/{package_id}/{version}")
        rel = normalize_relative_path(pack_dir.relative_to(root).as_posix())
        pack_legal = _package_legal_paths(pack_dir, root, legal_files)
        records.append(_component(
            name=f"{package_id} (SDK-provided pack)",
            version=version,
            component_type="dotnet-sdk-pack",
            module_root=root,
            source_url=sdk.get("archive_url"),
            method="dotnet-package-inventory+staged-sdk-pack",
            evidence=(rel, "NuGet/PackageInventory.json"),
            license_files=pack_legal,
        ))

    # NuGet package folders are copied into the module only for Full builds.
    package_keys: set[tuple[str, str]] = set()
    for item in inventory["packages"]:
        package_id, version = _validate_package_row(item, "packages")
        key = (package_id.casefold(), version.casefold())
        if key in package_keys:
            raise ValueError(f"duplicate NuGet package in PackageInventory: {package_id}/{version}")
        package_keys.add(key)
        id_dir = _case_insensitive_child(root / "NuGet" / "Packages", package_id)
        package_root = _case_insensitive_child(id_dir, version) if id_dir else None
        if package_root is None or not package_root.is_dir() or not _is_within(package_root, root):
            raise FileNotFoundError(f"NuGet package folder is missing: NuGet/Packages/{package_id}/{version}")
        nuspecs = [p for p in package_root.iterdir() if p.is_file() and not p.is_symlink() and p.suffix.casefold() == ".nuspec" and _is_within(p, package_root)]
        nupkgs = [p for p in package_root.iterdir() if p.is_file() and not p.is_symlink() and p.suffix.casefold() == ".nupkg" and _is_within(p, package_root)]
        if len(nupkgs) != 1:
            raise ValueError(f"expected exactly one .nupkg in NuGet package {package_id}/{version}, found {len(nupkgs)}")
        if len(nuspecs) != 1:
            raise ValueError(f"expected exactly one .nuspec in NuGet package {package_id}/{version}, found {len(nuspecs)}")
        expression, declared_file = _parse_nuspec(nuspecs[0], package_id, version)
        package_legal = set(_package_legal_paths(package_root, root, legal_files))
        if declared_file:
            try:
                declared_relative = normalize_relative_path(declared_file.replace("\\", "/"))
            except ValueError as exc:
                raise ValueError(f"unsafe NuGet license file path in {package_id}/{version}: {declared_file!r}") from exc
            declared_path = Path(*declared_relative.split("/"))
            license_file = package_root.joinpath(*declared_path.parts)
            if not license_file.is_file() or license_file.is_symlink() or not _is_within(license_file, package_root):
                raise FileNotFoundError(f"NuGet declared license file is missing for {package_id}/{version}: {declared_file}")
            package_legal.add(normalize_relative_path(license_file.relative_to(root).as_posix()))
        evidence = (
            normalize_relative_path(package_root.relative_to(root).as_posix()),
            normalize_relative_path(nuspecs[0].relative_to(root).as_posix()),
            "NuGet/PackageInventory.json",
        )
        records.append(_component(
            name=package_id,
            version=version,
            component_type="nuget-package",
            module_root=root,
            source_url=nuget.get("source") if isinstance(nuget.get("source"), str) else None,
            method="nuget-package-inventory+nuspec+staged-payload",
            evidence=evidence,
            license_files=tuple(sorted(package_legal, key=str.casefold)),
            license_expression=expression,
            source_type="nuget-feed",
        ))

    return records
