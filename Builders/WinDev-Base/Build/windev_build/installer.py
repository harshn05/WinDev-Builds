from __future__ import annotations

import fnmatch
import shutil
import subprocess
from pathlib import Path

from .archive import extract_archive, find_seven_zip
from .models import ResolvedPackage


def _is_preserved(relative: str, patterns: tuple[str, ...]) -> bool:
    normalized = relative.replace("\\", "/")
    return any(
        fnmatch.fnmatch(normalized, pattern.replace("\\", "/"))
        or normalized == pattern.replace("\\", "/")
        or normalized.startswith(pattern.replace("\\", "/").rstrip("/") + "/")
        for pattern in patterns
    )


def merge_tree(source: Path, destination: Path, preserve: tuple[str, ...] = ()) -> None:
    destination.mkdir(parents=True, exist_ok=True)
    for item in source.rglob("*"):
        relative = item.relative_to(source).as_posix()
        if _is_preserved(relative, preserve):
            continue
        target = destination / Path(relative)
        if item.is_dir():
            target.mkdir(parents=True, exist_ok=True)
        elif item.is_file():
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(item, target)


def _find_windows_terminal_root(payload: Path) -> Path:
    return find_single_root(payload, "WindowsTerminal.exe")


def find_single_root(payload: Path, marker_file: str) -> Path:
    matches = [item.parent for item in payload.rglob(marker_file) if item.is_file()]
    if len(matches) != 1:
        raise RuntimeError(
            f"Expected exactly one '{marker_file}' in extracted package, found {len(matches)}."
        )
    return matches[0]



def _extract_cppcheck_msi(msi_path: Path, destination: Path) -> None:
    """Extract Cppcheck through Windows Installer administrative mode.

    The upstream Cppcheck asset is an MSI, not a ZIP. 7-Zip's raw MSI
    extraction does not reproduce the documented PFiles layout reliably.
    """
    msiexec = shutil.which("msiexec.exe") or shutil.which("msiexec")
    if not msiexec:
        raise RuntimeError("Cppcheck MSI extraction requires Windows Installer (msiexec.exe).")
    destination.mkdir(parents=True, exist_ok=True)
    command = [
        msiexec, "/a", str(msi_path), "/qn",
        f"TARGETDIR={destination}",
    ]
    completed = subprocess.run(
        command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        text=True, check=False,
    )
    if completed.returncode != 0:
        detail = (completed.stdout or "").strip()
        raise RuntimeError(
            f"Cppcheck administrative MSI extraction failed (exit {completed.returncode})."
            + (f"\n{detail}" if detail else "")
        )



def _extract_msi_admin(msi_path: Path, destination: Path, label: str) -> None:
    msiexec = shutil.which("msiexec.exe") or shutil.which("msiexec")
    if not msiexec:
        raise RuntimeError(f"{label} MSI extraction requires Windows Installer (msiexec.exe).")
    destination.mkdir(parents=True, exist_ok=True)
    completed = subprocess.run(
        [msiexec, "/a", str(msi_path), "/qn", f"TARGETDIR={destination}"],
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, check=False,
    )
    if completed.returncode != 0:
        detail = (completed.stdout or "").strip()
        raise RuntimeError(
            f"{label} administrative MSI extraction failed (exit {completed.returncode})."
            + (f"\n{detail}" if detail else "")
        )


