from __future__ import annotations

import hashlib
import json
import shutil
import urllib.request
from pathlib import Path

from .release import ReleaseAsset


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def download_asset(asset: ReleaseAsset, cache_dir: Path, logger) -> tuple[Path, str, str]:
    cache_dir.mkdir(parents=True, exist_ok=True)
    destination = cache_dir / asset.asset_name
    metadata_path = destination.with_name(destination.name + ".cache.json")

    if destination.is_file() and destination.stat().st_size > 0:
        actual = sha256_file(destination)
        if actual == asset.sha256:
            logger.info("Cache hit: %s (SHA-256 verified)", asset.asset_name)
            return destination, actual, "Cached"
        logger.warning("Cached archive hash changed or is invalid; downloading again: %s", destination)
        destination.unlink(missing_ok=True)
        metadata_path.unlink(missing_ok=True)

    temporary = destination.with_name(destination.name + ".part")
    temporary.unlink(missing_ok=True)
    request = urllib.request.Request(
        asset.asset_url,
        headers={"User-Agent": "WinDev-ToolChains-Builder/1.0", "Accept": "application/octet-stream"},
    )
    logger.info("Downloading %s (%.1f MB)", asset.asset_name, asset.size / (1024 * 1024))
    total = 0
    try:
        with urllib.request.urlopen(request, timeout=120) as response, temporary.open("wb") as output:
            while True:
                block = response.read(1024 * 1024)
                if not block:
                    break
                output.write(block)
                total += len(block)
        if total == 0:
            raise RuntimeError(f"Downloaded empty asset: {asset.asset_url}")
        actual = sha256_file(temporary)
        if actual.lower() != asset.sha256.lower():
            raise RuntimeError(
                f"SHA-256 mismatch for {asset.asset_name}: expected {asset.sha256}, got {actual}"
            )
        temporary.replace(destination)
        metadata = {
            "component": asset.component,
            "version": asset.version,
            "tag": asset.tag,
            "asset_name": asset.asset_name,
            "url": asset.asset_url,
            "sha256": actual,
            "size": destination.stat().st_size,
        }
        metadata_tmp = metadata_path.with_suffix(metadata_path.suffix + ".tmp")
        metadata_tmp.write_text(json.dumps(metadata, indent=2) + "\n", encoding="utf-8")
        metadata_tmp.replace(metadata_path)
        logger.info("Download verified: %s", asset.asset_name)
        return destination, actual, "Downloaded"
    except Exception:
        temporary.unlink(missing_ok=True)
        raise


def download_script(url: str, destination: Path, logger) -> tuple[Path, str]:
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_name(destination.name + ".part")
    temporary.unlink(missing_ok=True)
    request = urllib.request.Request(
        url,
        headers={"User-Agent": "WinDev-ToolChains-Builder/1.0", "Accept": "text/plain"},
    )
    logger.info("Fetching upstream portable MSVC bootstrap script")
    try:
        with urllib.request.urlopen(request, timeout=60) as response, temporary.open("wb") as output:
            shutil.copyfileobj(response, output)
        content = temporary.read_text(encoding="utf-8", errors="replace")
        # Fail closed if upstream changes/removes the interactive consent
        # mechanism. The builder must not silently accept Microsoft's terms.
        if "--accept-license" not in content or "input(" not in content:
            raise RuntimeError(
                "The upstream portable-msvc.py no longer contains the expected interactive "
                "license prompt. Review the upstream change before proceeding."
            )
        if "Do you accept Visual Studio license" not in content:
            raise RuntimeError("Could not verify the upstream Visual Studio license prompt")
        digest = sha256_file(temporary)
        temporary.replace(destination)
        logger.info("Portable MSVC bootstrap cached (SHA-256 %s)", digest)
        return destination, digest
    except Exception:
        temporary.unlink(missing_ok=True)
        raise
