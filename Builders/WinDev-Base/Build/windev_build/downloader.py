from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import re
import time
import urllib.error
import urllib.request
from pathlib import Path

from .github import resolve_package
from .models import Package, ResolvedPackage

USER_AGENT = "WinDev-Base-Builder/0.2"


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _remote_fingerprint(url: str) -> dict[str, str]:
    """Read lightweight validators for moving direct-download URLs."""
    request = urllib.request.Request(
        url,
        headers={"User-Agent": USER_AGENT, "Accept": "*/*"},
        method="HEAD",
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return {
                key: str(response.headers.get(header, ""))
                for key, header in (
                    ("etag", "ETag"),
                    ("last_modified", "Last-Modified"),
                    ("content_length", "Content-Length"),
                )
                if response.headers.get(header)
            }
    except Exception:
        # Some hosts do not implement HEAD reliably. Release asset identity
        # (version/name/url) still provides a useful cache key.
        return {}


def _write_json_atomic(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(data, indent=2), encoding="utf-8")
    temporary.replace(path)




def _download_winget_package(package: Package, download_root: Path) -> ResolvedPackage:
    """Download a WinGet package without installing it.

    WinGet is used for packages whose upstream GitHub release does not keep
    platform binaries attached to GitHub Releases. The package manager resolves
    the official manifest, verifies the manifest SHA256, and downloads the
    selected x64 installer into the persistent build download cache.
    """
    winget = shutil.which("winget.exe") or shutil.which("winget")
    if not winget:
        raise RuntimeError(
            f"Package {package.name} requires WinGet, but winget.exe was not found. "
            "Install/enable App Installer or provide winget.exe on PATH."
        )

    package_dir = download_root / package.name
    package_dir.mkdir(parents=True, exist_ok=True)
    cached_file = package_dir / (Path(package.destination).name or f"{package.name}.exe")
    metadata_path = package_dir / f"{cached_file.name}.winget-cache.json"
    ttl = int(os.environ.get("WINDEV_WINGET_CACHE_TTL", 24 * 60 * 60))

    if cached_file.is_file() and metadata_path.is_file():
        try:
            metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
            age_ok = time.time() - float(metadata.get("checked_at", 0)) <= ttl
            digest = str(metadata.get("sha256", ""))
            if (
                metadata.get("package_id") == package.source
                and metadata.get("architecture", "x64") == package.architecture
                and age_ok and digest and _sha256(cached_file) == digest
            ):
                return ResolvedPackage(
                    package=package, version=str(metadata.get("version", "winget-latest")),
                    url=f"winget://{package.source}", asset_name=cached_file.name,
                    download_path=cached_file, sha256=digest, status="Cached",
                )
        except (OSError, ValueError, TypeError):
            pass

    staging = package_dir / "winget-download"
    if staging.exists():
        shutil.rmtree(staging)
    staging.mkdir(parents=True, exist_ok=True)
    command = [
        winget, "download", "--id", package.source, "--exact",
        "--download-directory", str(staging),
        "--accept-package-agreements", "--accept-source-agreements",
    ]
    # GNU.Nano's current WinGet manifest publishes one architecture-neutral
    # portable executable. Omitting --architecture lets WinGet select it.
    # Tokei and other architecture-specific packages explicitly request x64.
    if package.architecture.lower() not in {"", "neutral", "any"}:
        command[5:5] = ["--architecture", package.architecture]
    completed = subprocess.run(
        command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        text=True, check=False,
    )
    if completed.returncode != 0:
        detail = (completed.stdout or "").strip()
        raise RuntimeError(
            f"WinGet download failed for {package.source} (exit {completed.returncode})."
            + (f"\n{detail}" if detail else "")
        )

    expected_token = Path(package.executable or package.destination).stem.casefold()
    candidates = [
        item for item in staging.rglob("*")
        if item.is_file()
        and item.suffix.lower() in {".exe", ".msi", ".msix", ".zip"}
        and expected_token in item.name.casefold()
    ]
    if len(candidates) != 1:
        names = ", ".join(item.name for item in candidates) or "none"
        raise RuntimeError(
            f"WinGet download for {package.source} must yield exactly one "
            f"{expected_token} installer; found {len(candidates)} ({names}). "
            f"WinGet output: {(completed.stdout or '').strip()}"
        )

    source_file = candidates[0]
    shutil.copy2(source_file, cached_file)
    match = re.search(r"(?:Found|Version)\s*:?\s*[^\[]*\[([0-9][^\]]*)\]", completed.stdout or "", re.IGNORECASE)
    version = match.group(1).strip() if match else "winget-latest"
    digest = _sha256(cached_file)
    _write_json_atomic(metadata_path, {
        "package_id": package.source, "architecture": package.architecture, "version": version,
        "sha256": digest, "size": cached_file.stat().st_size,
        "checked_at": time.time(),
    })
    return ResolvedPackage(
        package=package, version=version, url=f"winget://{package.source}",
        asset_name=source_file.name, download_path=cached_file,
        sha256=digest, status="Downloaded",
    )


def download_one(package: Package, download_root: Path) -> ResolvedPackage:
    if package.source_type == "winget":
        return _download_winget_package(package, download_root)

    resolved = resolve_package(package, download_root)
    package_dir = download_root / package.name
    package_dir.mkdir(parents=True, exist_ok=True)
    destination = package_dir / resolved.name
    metadata_path = package_dir / f"{resolved.name}.cache.json"

    fingerprint = _remote_fingerprint(resolved.url) if package.source_type == "direct" else {}
    expected = {
        "version": resolved.version,
        "name": resolved.name,
        "url": resolved.url,
        "remote": fingerprint,
    }

    # Reuse only a complete archive whose identity and recorded digest match.
    if destination.is_file() and destination.stat().st_size > 0 and metadata_path.is_file():
        try:
            metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
            same_identity = all(metadata.get(key) == value for key, value in expected.items())
            if package.source_type == "direct" and not fingerprint:
                # If the host exposes no HEAD validators, periodically refresh
                # moving "latest" URLs instead of trusting them forever.
                ttl = int(os.environ.get("WINDEV_DIRECT_CACHE_TTL", 24 * 60 * 60))
                same_identity = same_identity and (
                    time.time() - float(metadata.get("checked_at", 0)) <= ttl
                )
            cached_hash = str(metadata.get("sha256", ""))
            if same_identity and cached_hash and _sha256(destination) == cached_hash:
                return ResolvedPackage(
                    package=package,
                    version=resolved.version,
                    url=resolved.url,
                    asset_name=resolved.name,
                    download_path=destination,
                    sha256=cached_hash,
                    status="Cached",
                )
        except (OSError, ValueError, TypeError):
            # Invalid cache metadata is treated as a cache miss.
            pass

    temporary = destination.with_name(destination.name + ".part")
    temporary.unlink(missing_ok=True)
    request = urllib.request.Request(
        resolved.url,
        headers={"User-Agent": USER_AGENT, "Accept": "*/*"},
    )
    try:
        with urllib.request.urlopen(request, timeout=90) as response, temporary.open("wb") as output:
            shutil.copyfileobj(response, output)
    except urllib.error.HTTPError as exc:
        temporary.unlink(missing_ok=True)
        raise RuntimeError(f"Download failed with HTTP {exc.code}: {resolved.url}") from exc
    except Exception:
        temporary.unlink(missing_ok=True)
        raise

    if not temporary.is_file() or temporary.stat().st_size == 0:
        temporary.unlink(missing_ok=True)
        raise RuntimeError(f"Downloaded file is empty: {resolved.url}")

    digest = _sha256(temporary)
    temporary.replace(destination)
    _write_json_atomic(metadata_path, {
        **expected,
        "sha256": digest,
        "size": destination.stat().st_size,
        "checked_at": time.time(),
    })

    return ResolvedPackage(
        package=package,
        version=resolved.version,
        url=resolved.url,
        asset_name=resolved.name,
        download_path=destination,
        sha256=digest,
        status="Downloaded",
    )