def _install_msi_tool(package_name: str, msi_path: Path, destination: Path, work_root: Path) -> None:
    extraction = work_root / package_name / "msi-admin"
    if extraction.exists():
        shutil.rmtree(extraction)
    _extract_msi_admin(msi_path, extraction, package_name)

    if package_name == "seven_zip":
        app_root = _find_case_insensitive_directory(extraction, "PFiles", "7-Zip")
        if app_root is None:
            matches = [p for p in extraction.rglob("7z.exe") if p.is_file()]
            if len(matches) != 1:
                raise RuntimeError(f"7-Zip MSI did not yield exactly one 7z.exe (found {len(matches)}).")
            app_root = matches[0].parent
        required = ["7z.exe", "7z.dll"]
        missing = [name for name in required if not (app_root / name).is_file()]
        if missing:
            raise RuntimeError("7-Zip MSI is missing required files: " + ", ".join(missing))
        destination.mkdir(parents=True, exist_ok=True)
        for name in required:
            shutil.copy2(app_root / name, destination / name)
        return

    if package_name == "clang_format":
        bin_root = _find_case_insensitive_directory(extraction, "PFiles", "LLVM", "bin")
        if bin_root is None:
            matches = [p for p in extraction.rglob("clang-format.exe") if p.is_file()]
            if len(matches) != 1:
                raise RuntimeError(f"LLVM MSI did not yield exactly one clang-format.exe (found {len(matches)}).")
            bin_root = matches[0].parent
        exe = bin_root / "clang-format.exe"
        if not exe.is_file():
            raise RuntimeError(f"clang-format.exe missing from LLVM MSI: {bin_root}")
        destination.mkdir(parents=True, exist_ok=True)
        shutil.copy2(exe, destination / exe.name)
        for dll in bin_root.glob("*.dll"):
            if dll.name.lower().startswith(("llvm", "libclang")):
                shutil.copy2(dll, destination / dll.name)
        return

    raise ValueError(f"Unsupported MSI utility package: {package_name}")

def _find_case_insensitive_directory(root: Path, *parts: str) -> Path | None:
    wanted = [part.casefold() for part in parts]
    for directory in (root, *[item for item in root.rglob("*") if item.is_dir()]):
        relative = [part.casefold() for part in directory.relative_to(root).parts]
        if len(relative) >= len(wanted) and relative[-len(wanted):] == wanted:
            return directory
    return None

def _install_cppcheck_msi(msi_path: Path, destination: Path, work_root: Path) -> None:
    extraction = work_root / "cppcheck" / "msi-admin"
    if extraction.exists():
        shutil.rmtree(extraction)
    _extract_cppcheck_msi(msi_path, extraction)

    app_root = _find_case_insensitive_directory(extraction, "PFiles", "Cppcheck")
    if app_root is None:
        # Fall back to the actual executable location for MSI layout variants.
        matches = [item for item in extraction.rglob("cppcheck.exe") if item.is_file()]
        if len(matches) != 1:
            raise RuntimeError(
                "Cppcheck MSI extraction did not produce exactly one cppcheck.exe "
                f"(found {len(matches)}). Expected the application under PFiles\\Cppcheck."
            )
        app_root = matches[0].parent

    if not (app_root / "cppcheck.exe").is_file():
        raise RuntimeError(f"Cppcheck executable missing from extracted application folder: {app_root}")

    merge_tree(app_root, destination)

    system_root = _find_case_insensitive_directory(extraction, "PFiles", "System64")
    if system_root is not None:
        for dll in system_root.glob("*.dll"):
            shutil.copy2(dll, destination / dll.name)


def _extract_msys2_package(archive: Path, destination: Path, seven_zip: Path | None) -> None:
    """Extract an MSYS2 .pkg.tar.zst archive using two 7-Zip passes."""
    tool = seven_zip or find_seven_zip()
    if tool is None:
        raise RuntimeError(
            "MSYS2 package extraction requires 7-Zip. Place 7z.exe in _Tools or PATH."
        )

    intermediate = destination.parent / "zstd-unpacked"
    if intermediate.exists():
        shutil.rmtree(intermediate)
    if destination.exists():
        shutil.rmtree(destination)
    intermediate.mkdir(parents=True, exist_ok=True)
    destination.mkdir(parents=True, exist_ok=True)

    subprocess.run(
        [str(tool), "x", str(archive), f"-o{intermediate}", "-y"],
        check=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
    )
    tar_files = [item for item in intermediate.glob("*.tar") if item.is_file()]
    if len(tar_files) != 1:
        raise RuntimeError(
            f"Expected one TAR payload after decompressing {archive.name}, found {len(tar_files)}."
        )
    subprocess.run(
        [str(tool), "x", str(tar_files[0]), f"-o{destination}", "-y"],
        check=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
    )


