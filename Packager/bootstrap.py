#!/usr/bin/env python3
"""
WinDev Packager bootstrap

Ensures the external packaging tools are available, then starts the existing
PowerShell packager.

- OSCDIMG is installed per-user/machine through WinGet (Microsoft.OSCDIMG).
- Zstandard is downloaded from the official facebook/zstd GitHub releases.
- Downloaded tools are kept under Packager/.tools; no third-party binaries are
  committed to the repository.
"""

from __future__ import annotations

import json
import io
import os
import platform
import shutil
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
import zipfile
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent
TOOLS_DIR = ROOT / ".tools"
ZSTD_DIR = TOOLS_DIR / "zstd"
ZSTD_EXE = ZSTD_DIR / "zstd.exe"
PACKAGER_PS1 = ROOT / "mkisozst-oscdimg.ps1"

WINGET_ID = "Microsoft.OSCDIMG"
ZSTD_RELEASE_API = "https://api.github.com/repos/facebook/zstd/releases/latest"
USER_AGENT = "WinDev-Packager-Bootstrap"


class BootstrapError(RuntimeError):
    pass


def run(
    command: list[str],
    *,
    check: bool = True,
    capture: bool = False,
) -> subprocess.CompletedProcess[str]:
    try:
        result = subprocess.run(
            command,
            check=False,
            text=True,
            encoding="utf-8",
            errors="replace",
            stdout=subprocess.PIPE if capture else None,
            stderr=subprocess.STDOUT if capture else None,
        )
    except FileNotFoundError as exc:
        raise BootstrapError(f"Required command was not found: {command[0]}") from exc

    if check and result.returncode != 0:
        output = (result.stdout or "").strip()
        detail = f"\n{output}" if output else ""
        raise BootstrapError(
            f"Command failed with exit code {result.returncode}: "
            f"{subprocess.list2cmdline(command)}{detail}"
        )
    return result


def find_oscdimg() -> Path | None:
    """Find OSCDIMG in PATH or common Windows ADK/WinGet locations."""
    on_path = shutil.which("oscdimg.exe") or shutil.which("oscdimg")
    if on_path:
        return Path(on_path).resolve()

    roots = [
        Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"))
        / "Windows Kits"
        / "10"
        / "Assessment and Deployment Kit"
        / "Deployment Tools",
        Path(os.environ.get("ProgramFiles", r"C:\Program Files"))
        / "Windows Kits"
        / "10"
        / "Assessment and Deployment Kit"
        / "Deployment Tools",
        Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft" / "WinGet" / "Packages",
        Path(os.environ.get("ProgramFiles", r"C:\Program Files"))
        / "WinGet"
        / "Packages",
    ]

    for root in roots:
        if not root.is_dir():
            continue
        try:
            matches = sorted(
                root.rglob("oscdimg.exe"),
                key=lambda p: len(str(p)),
            )
        except (OSError, PermissionError):
            continue
        if matches:
            return matches[0].resolve()

    return None


def install_oscdimg() -> Path:
    winget = shutil.which("winget.exe") or shutil.which("winget")
    if not winget:
        raise BootstrapError(
            "OSCDIMG is not installed and WinGet was not found.\n"
            "Install/enable App Installer (which provides WinGet), then rerun "
            "this script. Alternatively, install Microsoft.OSCDIMG manually."
        )

    print(f"[1/2] Installing OSCDIMG through WinGet ({WINGET_ID})...")
    result = run(
        [
            winget,
            "install",
            "--exact",
            "--id",
            WINGET_ID,
            "--silent",
            "--accept-package-agreements",
            "--accept-source-agreements",
        ],
        check=False,
    )
    if result.returncode != 0:
        raise BootstrapError(
            f"WinGet could not install {WINGET_ID} (exit code {result.returncode}).\n"
            "Check WinGet output above, install the package manually, and rerun."
        )

    found = find_oscdimg()
    if not found:
        raise BootstrapError(
            "WinGet reported that OSCDIMG was installed, but oscdimg.exe "
            "could not be located. Sign out/in if required, or locate the "
            "executable and add its directory to PATH."
        )
    return found


