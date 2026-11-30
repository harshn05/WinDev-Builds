from __future__ import annotations

import os
import subprocess
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

# Keep this path stable and free of spaces. pacman's CacheDir parser tokenizes
# values on spaces, so the external Windows cache is reached through a junction.
PACMAN_CACHE_LINK = Path("var") / "cache" / "windev-package-cache" / "pkg"
PACMAN_CACHE_DIR = "/var/cache/windev-package-cache/pkg"


def _is_active_option(line: str, option: str) -> bool:
    stripped = line.lstrip()
    if not stripped or stripped.startswith(("#", ";")):
        return False
    key = stripped.split("=", 1)[0].strip()
    return key == option


def render_pacman_config(
    original_text: str,
    *,
    parallel_downloads: int,
    disable_download_timeout: bool,
) -> str:
    """Return a temporary pacman.conf using a space-free in-root cache link."""
    if parallel_downloads < 1:
        raise ValueError("parallel_downloads must be a positive integer")

    replacements = {
        "CacheDir": f"CacheDir = {PACMAN_CACHE_DIR}",
        "ParallelDownloads": f"ParallelDownloads = {parallel_downloads}",
    }
    managed_options = (*replacements, "DisableDownloadTimeout")
    if disable_download_timeout:
        replacements["DisableDownloadTimeout"] = "DisableDownloadTimeout"

    lines = original_text.splitlines()
    output: list[str] = []
    section = ""
    inserted: set[str] = set()

    for line in lines:
        stripped = line.strip()
        if stripped.startswith("[") and "]" in stripped:
            if section == "options":
                for option, directive in replacements.items():
                    if option not in inserted:
                        output.append(directive)
                        inserted.add(option)
            section = stripped[1:stripped.index("]")].strip().lower()
            output.append(line)
            continue

        if section == "options":
            matched = next((key for key in managed_options if _is_active_option(line, key)), None)
            if matched:
                if matched in replacements and matched not in inserted:
                    output.append(replacements[matched])
                    inserted.add(matched)
                # Remove duplicates and remove DisableDownloadTimeout when false.
                continue
        output.append(line)

    if section == "options":
        for option, directive in replacements.items():
            if option not in inserted:
                output.append(directive)
                inserted.add(option)
    else:
        sections = {
            stripped[1:stripped.index("]")].strip().lower()
            for line in lines
            if (stripped := line.strip()).startswith("[") and "]" in stripped
        }
        if "options" not in sections:
            raise ValueError("pacman.conf does not contain an [options] section")

    return "\n".join(output) + "\n"


def _cmd_exe() -> str:
    system_root = os.environ.get("SystemRoot", r"C:\Windows")
    candidate = Path(system_root) / "System32" / "cmd.exe"
    return str(candidate) if candidate.is_file() else "cmd.exe"


def _run_cmd(command: str, *, operation: str, link: Path, target: Path | None = None) -> None:
    # Keep paths in the environment rather than interpolating them into the
    # command text. This handles spaces and reduces cmd.exe metacharacter risks.
    env = os.environ.copy()
    env["WINDEV_JUNCTION_LINK"] = str(link)
    if target is not None:
        env["WINDEV_JUNCTION_TARGET"] = str(target)
    command_line = f'"{_cmd_exe()}" /d /c {command}'
    completed = subprocess.run(
        command_line,
        shell=False,
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    if completed.returncode:
        detail = completed.stderr.strip() or completed.stdout.strip()
        raise RuntimeError(f"Could not {operation} MSYS2 package-cache junction: {detail}")


def _create_directory_junction(link: Path, target: Path) -> None:
    if os.name != "nt":
        raise OSError("The WinDev-MSYS2 builder requires Windows directory junctions")
    if os.path.lexists(link):
        raise FileExistsError(f"Refusing to replace existing MSYS2 cache path: {link}")
    target.mkdir(parents=True, exist_ok=True)
    link.parent.mkdir(parents=True, exist_ok=True)
    _run_cmd(
        'mklink /J "%WINDEV_JUNCTION_LINK%" "%WINDEV_JUNCTION_TARGET%"',
        operation="create", link=link, target=target.resolve(),
    )
    if not link.is_dir():
        raise RuntimeError(f"Directory junction was not created: {link}")


def _remove_directory_junction(link: Path) -> None:
    if not os.path.lexists(link):
        return
    if os.name != "nt":
        raise OSError("The WinDev-MSYS2 builder requires Windows directory junctions")
    try:
        _run_cmd('rmdir "%WINDEV_JUNCTION_LINK%"', operation="remove", link=link)
    except RuntimeError:
        # RemoveDirectoryW (Path.rmdir) is a second native way to remove the
        # junction itself without traversing or deleting its target directory.
        try:
            link.rmdir()
        except OSError:
            raise
    if os.path.lexists(link):
        raise RuntimeError(f"MSYS2 package-cache junction still exists: {link}")
    try:
        link.parent.rmdir()
    except OSError:
        pass


@contextmanager
def temporary_pacman_config(
    msys_root: Path,
    cache_dir: Path,
    *,
    parallel_downloads: int = 2,
    disable_download_timeout: bool = True,
) -> Iterator[Path]:
    """Use an external persistent cache through a temporary directory junction.

    The pacman.conf entry remains a simple space-free MSYS2 path. The junction
    maps it to the dynamically resolved Windows cache location, including paths
    containing spaces. Both pacman.conf and the junction are removed/restored
    before the runtime can be copied into staging.
    """
    config_path = msys_root / "etc" / "pacman.conf"
    if not config_path.is_file():
        raise RuntimeError(f"MSYS2 pacman.conf not found: {config_path}")

    link = msys_root / PACMAN_CACHE_LINK
    original_bytes = config_path.read_bytes()
    junction_created = False
    try:
        cache_dir.mkdir(parents=True, exist_ok=True)
        _create_directory_junction(link, cache_dir)
        junction_created = True
        original_text = original_bytes.decode("utf-8-sig")
        modified_text = render_pacman_config(
            original_text,
            parallel_downloads=parallel_downloads,
            disable_download_timeout=disable_download_timeout,
        )
        config_path.write_text(modified_text, encoding="utf-8", newline="\n")
        yield config_path
    finally:
        # Restore the stock configuration before removing the link or staging.
        try:
            config_path.write_bytes(original_bytes)
        finally:
            if junction_created:
                _remove_directory_junction(link)
