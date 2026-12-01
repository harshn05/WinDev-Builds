from __future__ import annotations

import hashlib
import os
import shutil
import urllib.error
import urllib.request
import zipfile
from pathlib import Path
from typing import Callable

from .releases import SdkAsset


class ArchiveError(RuntimeError):
    pass


def sha512_file(path: Path) -> str:
    digest = hashlib.sha512()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def download_verified(asset: SdkAsset, destination: Path, progress: Callable[[str], None] | None = None) -> Path:
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.is_file():
        actual = sha512_file(destination)
        if actual == asset.sha512:
            if progress:
                progress(f"Using verified cached SDK archive: {destination.name}")
            return destination
        if progress:
            progress("Cached SDK archive failed SHA-512 verification; downloading it again.")
        destination.unlink()

    temporary = destination.with_suffix(destination.suffix + ".part")
    temporary.unlink(missing_ok=True)
    request = urllib.request.Request(asset.url, headers={"User-Agent": "WinDev-DotNet-Builder/1.0"})
    try:
        with urllib.request.urlopen(request, timeout=90) as response, temporary.open("wb") as output:
            total = int(response.headers.get("Content-Length", "0") or 0)
            downloaded = 0
            while True:
                chunk = response.read(1024 * 1024)
                if not chunk:
                    break
                output.write(chunk)
                downloaded += len(chunk)
                if progress and total and (downloaded % (32 * 1024 * 1024) < len(chunk)):
                    progress(f"Downloaded {downloaded / (1024 * 1024):,.0f} / {total / (1024 * 1024):,.0f} MiB")
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        temporary.unlink(missing_ok=True)
        raise ArchiveError(f"Could not download the .NET SDK archive: {exc}") from exc

    actual = sha512_file(temporary)
    if actual != asset.sha512:
        temporary.unlink(missing_ok=True)
        raise ArchiveError(
            "The downloaded .NET SDK archive failed SHA-512 verification. "
            f"Expected {asset.sha512}, received {actual}."
        )
    os.replace(temporary, destination)
    if progress:
        progress(f"Verified SDK archive SHA-512: {actual}")
    return destination


def safe_extract_zip(archive_path: Path, destination: Path) -> None:
    destination.mkdir(parents=True, exist_ok=True)
    root = destination.resolve()
    try:
        with zipfile.ZipFile(archive_path) as archive:
            bad_member = archive.testzip()
            if bad_member:
                raise ArchiveError(f"ZIP integrity test failed at member: {bad_member}")
            for member in archive.infolist():
                target = (destination / member.filename).resolve()
                if os.path.commonpath((str(root), str(target))) != str(root):
                    raise ArchiveError(f"Unsafe path in SDK ZIP: {member.filename}")
                mode = member.external_attr >> 16
                if mode and (mode & 0o170000) == 0o120000:
                    raise ArchiveError(f"Symbolic links are not accepted in the SDK ZIP: {member.filename}")
            archive.extractall(destination)
    except zipfile.BadZipFile as exc:
        raise ArchiveError(f"Invalid .NET SDK ZIP archive: {archive_path}") from exc