def http_get_json(url: str) -> dict[str, Any]:
    request = urllib.request.Request(
        url,
        headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": USER_AGENT,
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=45) as response:
            return json.loads(response.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
        raise BootstrapError(f"Could not retrieve release metadata from {url}: {exc}") from exc


def download_file(url: str, destination: Path) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(request, timeout=60) as response, destination.open("wb") as out:
            shutil.copyfileobj(response, out)
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        destination.unlink(missing_ok=True)
        raise BootstrapError(f"Download failed: {url}\n{exc}") from exc


def asset_is_windows_x64_zip(asset_name: str) -> bool:
    name = asset_name.lower()
    # Match the upstream CLI archive, not source-code archives or other assets.
    return name.startswith("zstd-v") and name.endswith("-win64.zip")


def install_zstd() -> Path:
    existing = shutil.which("zstd.exe") or shutil.which("zstd")
    if existing:
        return Path(existing).resolve()

    if ZSTD_EXE.is_file():
        return ZSTD_EXE.resolve()

    print("[2/2] Downloading Zstandard from the official facebook/zstd release...")
    release = http_get_json(ZSTD_RELEASE_API)
    assets = release.get("assets", [])
    candidates = [a for a in assets if asset_is_windows_x64_zip(a.get("name", ""))]

    if not candidates:
        names = ", ".join(a.get("name", "") for a in assets) or "(no assets listed)"
        raise BootstrapError(
            "Could not identify a Windows x64 ZIP asset in the latest Zstandard "
            f"release. Available assets: {names}\n"
            "Please download a suitable official Windows build manually."
        )

    # Prefer the smallest matching archive. The release may publish multiple
    # Windows x64 variants, and the ZIP generally contains the CLI executable.
    asset = min(candidates, key=lambda a: a.get("size", 2**63 - 1))
    archive = TOOLS_DIR / asset["name"]
    extract_dir = TOOLS_DIR / "zstd-extract"

    download_file(asset["browser_download_url"], archive)

    temp_path: Path | None = None
    try:
        # Some upstream Windows release archives have contained another ZIP.
        # Search nested ZIPs, but extract only the expected executable.
        pending: list[bytes] = [archive.read_bytes()]
        executable_bytes: bytes | None = None
        depth = 0

        while pending and executable_bytes is None and depth < 3:
            depth += 1
            next_pending: list[bytes] = []
            for blob in pending:
                with zipfile.ZipFile(io.BytesIO(blob)) as zf:
                    for info in zf.infolist():
                        if info.is_dir():
                            continue
                        if Path(info.filename).name.lower() == "zstd.exe":
                            executable_bytes = zf.read(info)
                            break
                        if info.filename.lower().endswith(".zip"):
                            next_pending.append(zf.read(info))
                    if executable_bytes is not None:
                        break
            pending = next_pending

        if executable_bytes is None:
            raise BootstrapError(
                f"The downloaded archive {asset['name']} does not contain zstd.exe."
            )

        ZSTD_DIR.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(
            mode="wb", dir=TOOLS_DIR, prefix="zstd-", suffix=".tmp", delete=False
        ) as target:
            target.write(executable_bytes)
            temp_path = Path(target.name)
        temp_path.replace(ZSTD_EXE)
    except (zipfile.BadZipFile, OSError) as exc:
        raise BootstrapError(f"Could not extract zstd.exe: {exc}") from exc
    finally:
        archive.unlink(missing_ok=True)
        if temp_path is not None:
            temp_path.unlink(missing_ok=True)

    if extract_dir.exists():
        shutil.rmtree(extract_dir, ignore_errors=True)

    return ZSTD_EXE.resolve()


def verify_tool(executable: Path, version_args: list[str]) -> str:
    result = run([str(executable), *version_args], check=False, capture=True)
    if result.returncode != 0:
        raise BootstrapError(
            f"Tool verification failed for {executable} "
            f"(exit code {result.returncode}).\n{result.stdout or ''}"
        )
    return (result.stdout or "").strip().splitlines()[0] if result.stdout else "Available"


def main() -> int:
    if platform.system() != "Windows":
        print("ERROR: WinDev Packager bootstrap is supported on Windows only.", file=sys.stderr)
        return 1

    if not PACKAGER_PS1.is_file():
        print(f"ERROR: Packaging script not found: {PACKAGER_PS1}", file=sys.stderr)
        return 1

    TOOLS_DIR.mkdir(parents=True, exist_ok=True)

    try:
        oscdimg = find_oscdimg()
        if oscdimg:
            print(f"OSCDIMG found: {oscdimg}")
        else:
            oscdimg = install_oscdimg()

        zstd = install_zstd()

        print("\nPackaging tools:")
        print(f"  OSCDIMG: {oscdimg}")
        print(f"  Zstandard: {zstd}")

        # Pass resolved executable paths to the PowerShell packager without
        # changing its working-directory assumptions.
        env = os.environ.copy()
        env["WINDEV_OSCDIMG"] = str(oscdimg)
        env["WINDEV_ZSTD"] = str(zstd)

        print("\nStarting WinDev Packager...\n")
        powershell = shutil.which("powershell.exe") or shutil.which("powershell")
        if not powershell:
            raise BootstrapError("Windows PowerShell (powershell.exe) was not found.")

        result = subprocess.run(
            [
                powershell,
                "-NoLogo",
                "-NoProfile",
                "-ExecutionPolicy",
                "Bypass",
                "-File",
                str(PACKAGER_PS1),
            ],
            cwd=str(ROOT),
            env=env,
            check=False,
        )
        return result.returncode

    except BootstrapError as exc:
        print(f"\nERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
