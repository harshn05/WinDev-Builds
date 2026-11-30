from __future__ import annotations

import hashlib
import urllib.request
from pathlib import Path


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def download_installer(url: str, destination: Path, logger) -> tuple[str, str]:
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.is_file() and destination.stat().st_size > 1024 * 1024:
        digest = sha256_file(destination)
        logger.info("Installer cache hit: %s (SHA-256 %s)", destination.name, digest)
        return "Cached", digest

    temporary = destination.with_suffix(destination.suffix + ".part")
    request = urllib.request.Request(
        url, headers={"User-Agent": "WinDev-MSYS2-Builder/0.1"}
    )
    logger.info("Downloading pinned MSYS2 installer: %s", url)
    try:
        with urllib.request.urlopen(request, timeout=60) as response, temporary.open("wb") as out:
            total = int(response.headers.get("Content-Length", "0") or 0)
            done = 0
            while True:
                chunk = response.read(1024 * 1024)
                if not chunk:
                    break
                out.write(chunk)
                done += len(chunk)
                if total:
                    logger.info("Installer download: %.1f%%", done * 100 / total)
        if temporary.stat().st_size < 10 * 1024 * 1024:
            raise RuntimeError("Downloaded MSYS2 SFX is unexpectedly small")
        temporary.replace(destination)
    except Exception:
        temporary.unlink(missing_ok=True)
        raise

    digest = sha256_file(destination)
    logger.info("Downloaded installer SHA-256: %s", digest)
    return "Downloaded", digest


def extract_sfx(installer: Path, destination_parent: Path, logger) -> Path:
    import subprocess

    destination_parent.mkdir(parents=True, exist_ok=True)
    command = [str(installer), "-y", f"-o{destination_parent}"]
    logger.info("Extracting MSYS2 SFX into %s", destination_parent)
    completed = subprocess.run(command, check=False)
    if completed.returncode != 0:
        raise RuntimeError(f"MSYS2 SFX extraction failed (exit {completed.returncode})")

    # MSYS2 SFX archives normally create an msys64 child directory.
    candidates = [
        destination_parent / "msys64",
        destination_parent / "msys2",
        destination_parent,
    ]
    for candidate in candidates:
        if (candidate / "usr" / "bin" / "bash.exe").is_file():
            logger.info("MSYS2 root detected: %s", candidate)
            return candidate
    raise RuntimeError("SFX extraction completed but usr/bin/bash.exe was not found")
