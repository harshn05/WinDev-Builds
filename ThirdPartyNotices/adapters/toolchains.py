"""WinDev-ToolChains adapter for staged MinGW, MSVC and optional LLVM.

The staged payload and Build-Manifest.json are the evidence sources. The
informational MSVC license notice is deliberately not treated as acceptance
or as proof that any Microsoft terms have been accepted.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from engine.license_discovery import discover_legal_files
from engine.models import ComponentRecord, Discovery, License, Source, normalize_relative_path

MODULE = "WinDev-ToolChains"


def _load_manifest(path: Path) -> dict[str, Any]:
    with Path(path).open("r", encoding="utf-8") as stream:
        data = json.load(stream)
    if not isinstance(data, dict):
        raise ValueError("Build-Manifest.json must contain a JSON object")
    if data.get("module") != MODULE:
        raise ValueError(f"expected {MODULE} manifest, got {data.get('module')!r}")
    if data.get("build_status") != "completed":
        raise ValueError("ToolChains manifest build_status must be completed")
    if data.get("build_mode") not in {"minimal", "full"}:
        raise ValueError("ToolChains manifest build_mode must be minimal or full")
    sources = data.get("sources")
    if not isinstance(sources, dict):
        raise ValueError("ToolChains manifest must contain sources object")
    for key in ("mingw", "msvc"):
        if not isinstance(sources.get(key), dict):
            raise ValueError(f"ToolChains manifest is missing sources.{key}")
    if data["build_mode"] == "full" and not isinstance(sources.get("llvm"), dict):
        raise ValueError("Full ToolChains manifest is missing sources.llvm")
    if data["build_mode"] == "minimal" and sources.get("llvm") is not None:
        raise ValueError("Minimal ToolChains manifest unexpectedly contains sources.llvm")
    return data


def _safe_file(root: Path, relative: str) -> bool:
    try:
        rel = normalize_relative_path(relative)
        candidate = root.joinpath(*rel.split("/"))
        resolved_root = root.resolve(strict=True)
        resolved = candidate.resolve(strict=True)
        resolved.relative_to(resolved_root)
        return resolved.is_file()
    except (OSError, ValueError):
        return False


def _safe_dir(root: Path, relative: str) -> bool:
    try:
        rel = normalize_relative_path(relative)
        candidate = root.joinpath(*rel.split("/"))
        resolved_root = root.resolve(strict=True)
        resolved = candidate.resolve(strict=True)
        resolved.relative_to(resolved_root)
        return resolved.is_dir()
    except (OSError, ValueError):
        return False


def _root_legal_files(module_root: Path, component_root: str,
                      legal: list[tuple[Path, str]]) -> tuple[str, ...]:
    prefix = component_root.rstrip("/").casefold() + "/"
    return tuple(sorted(
        (
            path.relative_to(module_root).as_posix()
            for path, _kind in legal
            if path.relative_to(module_root).as_posix().casefold().startswith(prefix)
        ),
        key=str.casefold,
    ))


def _record(name: str, version: str | None, component_type: str,
            root: Path, root_evidence: str, source_data: dict[str, Any],
            legal_files: tuple[str, ...], method: str) -> ComponentRecord:
    release_url = source_data.get("release_url")
    asset_url = source_data.get("asset_url")
    url = release_url if isinstance(release_url, str) and release_url else (
        asset_url if isinstance(asset_url, str) and asset_url else None
    )
    evidence = [root_evidence]
    # Manifest itself supplies identity/version/release source evidence.
    evidence.append("Build-Manifest.json")
    return ComponentRecord.create(
        name=name,
        version=version,
        component_type=component_type,
        module=MODULE,
        source=Source(type="upstream-release" if url else None, url=url),
        discovery=Discovery(
            method=method,
            confidence="verified",
            evidence=tuple(sorted(set(evidence), key=str.casefold)),
        ),
        license=License(
            status="needs-review" if legal_files else "unknown",
            expression=None,
            files=legal_files,
        ),
        review_required=True,
    )


def discover(module_root: Path, manifest_path: Path,
             build_context: dict[str, Any] | None = None) -> list[ComponentRecord]:
    """Discover toolchain components actually present in the staged payload.

    MinGW and MSVC are required in both build modes. LLVM/Clang is required
    only for Full mode. Versions and source URLs come from the manifest;
    component presence is independently verified in the payload.

    Legal files are associated only when located inside that component's
    own staged root. The module-level informational MSVC notice is kept as
    module evidence but is not assigned as an MSVC acceptance record.
    """
    root = Path(module_root).resolve(strict=True)
    if not root.is_dir():
        raise NotADirectoryError(root)
    manifest_file = Path(manifest_path).resolve(strict=True)
    try:
        manifest_file.relative_to(root)
    except ValueError as exc:
        raise ValueError("Build-Manifest.json must be inside the staged ToolChains payload") from exc
    manifest = _load_manifest(manifest_file)
    sources = manifest["sources"]
    mode = manifest["build_mode"]
    legal = discover_legal_files(root)

    expected = [
        ("mingw", "MinGW", "mingw64", "mingw"),
        ("msvc", "Microsoft Visual C++ Build Tools", "msvc", "msvc"),
    ]
    if mode == "full":
        expected.append(("llvm", "LLVM/Clang", "clang", "llvm"))

    records: list[ComponentRecord] = []
    for source_key, display_name, payload_root, kind in expected:
        if not _safe_dir(root, payload_root):
            raise FileNotFoundError(
                f"{mode} ToolChains payload is missing required component directory: {payload_root}"
            )
        source_data = sources[source_key]
        version_value = source_data.get("version")
        # MSVC version comes from the validated manifest result, not a guessed
        # version string assembled from directory names.
        if source_key == "msvc":
            versions = source_data.get("msvc_toolset_versions")
            if versions is None:
                versions = manifest.get("validation", {}).get("msvc_toolset_versions")
            if not isinstance(versions, str) or not versions.strip():
                # Build manifests store the selected version in source metadata
                # returned by the upstream portable-msvc runner.
                versions = source_data.get("version")
            version = versions.strip() if isinstance(versions, str) and versions.strip() else None
        else:
            version = version_value.strip() if isinstance(version_value, str) and version_value.strip() else None

        # Require an identifying payload anchor, beyond the directory itself.
        if source_key == "mingw":
            anchors = ("bin/gcc.exe", "bin/g++.exe", "version_info.txt")
        elif source_key == "msvc":
            anchors = ("setup_x64.bat", "VC/Tools/MSVC")
        else:
            anchors = ("bin/clang.exe", "bin/clang-cl.exe")
        anchor_ok = any(
            _safe_file(root, f"{payload_root}/{item}") or _safe_dir(root, f"{payload_root}/{item}")
            for item in anchors
        )
        if not anchor_ok:
            raise FileNotFoundError(
                f"{display_name} payload directory exists but no expected component files were found"
            )

        associated = _root_legal_files(root, payload_root, legal)
        records.append(_record(
            display_name,
            version,
            "compiler-toolchain",
            root,
            payload_root,
            source_data,
            associated,
            "toolchains-manifest+staged-payload",
        ))

    # This file is a user-facing informational notice. Do not claim acceptance.
    notice = "accept_license_for_msvc.txt"
    if _safe_file(root, notice):
        # Keep it as evidence on the MSVC component only as an informational
        # notice reference; do not put it in license.files or infer acceptance.
        updated: list[ComponentRecord] = []
        for record in records:
            if record.name == "Microsoft Visual C++ Build Tools":
                updated.append(ComponentRecord(
                    component_id=record.component_id,
                    name=record.name,
                    version=record.version,
                    component_type=record.component_type,
                    module=record.module,
                    source=record.source,
                    discovery=Discovery(
                        method=record.discovery.method,
                        confidence=record.discovery.confidence,
                        evidence=tuple(sorted(set(record.discovery.evidence) | {notice}, key=str.casefold)),
                    ),
                    license=record.license,
                    notices=(notice,),
                    review_required=True,
                ))
            else:
                updated.append(record)
        records = updated

    return records
