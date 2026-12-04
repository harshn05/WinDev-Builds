from __future__ import annotations

import hashlib
import os
import stat
import json
import re
import shutil
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

EXTENSIONS_LIST_URL = (
    "https://raw.githubusercontent.com/harshn05/my_vscode_extensions_list/main/extensions.txt"
)
MARKETPLACE_QUERY_URL = (
    "https://marketplace.visualstudio.com/_apis/public/gallery/extensionquery"
)
API_VERSION = "7.1-preview.1"
USER_AGENT = "WinDev-Base-Builder/0.2"

# Explicitly excluded: incompatible with the current portable VS Code build.
EXCLUDED_EXTENSION_IDS = {"hilleer.yaml-plus-json"}


def _request(url: str, data: bytes | None = None, content_type: str | None = None) -> bytes:
    headers = {"User-Agent": USER_AGENT, "Accept": "application/json"}
    if data is not None:
        headers["Content-Type"] = content_type or "application/json"
    req = urllib.request.Request(url, data=data, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=90) as response:
            return response.read()
    except urllib.error.HTTPError as exc:
        detail = exc.read(500).decode("utf-8", "replace")
        raise RuntimeError(f"HTTP {exc.code} for {url}: {detail}") from exc


def read_extension_ids(path: Path | None = None) -> list[str]:
    raw = path.read_text(encoding="utf-8-sig") if path and path.is_file() else (
        _request(EXTENSIONS_LIST_URL).decode("utf-8-sig")
    )
    ids: list[str] = []
    for line in raw.splitlines():
        value = line.strip()
        if not value or value.startswith("#"):
            continue
        if not re.fullmatch(r"[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+", value):
            raise RuntimeError(f"Invalid VS Code extension identifier: {value!r}")
        if value.lower() in EXCLUDED_EXTENSION_IDS:
            continue
        if value.lower() not in {item.lower() for item in ids}:
            ids.append(value)
    if not ids:
        raise RuntimeError("The VS Code extension list is empty.")
    return ids


def _marketplace_extension_uncached(extension_id: str) -> dict[str, Any]:
    publisher, name = extension_id.split(".",  1)
    payload = {
        "filters": [{
            "criteria": [
                # FilterType 8 selects the VS Code target platform.
                {"filterType": 8, "value": "Microsoft.VisualStudio.Code"},
                # FilterType 7 requires the full publisher.extension identifier.
                {"filterType": 7, "value": extension_id},
            ],
            "pageNumber": 1,
            "pageSize": 1,
            "sortBy": 0,
            "sortOrder": 0,
        }],
        "assetTypes": [],
        "flags": 55,
    }
    url = f"{MARKETPLACE_QUERY_URL}?api-version={API_VERSION}"
    data = json.dumps(payload).encode("utf-8")
    response = json.loads(_request(url, data, "application/json"))
    extensions = response.get("results", [{}])[0].get("extensions", [])
    if not extensions:
        raise RuntimeError(f"Extension not found in Marketplace: {extension_id}")
    extension = extensions[0]
    versions = extension.get("versions", [])
    if not versions:
        raise RuntimeError(f"No published versions found for {extension_id}")

    # Prefer Windows x64, then universal, then platform-neutral VSIX.
    def rank(version: dict[str, Any]) -> tuple[int, str]:
        platform = (version.get("targetPlatform") or "universal").lower()
        score = {"win32-x64": 0, "universal": 1, "undefined": 2}.get(platform, 9)
        return score, version.get("lastUpdated", "")

    compatible = [v for v in versions if rank(v)[0] < 9]
    if not compatible:
        compatible = versions
    version = sorted(compatible, key=rank)[-1]
    # rank sorts by compatibility first; choose latest within preferred platform.
    preferred_rank = min(rank(v)[0] for v in compatible)
    version = max(
        (v for v in compatible if rank(v)[0] == preferred_rank),
        key=lambda v: v.get("lastUpdated", ""),
    )
    files = version.get("files", [])
    package_file = next(
        (f for f in files if f.get("assetType") == "Microsoft.VisualStudio.Services.VSIXPackage"),
        None,
    )
    if not package_file or not package_file.get("source"):
        raise RuntimeError(f"Marketplace did not provide a VSIX URL for {extension_id}")
    return {
        "id": extension_id,
        "version": version.get("version", "unknown"),
        "targetPlatform": version.get("targetPlatform", "universal"),
        "downloadUrl": package_file["source"],
        "displayName": extension.get("displayName", extension_id),
        "publisher": publisher,
        "extensionName": name,
    }


