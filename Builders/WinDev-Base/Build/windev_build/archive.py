from __future__ import annotations

import shutil
import subprocess
import zipfile
from pathlib import Path


def find_seven_zip(*roots: Path | None) -> Path | None:
    """Find 7-Zip without assuming a single WinDev layout."""
    candidates: list[Path] = []
    for root in roots:
        if root is None:
            continue
        candidates.extend([
            root / "_Tools" / "7z.exe",
            root / "_Tools" / "7zz.exe",
            root / "_Tools" / "7z" / "7z.exe",
            root / "_Tools" / "7zip" / "7z.exe",
            root / "7z.exe",
        ])

    for candidate in candidates:
        if candidate.is_file():
            return candidate

    for executable in ("7z.exe", "7zz.exe", "7z", "7zz"):
        located = shutil.which(executable)
        if located:
            return Path(located)
    return None


def extract_archive(archive: Path, destination: Path, seven_zip: Path | None = None) -> Path:
    destination.mkdir(parents=True, exist_ok=True)

    if zipfile.is_zipfile(archive):
        with zipfile.ZipFile(archive) as package:
            _safe_extract_zip(package, destination)
        return destination

    suffix = archive.suffix.lower()
    # Git for Windows publishes PortableGit as a 7-Zip self-extracting
    # executable (for example, PortableGit-2.56.1-64-bit.7z.exe). The
    # final suffix is .exe, but its payload must be handled by 7-Zip.
    is_7z_sfx = archive.name.lower().endswith(".7z.exe")
    if is_7z_sfx or suffix in {".7z", ".rar", ".msi"}:
        tool = seven_zip or find_seven_zip()
        if tool is None:
            package_format = "7-Zip self-extracting archive" if is_7z_sfx else f"{suffix} package"
            raise RuntimeError(
                f"{archive.name} is a {package_format}, but 7-Zip was not found. "
                "Place 7z.exe in WinDev-Base\\_Tools\\ or add it to PATH."
            )
        subprocess.run(
            [str(tool), "x", str(archive), f"-o{destination}", "-y"],
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
        )
        return destination

    shutil.unpack_archive(str(archive), str(destination))
    return destination


def _safe_extract_zip(package: zipfile.ZipFile, destination: Path) -> None:
    base = destination.resolve()
    for member in package.infolist():
        target = (destination / member.filename).resolve()
        if target != base and base not in target.parents:
            raise RuntimeError(f"Unsafe path in archive: {member.filename}")
    package.extractall(destination)
