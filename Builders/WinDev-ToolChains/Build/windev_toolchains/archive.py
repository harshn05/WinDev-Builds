from __future__ import annotations

import shutil
import subprocess
from pathlib import Path


def find_7zip(repo_root: Path) -> Path:
    candidates = [
        repo_root / "WinDev-Base" / "_Tools" / "7z.exe",
        repo_root / "WinDev-Base" / "_Tools" / "7-Zip" / "7z.exe",
        repo_root / "WinDev-Base" / "_Tools" / "7zip" / "7z.exe",
        repo_root / "7z.exe",
    ]
    base_roots = [repo_root / "WinDev-Base"]
    staged_root = repo_root / "Build-Output" / "Staging"
    if staged_root.is_dir():
        builds = sorted(
            (item for item in staged_root.glob("WinDev-Base-*") if item.is_dir()),
            key=lambda item: item.name,
            reverse=True,
        )
        base_roots.extend(item / "WinDev-Base" for item in builds)
    for base_root in base_roots:
        tools_root = base_root / "_Tools"
        if tools_root.is_dir():
            candidates.extend(tools_root.glob("**/7z.exe"))
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    located = shutil.which("7z.exe") or shutil.which("7z") or shutil.which("7zz.exe")
    if located:
        return Path(located)
    raise RuntimeError(
        "7-Zip was not found. Run the WinDev-Base builder first or add 7z.exe to PATH."
    )


def find_zstd(repo_root: Path) -> Path:
    candidates = [
        repo_root / "WinDev-Base" / "_Tools" / "zstd.exe",
        repo_root / "WinDev-Base" / "_Tools" / "zstd" / "zstd.exe",
        repo_root / "zstd.exe",
    ]
    staged_root = repo_root / "Build-Output" / "Staging"
    if staged_root.is_dir():
        builds = sorted(
            (item for item in staged_root.glob("WinDev-Base-*") if item.is_dir()),
            key=lambda item: item.name,
            reverse=True,
        )
        for build in builds:
            base_tools = build / "WinDev-Base" / "_Tools"
            candidates.extend((base_tools / "zstd.exe", base_tools / "zstd" / "zstd.exe"))
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    located = shutil.which("zstd.exe") or shutil.which("zstd")
    if located:
        return Path(located)
    raise RuntimeError(
        "zstd.exe was not found. Place it in WinDev-Base\\_Tools, the repository root, or PATH."
    )


def find_tar() -> str:
    located = shutil.which("tar.exe") or shutil.which("tar")
    if located:
        return located
    raise RuntimeError("tar.exe was not found. Windows 10/11 includes tar.exe; add it to PATH.")


def extract_tar_zst(archive: Path, destination: Path, repo_root: Path, logger) -> Path:
    destination.mkdir(parents=True, exist_ok=True)
    zstd = find_zstd(repo_root)
    tar = find_tar()
    logger.info("Streaming LLVM archive through %s into %s", zstd, destination)

    # This LLVM release uses a 1 GiB Zstandard window. The zstd CLI
    # default decoder limit is commonly 128 MiB, which causes error 36
    # unless the maximum window is raised explicitly. --long=30 permits
    # a 2^30-byte (1 GiB) window without changing the compressed archive.
    decompressor = subprocess.Popen(
        [str(zstd), "-d", "--long=30", "-c", str(archive)],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    assert decompressor.stdout is not None
    try:
        extractor = subprocess.run(
            [tar, "-xf", "-", "-C", str(destination)],
            stdin=decompressor.stdout,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            check=False,
        )
        decompressor.stdout.close()
        zstd_stderr = decompressor.stderr.read().decode("utf-8", errors="replace") if decompressor.stderr else ""
        zstd_code = decompressor.wait()
        if extractor.returncode != 0 or zstd_code != 0:
            detail = (extractor.stdout or "").strip()
            if zstd_stderr.strip():
                detail = (detail + "\n" + zstd_stderr.strip()).strip()
            raise RuntimeError(
                "LLVM .tar.zst extraction failed "
                f"(tar exit {extractor.returncode}, zstd exit {zstd_code}).\n{detail}"
            )
    finally:
        if decompressor.poll() is None:
            decompressor.kill()
            decompressor.wait()
    return destination


def extract_7z(archive: Path, destination: Path, repo_root: Path, logger) -> Path:
    destination.mkdir(parents=True, exist_ok=True)
    seven_zip = find_7zip(repo_root)
    logger.info("Extracting MinGW archive with %s", seven_zip)
    completed = subprocess.run(
        [str(seven_zip), "x", str(archive), f"-o{destination}", "-y", "-bd"],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        check=False,
    )
    if completed.returncode != 0:
        tail = "\n".join((completed.stdout or "").splitlines()[-40:])
        raise RuntimeError(f"MinGW 7-Zip extraction failed (exit {completed.returncode}).\n{tail}")
    return destination


def find_single_directory(root: Path, name: str) -> Path:
    matches = [path for path in root.rglob(name) if path.is_dir()]
    # Do not consider nested duplicates inside an already-matched candidate.
    top_matches = [
        path for path in matches
        if not any(parent in matches for parent in path.parents if parent != root.parent)
    ]
    if len(top_matches) != 1:
        descriptions = ", ".join(str(item) for item in top_matches) or "none"
        raise RuntimeError(f"Expected exactly one extracted {name} directory; found {len(top_matches)}: {descriptions}")
    return top_matches[0]


def move_directory_contents(source: Path, destination: Path) -> None:
    destination.mkdir(parents=True, exist_ok=True)
    for child in source.iterdir():
        target = destination / child.name
        if target.exists():
            if target.is_dir():
                shutil.rmtree(target)
            else:
                target.unlink()
        shutil.move(str(child), str(target))