def _write_json_atomic(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    temporary.replace(path)


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _marketplace_extension(extension_id: str, cache_dir: Path | None = None) -> dict[str, Any]:
    """Resolve Marketplace metadata with a short-lived persistent cache.

    Calls without an explicit cache directory retain the original uncached
    behaviour for existing callers and tests.
    """
    if cache_dir is None:
        return _marketplace_extension_uncached(extension_id)
    metadata_path = cache_dir / "Marketplace" / f"{extension_id.lower()}.json"
    ttl = max(0, int(os.environ.get("WINDEV_VSCODE_METADATA_CACHE_TTL", 6 * 60 * 60)))
    if metadata_path.is_file():
        try:
            cached = json.loads(metadata_path.read_text(encoding="utf-8"))
            if (
                cached.get("id", "").lower() == extension_id.lower()
                and time.time() - float(cached.get("checked_at", 0)) <= ttl
                and isinstance(cached.get("item"), dict)
            ):
                return cached["item"]
        except (OSError, ValueError, TypeError):
            pass
    item = _marketplace_extension_uncached(extension_id)
    _write_json_atomic(metadata_path, {
        "id": extension_id, "checked_at": time.time(), "item": item,
    })
    return item


def _cached_vsix(item: dict[str, Any], cache_dir: Path) -> tuple[Path, str, bool]:
    """Return a verified immutable VSIX cache entry, downloading on a miss."""
    extension_id = str(item["id"]).lower()
    version = str(item["version"])
    platform = str(item.get("targetPlatform") or "universal").lower()
    safe_version = re.sub(r"[^A-Za-z0-9_.-]+", "_", version)
    destination = cache_dir / "VSIX" / f"{extension_id}-{safe_version}-{platform}.vsix"
    metadata_path = destination.with_suffix(".json")
    destination.parent.mkdir(parents=True, exist_ok=True)

    if destination.is_file() and metadata_path.is_file():
        try:
            metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
            digest = str(metadata.get("sha256", ""))
            if (
                metadata.get("id", "").lower() == extension_id
                and str(metadata.get("version")) == version
                and str(metadata.get("platform", "")).lower() == platform
                and destination.stat().st_size > 0
                and metadata.get("size") == destination.stat().st_size
                and digest
                and _sha256_file(destination) == digest
            ):
                return destination, digest, True
        except (OSError, ValueError, TypeError):
            pass

    temporary = destination.with_suffix(destination.suffix + ".part")
    temporary.unlink(missing_ok=True)
    request = urllib.request.Request(
        item["downloadUrl"],
        headers={"User-Agent": USER_AGENT, "Accept": "*/*"},
    )
    try:
        with urllib.request.urlopen(request, timeout=120) as response, temporary.open("wb") as stream:
            shutil.copyfileobj(response, stream)
        if not temporary.is_file() or temporary.stat().st_size == 0:
            raise RuntimeError("Downloaded VSIX is empty")
        digest = _sha256_file(temporary)
        size = temporary.stat().st_size
        temporary.replace(destination)
        _write_json_atomic(metadata_path, {
            "id": extension_id,
            "version": version,
            "platform": platform,
            "size": size,
            "sha256": digest,
        })
        return destination, digest, False
    except Exception:
        temporary.unlink(missing_ok=True)
        raise



def _extract_vsix(vsix_path: Path, destination: Path) -> None:
    """Extract the VSIX extension payload to VS Code's installed-folder layout."""
    import zipfile

    temporary = destination.with_name(destination.name + ".extracting")
    if temporary.exists():
        shutil.rmtree(temporary)
    temporary.mkdir(parents=True, exist_ok=True)
    try:
        with zipfile.ZipFile(vsix_path) as archive:
            names = archive.namelist()
            has_extension_prefix = any(
                name.startswith("extension/") for name in names
            )
            for info in archive.infolist():
                name = info.filename
                if has_extension_prefix:
                    if not name.startswith("extension/"):
                        continue
                    name = name[len("extension/"):]
                if not name:
                    continue
                target = temporary / name
                if info.is_dir():
                    target.mkdir(parents=True, exist_ok=True)
                else:
                    target.parent.mkdir(parents=True, exist_ok=True)
                    with archive.open(info) as source, target.open("wb") as output:
                        shutil.copyfileobj(source, output)
        manifest = temporary / "package.json"
        if not manifest.is_file():
            raise RuntimeError("VSIX payload has no extension/package.json")
        data = json.loads(manifest.read_text(encoding="utf-8"))
        if not data.get("publisher") or not data.get("name") or not data.get("version"):
            raise RuntimeError("VSIX package.json is missing publisher/name/version")
        if destination.exists():
            shutil.rmtree(destination)
        temporary.replace(destination)
    except Exception:
        shutil.rmtree(temporary, ignore_errors=True)
        raise


def freeze_extensions(
    output_dir: Path,
    list_path: Path | None = None,
    cache_dir: Path | None = None,
) -> dict[str, Any]:
    output_dir.mkdir(parents=True, exist_ok=True)
    cache_dir = cache_dir or (output_dir.parent.parent.parent.parent / "Build-Output" / "Cache" / "VSCode")
    cache_dir.mkdir(parents=True, exist_ok=True)
    ids = read_extension_ids(list_path)
    staging = output_dir / ".vsix-staging"
    staging.mkdir(parents=True, exist_ok=True)
    lock: dict[str, Any] = {
        "schemaVersion": 2,
        "source": EXTENSIONS_LIST_URL,
        "target": "win32-x64",
        "extensions": [],
        "failures": [],
    }

    for index, extension_id in enumerate(ids, 1):
        print(f"[{index}/{len(ids)}] Resolving {extension_id}")
        try:
            item = _marketplace_extension(extension_id, cache_dir)
            cached_vsix, digest, cache_hit = _cached_vsix(item, cache_dir)
            filename = cached_vsix.name
            vsix_path = staging / filename
            shutil.copy2(cached_vsix, vsix_path)
            print(f"    VSIX {'cache hit' if cache_hit else 'downloaded'}: {item['version']} ({item['targetPlatform']})")

            installed_folder = f"{extension_id.lower()}-{item['version']}"
            installed_path = output_dir / installed_folder
            _extract_vsix(vsix_path, installed_path)
            manifest = json.loads((installed_path / "package.json").read_text(encoding="utf-8"))
            actual_id = f"{manifest.get('publisher', '')}.{manifest.get('name', '')}".lower()
            if actual_id != extension_id.lower():
                raise RuntimeError(
                    f"Extracted extension identity mismatch: expected {extension_id}, found {actual_id}"
                )
            if str(manifest.get("version", "")) != str(item["version"]):
                raise RuntimeError(
                    f"Extracted version mismatch: expected {item['version']}, found {manifest.get('version')}"
                )

            item.update({
                "file": filename,
                "installedFolder": installed_folder,
                "size": vsix_path.stat().st_size,
                "sha256": digest,
            })
            lock["extensions"].append(item)
            print(f"    Extracted {installed_folder}")
        except Exception as exc:
            lock["failures"].append({"id": extension_id, "error": str(exc)})
            print(f"    ERROR: {exc}")

    (output_dir / "extensions.txt").write_text(
        "\n".join(ids) + "\n", encoding="utf-8"
    )
    lock_path = output_dir / "extensions.lock.json"
    lock_path.write_text(json.dumps(lock, indent=2) + "\n", encoding="utf-8")
    print(
        f"Freeze complete: {len(lock['extensions'])}/{len(ids)} extracted; "
        f"{len(lock['failures'])} failed."
    )
    if lock["failures"]:
        raise RuntimeError(
            f"{len(lock['failures'])} extension(s) failed. Existing VSIX staging "
            f"has been retained at {staging}; see {lock_path}"
        )

    # Only after all extensions have been extracted and verified do we remove
    # installer packages and stale versions.
    shutil.rmtree(staging, ignore_errors=True)
    keep_dirs = {item["installedFolder"].lower() for item in lock["extensions"]}
    for child in output_dir.iterdir():
        if child.is_dir() and child.name.lower() not in keep_dirs:
            shutil.rmtree(child, ignore_errors=True)
        elif child.is_file() and child.suffix.lower() == ".vsix":
            child.unlink()
    return lock


def _remove_all_vsix_files(root: Path) -> list[Path]:
    """Delete VSIX installers case-insensitively, including nested/hidden paths."""
    remaining: list[Path] = []
    if not root.exists():
        return remaining

    for current, directories, files in os.walk(root, topdown=False):
        current_path = Path(current)
        for filename in files:
            candidate = current_path / filename
            if candidate.suffix.lower() != ".vsix":
                continue
            try:
                candidate.chmod(stat.S_IWRITE | stat.S_IREAD)
            except OSError:
                pass
            try:
                candidate.unlink()
            except OSError:
                remaining.append(candidate)

    # A final independent scan is the postcondition check.
    for current, _directories, files in os.walk(root):
        for filename in files:
            if Path(filename).suffix.lower() == ".vsix":
                candidate = Path(current) / filename
                if candidate not in remaining:
                    remaining.append(candidate)
    return remaining


def _remove_empty_portable_data_dir(vscode_dir: Path) -> bool:
    """Remove data/ when it contains no files, including nested empty folders."""
    data_dir = vscode_dir / "data"
    if not data_dir.exists() and not data_dir.is_symlink():
        return True

    # Do not recurse through junctions/symlinks. A linked data path may belong
    # to the user's portable runtime and must not be removed or traversed.
    if data_dir.is_symlink():
        return False

    try:
        for current, directories, files in os.walk(data_dir, topdown=False):
            current_path = Path(current)
            if files:
                return False
            for directory in directories:
                child = current_path / directory
                if child.is_symlink():
                    return False
                try:
                    child.rmdir()
                except OSError:
                    return False
            try:
                current_path.rmdir()
            except OSError:
                return False
        return not data_dir.exists()
    except OSError:
        return False


def cleanup_vscode_build_artifacts(vscode_dir: Path, frozen_dir: Path) -> None:
    """Final build postcondition: no VSIX installers or empty vscode/data tree."""
    remaining = _remove_all_vsix_files(frozen_dir)
    if remaining:
        raise RuntimeError(
            "VSIX cleanup postcondition failed: "
            + ", ".join(str(path) for path in remaining)
        )

    data_dir = vscode_dir / "data"
    removed = _remove_empty_portable_data_dir(vscode_dir)
    if data_dir.exists() and not removed:
        # Keep non-empty data to avoid deleting real user content.
        try:
            has_files = any(path.is_file() for path in data_dir.rglob("*"))
        except OSError:
            has_files = True
        if not has_files:
            raise RuntimeError(
                f"Could not remove empty VS Code data directory: {data_dir}"
            )


def install_frozen_extensions(vscode_dir: Path, frozen_dir: Path) -> int:
    """Migrate and validate frozen extensions; leave only unpacked extensions."""
    lock_path = frozen_dir / "extensions.lock.json"
    if not lock_path.is_file():
        print(f"[WinDev] No frozen VS Code lock file found: {lock_path}")
        print("[WinDev] Run: Build.cmd freeze-vscode")
        return 0

    lock = json.loads(lock_path.read_text(encoding="utf-8"))
    excluded = {item.lower() for item in EXCLUDED_EXTENSION_IDS}
    entries = lock.get("extensions", [])
    removed_entries = [
        item for item in entries if str(item.get("id", "")).lower() in excluded
    ]
    entries = [
        item for item in entries if str(item.get("id", "")).lower() not in excluded
    ]
    failures = [
        item for item in lock.get("failures", [])
        if str(item.get("id", "")).lower() not in excluded
    ]
    lock["extensions"] = entries
    lock["failures"] = failures

    if failures:
        raise RuntimeError(
            f"Frozen extension set is incomplete ({len(failures)} failures). "
            "Run Build.cmd freeze-vscode again after resolving them."
        )
    if not entries:
        raise RuntimeError("VS Code extension lock file contains no supported extensions.")

    frozen_dir.mkdir(parents=True, exist_ok=True)
    migrated = 0
    problems = []

    for entry in entries:
        extension_id = entry["id"]
        version = str(entry["version"])
        folder_name = entry.get("installedFolder") or f"{extension_id.lower()}-{version}"
        extension_dir = frozen_dir / folder_name
        manifest_path = extension_dir / "package.json"

        if not manifest_path.is_file():
            package_name = entry.get("file") or f"{extension_id.lower()}-{version}.vsix"
            candidates = [
                frozen_dir / package_name,
                frozen_dir / ".vsix-staging" / package_name,
            ]
            vsix_path = next((candidate for candidate in candidates if candidate.is_file()), None)
            if vsix_path is None:
                problems.append(f"{extension_id}: missing both {folder_name}/package.json and {package_name}")
                continue
            expected_hash = entry.get("sha256")
            if expected_hash:
                actual_hash = hashlib.sha256(vsix_path.read_bytes()).hexdigest()
                if actual_hash.lower() != expected_hash.lower():
                    problems.append(f"{extension_id}: SHA-256 mismatch for {package_name}")
                    continue
            try:
                _extract_vsix(vsix_path, extension_dir)
                migrated += 1
            except Exception as exc:
                problems.append(f"{extension_id}: extraction failed: {exc}")
                continue

        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            problems.append(f"{extension_id}: invalid package.json: {exc}")
            continue

        actual_id = f"{manifest.get('publisher', '')}.{manifest.get('name', '')}".lower()
        if actual_id != extension_id.lower():
            problems.append(f"{extension_id}: folder contains {actual_id or 'unknown extension'}")
            continue
        if str(manifest.get("version", "")) != version:
            problems.append(
                f"{extension_id}: expected version {version}, found {manifest.get('version')}"
            )
            continue
        entry["installedFolder"] = folder_name

    if problems:
        raise RuntimeError(
            f"{len(problems)} frozen VS Code extension(s) could not be migrated/verified: "
            + "; ".join(problems)
        )

    # Remove excluded extension folders left by previous freezes.
    for item in removed_entries:
        old_folder = item.get("installedFolder") or (
            f"{item.get('id', '').lower()}-{item.get('version', '')}"
        )
        old_path = frozen_dir / old_folder
        if old_path.is_dir():
            shutil.rmtree(old_path, ignore_errors=True)

    # All supported entries are now verified. Remove VSIX installers wherever
    # they were left by earlier/partial runs, including nested staging folders.
    remaining_vsix = _remove_all_vsix_files(frozen_dir)
    staging = frozen_dir / ".vsix-staging"
    if staging.exists():
        shutil.rmtree(staging, ignore_errors=True)
    if remaining_vsix:
        raise RuntimeError(
            "Could not remove VSIX installer file(s): "
            + ", ".join(str(path) for path in remaining_vsix)
        )

    # Remove obsolete lock metadata for excluded extension and persist filtered list.
    lock["schemaVersion"] = 2
    lock_path.write_text(json.dumps(lock, indent=2) + "\n", encoding="utf-8")
    (frozen_dir / "extensions.txt").write_text(
        "\n".join(item["id"] for item in entries) + "\n",
        encoding="utf-8",
    )

    # Portable mode user-data is managed by the user's root _Tools/code.cmd.
    # Remove an empty legacy data directory, but preserve it if it contains data.
    cleanup_vscode_build_artifacts(vscode_dir, frozen_dir)

    if migrated:
        print(f"[WinDev] Migrated {migrated} VSIX packages into installed extension folders.")
    if removed_entries:
        print("[WinDev] Removed excluded extension(s): " + ", ".join(
            item.get("id", "") for item in removed_entries
        ))
    print(f"[WinDev] Verified all {len(entries)} supported frozen VS Code extensions.")
    print("[WinDev] Removed all VSIX installer files from frozen-extensions.")
    return len(entries)
