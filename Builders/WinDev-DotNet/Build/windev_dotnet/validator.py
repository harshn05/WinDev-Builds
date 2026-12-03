from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any


class ValidationError(RuntimeError):
    pass


def validate_module(module_dir: Path, run_dotnet: bool = True) -> dict[str, Any]:
    module_dir = module_dir.resolve()
    required_files = [
        "dotnet.exe",
        "LICENSE.txt",
        "ThirdPartyNotices.txt",
        "dnx.cmd",
        "README.md",
        "Build-Manifest.json",
        "NuGet/PackageInventory.json",
    ]
    for relative in required_files:
        if not (module_dir / relative).is_file():
            raise ValidationError(f"Missing required .NET module file: {module_dir / relative}")

    required_dirs = [
        "host/fxr",
        "sdk",
        "packs/Microsoft.NETCore.App.Ref",
        "packs/Microsoft.NETCore.App.Host.win-x64",
        "shared/Microsoft.NETCore.App",
        "NuGet/Packages",
        "NuGet/HttpCache",
        "NuGet/PluginsCache",
    ]
    for relative in required_dirs:
        path = module_dir / relative
        if not path.is_dir():
            raise ValidationError(f"Missing required .NET module directory: {path}")
        if relative in ("host/fxr", "sdk", "packs/Microsoft.NETCore.App.Ref", "shared/Microsoft.NETCore.App") and not any(path.iterdir()):
            raise ValidationError(f"Required .NET module directory is empty: {path}")

    try:
        inventory = json.loads((module_dir / "NuGet/PackageInventory.json").read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValidationError(f"Invalid NuGet package inventory: {exc}") from exc
    packages = inventory.get("packages", [])
    if not isinstance(packages, list):
        raise ValidationError("NuGet package inventory 'packages' field must be a list.")
    build_mode = inventory.get("build_mode", "full")
    if build_mode not in ("minimal", "full"):
        raise ValidationError(f"Unsupported NuGet inventory build mode: {build_mode!r}")
    if build_mode == "full" and not packages:
        raise ValidationError("Full-mode NuGet package inventory is empty.")
    if build_mode == "minimal":
        package_dirs = [path for path in (module_dir / "NuGet/Packages").iterdir() if path.is_dir()]
        if packages or package_dirs:
            raise ValidationError("Minimal-mode NuGet Packages directory must not contain installed packages.")

    for package in packages:
        package_path = module_dir / "NuGet/Packages" / package["id"].lower() / package["version"].lower()
        if not package_path.is_dir():
            raise ValidationError(f"NuGet package folder is missing: {package_path}")
        if not any(package_path.glob("*.nupkg")):
            raise ValidationError(f"NuGet package archive is missing from: {package_path}")

    sdk_dirs = sorted(path.name for path in (module_dir / "sdk").iterdir() if path.is_dir())
    sdk_version = inventory.get("sdk_version")
    if not sdk_version or sdk_version not in sdk_dirs:
        raise ValidationError(f"SDK version {sdk_version!r} is not present under {module_dir / 'sdk'}")

    dotnet_version = None
    if run_dotnet:
        try:
            result = subprocess.run(
                [str(module_dir / "dotnet.exe"), "--version"],
                cwd=module_dir,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=45,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise ValidationError(f"Could not execute the portable dotnet.exe: {exc}") from exc
        if result.returncode != 0:
            raise ValidationError(f"dotnet --version failed: {result.stdout}\n{result.stderr}")
        dotnet_version = result.stdout.strip().splitlines()[-1] if result.stdout.strip() else ""
        if dotnet_version != sdk_version:
            raise ValidationError(f"dotnet --version returned {dotnet_version!r}, expected {sdk_version!r}")

    return {
        "module_dir": str(module_dir),
        "sdk_version": sdk_version,
        "dotnet_version": dotnet_version,
        "package_count": len(packages),
        "build_mode": build_mode,
        "validated": True,
    }
