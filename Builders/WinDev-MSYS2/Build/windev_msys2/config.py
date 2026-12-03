from __future__ import annotations

import tomllib
from pathlib import Path, PureWindowsPath


def load_config(path: Path) -> dict:
    with path.open("rb") as stream:
        data = tomllib.load(stream)

    installer = data.get("installer", {})
    build = data.get("build", {})
    packages = data.get("packages", {}).get("names", [])
    validation = data.get("validation", {}).get("required_paths", [])
    minimal_validation = data.get("validation", {}).get("minimal_required_paths", [])

    for key in ("version", "url", "filename"):
        if not installer.get(key):
            raise ValueError(f"Missing installer.{key} in {path}")
    if not packages or not all(isinstance(x, str) and x.strip() for x in packages):
        raise ValueError("packages.names must contain at least one non-empty package name")
    if len(packages) != len(set(packages)):
        raise ValueError("packages.names contains duplicate package names")
    if not validation:
        raise ValueError("validation.required_paths must not be empty")
    if not minimal_validation:
        raise ValueError("validation.minimal_required_paths must not be empty")

    cache_dir = str(build.get("package_cache_dir", "Cache/MSYS2/pkg")).strip()
    cache_path = Path(cache_dir)
    windows_cache_path = PureWindowsPath(cache_dir)
    if (
        not cache_dir
        or cache_path.is_absolute()
        or windows_cache_path.is_absolute()
        or bool(windows_cache_path.drive or windows_cache_path.root)
        or cache_path == Path(".")
        or ".." in cache_path.parts
        or ".." in windows_cache_path.parts
    ):
        raise ValueError("build.package_cache_dir must be a relative path inside Build-Output")

    parallel_downloads = build.get("parallel_downloads", 2)
    if isinstance(parallel_downloads, bool) or not isinstance(parallel_downloads, int) or parallel_downloads < 1:
        raise ValueError("build.parallel_downloads must be a positive integer")

    return {
        "installer": installer,
        "build": {
            "update_system": bool(build.get("update_system", True)),
            "initialize_shell": bool(build.get("initialize_shell", True)),
            "package_cache_dir": cache_dir,
            "parallel_downloads": parallel_downloads,
            "disable_download_timeout": bool(build.get("disable_download_timeout", True)),
        },
        "packages": packages,
        "required_paths": validation,
        "minimal_required_paths": minimal_validation,
    }


def resolve_package_cache_dir(output_root: Path, config: dict) -> Path:
    """Resolve the relative package-cache location inside the selected output root."""
    root = output_root.resolve()
    relative = Path(config["build"]["package_cache_dir"])
    cache_dir = (root / relative).resolve()
    try:
        cache_dir.relative_to(root)
    except ValueError as exc:
        raise ValueError("Package cache must remain inside the selected Build-Output root") from exc
    return cache_dir
