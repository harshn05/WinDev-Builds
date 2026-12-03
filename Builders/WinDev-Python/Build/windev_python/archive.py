from __future__ import annotations

import os
import shutil
import subprocess
import zipfile
from pathlib import Path


def find_7zip(repo_root: Path) -> str:
    candidates = [
        repo_root / "WinDev-Base" / "_Tools" / "7zip" / "7z.exe",
        repo_root / "WinDev-Base" / "_Tools" / "7-Zip" / "7z.exe",
        repo_root / "WinDev-Base" / "_Tools" / "7z.exe",
    ]
    for root in (repo_root / "WinDev-Base" / "_Tools",):
        if root.is_dir():
            candidates.extend(root.glob("**/7z.exe"))
    for candidate in candidates:
        if candidate.is_file():
            return str(candidate)
    from_path = shutil.which("7z.exe") or shutil.which("7z")
    if from_path:
        return from_path
    raise RuntimeError(
        "7z.exe was not found. Run the WinDev-Base builder first or add 7z.exe to PATH."
    )


def extract_archive(archive: Path, destination: Path, repo_root: Path, logger) -> None:
    destination.mkdir(parents=True, exist_ok=True)
    if archive.suffix.lower() == ".zip":
        logger.info("Extracting WinPython ZIP archive with Python zipfile")
        with zipfile.ZipFile(archive) as package:
            package.extractall(destination)
        return
    if archive.suffix.lower() != ".7z":
        raise RuntimeError(f"Unsupported WinPython archive format: {archive.name}")
    seven_zip = find_7zip(repo_root)
    command = [seven_zip, "x", str(archive), f"-o{destination}", "-y", "-bd"]
    logger.info("Extracting WinPython 7z archive with %s", seven_zip)
    completed = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, check=False)
    if completed.returncode != 0:
        tail = "\\n".join((completed.stdout or "").splitlines()[-30:])
        raise RuntimeError(f"7-Zip extraction failed (exit {completed.returncode}).\\n{tail}")


def normalize_winpython(extracted: Path, destination: Path, logger) -> Path:
    python_exes = list(extracted.glob("**/python.exe"))
    python_exes = [p for p in python_exes if "Scripts" not in p.parts and "scripts" not in p.parts]
    if len(python_exes) != 1:
        raise RuntimeError(f"Expected exactly one WinPython interpreter, found {len(python_exes)}")
    python_home = python_exes[0].parent

    package_root = None
    for parent in [python_home, *python_home.parents]:
        if parent == extracted.parent:
            break
        if (parent / "scripts" / "env.bat").is_file() or (parent / "Scripts" / "env.bat").is_file():
            package_root = parent
            break
    if package_root is None:
        # Some archive revisions capitalize the Scripts directory or omit env.bat.
        for parent in [python_home, *python_home.parents]:
            if parent == extracted.parent:
                break
            if any(parent.glob("*.exe")) and (parent / "scripts").is_dir():
                package_root = parent
                break
    if package_root is None:
        raise RuntimeError("Could not identify the WinPython distribution root (scripts/env.bat missing)")

    destination.mkdir(parents=True, exist_ok=True)
    for child in package_root.iterdir():
        target = destination / child.name
        if child.resolve() == python_home.resolve():
            continue
        if child.is_dir():
            shutil.copytree(child, target, dirs_exist_ok=True)
        elif child.is_file():
            shutil.copy2(child, target)

    python_target = destination / "python"
    if python_target.exists():
        shutil.rmtree(python_target)
    shutil.copytree(python_home, python_target)

    scripts = destination / "scripts"
    if not (scripts / "env.bat").is_file():
        alt = destination / "Scripts"
        if (alt / "env.bat").is_file():
            if scripts.exists():
                shutil.rmtree(scripts)
            alt.rename(scripts)
    if not (python_target / "python.exe").is_file() or not (scripts / "env.bat").is_file():
        raise RuntimeError("Normalized WinPython layout is missing python/python.exe or scripts/env.bat")
    logger.info("Normalized WinPython root: %s", destination)
    return python_target / "python.exe"