def _install_msys2_selected(
    result: ResolvedPackage, destination: Path, work_root: Path, seven_zip: Path | None
) -> None:
    package = result.package
    payload = work_root / package.name / "payload"
    _extract_msys2_package(result.download_path, payload, seven_zip)

    wanted = tuple(package.include)
    if not wanted:
        raise RuntimeError(f"MSYS2 package {package.name} has no selected archive paths.")

    missing = []
    destination.mkdir(parents=True, exist_ok=True)
    for archive_path in wanted:
        normalized = archive_path.replace("\\", "/").lstrip("/")
        source = payload / Path(normalized)
        if not source.is_file():
            missing.append(archive_path)
            continue
        # Strip repository prefix (usr/bin or ucrt64/bin), keeping a flat
        # utility bundle in _GNU_Utils/_MSYS2 as requested.
        target = destination / Path(normalized).name
        shutil.copy2(source, target)

    if missing:
        raise RuntimeError(
            f"MSYS2 package extraction is missing required file(s): {', '.join(missing)}"
        )


def install_package(
    result: ResolvedPackage,
    base_root: Path,
    work_root: Path,
    seven_zip: Path | None,
) -> None:
    package = result.package
    assert result.download_path is not None

    destination = base_root / package.destination
    strategy = package.install_type

    if strategy == "msys2_select":
        _install_msys2_selected(result, destination, work_root, seven_zip)
        return

    if strategy in {"file", "executable"}:
        destination.parent.mkdir(parents=True, exist_ok=True)
        if strategy == "file":
            shutil.copy2(result.download_path, destination)
        else:
            payload = work_root / package.name / "payload"
            if payload.exists():
                shutil.rmtree(payload)
            payload.mkdir(parents=True, exist_ok=True)
            extract_archive(result.download_path, payload, seven_zip)
            source_file = find_single_root(payload, package.executable)
            source = source_file / package.executable
            shutil.copy2(source, destination)

        if package.name == "busybox64u":
            subprocess.run(
                [str(destination), "--install", "."],
                cwd=destination.parent,
                check=True,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
            )
        return

    if package.name == "cppcheck":
        destination.mkdir(parents=True, exist_ok=True)
        _install_cppcheck_msi(result.download_path, destination, work_root)
        return

    if strategy == "msi_tool":
        _install_msi_tool(package.name, result.download_path, destination, work_root)
        return

    if strategy in {"zip_merge", "archive_merge", "zip_select", "program_folder"}:
        payload = work_root / package.name / "payload"
        if payload.exists():
            shutil.rmtree(payload)
        extract_archive(result.download_path, payload, seven_zip)

        if package.name == "windows_terminal":
            source_root = find_single_root(payload, "WindowsTerminal.exe")
            merge_tree(source_root, destination, package.preserve)
            (destination / ".portable").touch(exist_ok=True)
        elif strategy == "zip_select":
            _copy_selected(payload, destination, package.include, package.rename or {})
        elif strategy == "program_folder":
            if package.name in {"cmake", "neovim", "graphviz"}:
                # Their WinDev wrappers expect the vendor's bin/ layout
                # (nvim\\bin\\nvim.exe and graphviz\\bin\\dot.exe).
                marker_dir = find_single_root(payload, package.executable)
                source_root = marker_dir.parent if marker_dir.name.lower() == "bin" else marker_dir
            elif package.strip_root:
                source_root = find_single_root(payload, package.executable)
            else:
                source_root = payload
            merge_tree(source_root, destination, package.preserve)
            if package.name == "vscode":
                # Windows ZIP supports VS Code portable mode when data/ exists.
                (destination / "data").mkdir(parents=True, exist_ok=True)
        else:
            merge_tree(payload, destination, package.preserve)

        return

    raise ValueError(f"Unsupported install_type: {strategy}")


def _copy_selected(
    payload: Path,
    destination: Path,
    include: tuple[str, ...],
    rename: dict[str, str],
) -> None:
    destination.mkdir(parents=True, exist_ok=True)
    wanted = set(include)
    found: set[str] = set()

    for item in payload.rglob("*"):
        if not item.is_file() or item.name not in wanted:
            continue
        target_name = rename.get(item.name, item.name)
        shutil.copy2(item, destination / target_name)
        found.add(item.name)

    missing = wanted - found
    if missing:
        raise RuntimeError("Archive is missing required file(s): " + ", ".join(sorted(missing)))
