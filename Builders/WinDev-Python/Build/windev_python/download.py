from __future__ import annotations

import hashlib
import shutil
import urllib.error
import urllib.request
from pathlib import Path

USER_AGENT = "WinDev-Python-Builder/0.1"


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def download_verified(url: str, destination: Path, expected_sha256: str, logger) -> tuple[str, str]:
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.is_file() and sha256_file(destination) == expected_sha256:
        logger.info("Verified download cache hit: %s", destination.name)
        return "Cached", expected_sha256

    temporary = destination.with_name(destination.name + ".part")
    temporary.unlink(missing_ok=True)
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/octet-stream"})
    try:
        with urllib.request.urlopen(request, timeout=90) as response, temporary.open("wb") as output:
            total = int(response.headers.get("Content-Length", "0") or 0)
            copied = 0
            while True:
                chunk = response.read(1024 * 1024)
                if not chunk:
                    break
                output.write(chunk)
                copied += len(chunk)
                if total:
                    logger.info("Download progress: %.1f%%", copied * 100 / total)
        actual = sha256_file(temporary)
        if actual.lower() != expected_sha256.lower():
            raise RuntimeError(
                f"SHA-256 mismatch for {destination.name}: expected {expected_sha256}, got {actual}"
            )
        temporary.replace(destination)
    except urllib.error.HTTPError as exc:
        temporary.unlink(missing_ok=True)
        raise RuntimeError(f"Download failed with HTTP {exc.code}: {url}") from exc
    except Exception:
        temporary.unlink(missing_ok=True)
        raise
    logger.info("Download verified: SHA-256 %s", expected_sha256)
    return "Downloaded", expected_sha256
