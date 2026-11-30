from __future__ import annotations

import concurrent.futures
import shutil
from datetime import datetime
from pathlib import Path

from .config import load_config
from .archive import find_seven_zip
from .downloader import download_one
from .installer import install_package
from .logger import create_logger
from .manifest import write_manifest
from .models import ResolvedPackage
from .validator import validate_base, audit_tools_inventory
from .vscode_extensions import (
    freeze_extensions, install_frozen_extensions, cleanup_vscode_build_artifacts,
)


def run(args) -> int:
    build_dir = Path(__file__).resolve().parents[1]
    repo_root = args.repo_root.resolve()
    source_base = repo_root / "WinDev-Base"
    output_root = (args.output_root or (repo_root / "Build-Output")).resolve()
    config_path = build_dir / "config" / "packages.toml"

    packages, required_directories = load_config(config_path)
    log_path = output_root / "Logs" / "Build.log"
    logger = create_logger(log_path)

    if args.action == "plan":
        print("WinDev-Base package plan (latest upstream releases)")
        for package in packages:
            state = "enabled" if package.enabled else "disabled"
            requirement = "required" if package.required else "optional"
            print(f"  {package.name:22} {state:8} {requirement:8} {package.source}")
        print("\nREADME-defined _Tools program folders and standalone executables are")
        print("configured where a verified Windows release asset is available.")
        print("Wrappers, _Toolchains, MSYS2 collection and custom settings are preserved.")
        return 0

    if args.action == "freeze-vscode":
        frozen_dir = source_base / "_Tools" / "vscode" / "frozen-extensions"
        lock = freeze_extensions(frozen_dir)
        print(f"[WinDev] Frozen {len(lock['extensions'])} VS Code extensions in {frozen_dir}")
        return 0

    if args.action == "validate":
        validate_base(source_base, required_directories, source_base)
        logger.info("Source WinDev-Base validation passed: %s", source_base)
        return 0

    if not source_base.is_dir():
        raise RuntimeError(f"WinDev-Base source directory not found: {source_base}")

    build_id = datetime.now().strftime("%Y%m%d-%H%M%S")
    staging_root = output_root / "Staging" / f"WinDev-Base-{build_id}"
    staging_base = staging_root / "WinDev-Base"
    downloads_root = output_root / "Downloads"
    work_root = output_root / "Work"
    staging_root.mkdir(parents=True, exist_ok=False)
    downloads_root.mkdir(parents=True, exist_ok=True)
    work_root.mkdir(parents=True, exist_ok=True)

    logger.info("Starting WinDev-Base build %s", build_id)
    logger.info("Source: %s", source_base)
    logger.info("Staging: %s", staging_base)

    logger.info("[1/5] Copying existing WinDev-Base to staging")
    shutil.copytree(source_base, staging_base, dirs_exist_ok=True)

    enabled = [item for item in packages if item.enabled]
    results: list[ResolvedPackage] = []
    logger.info("[2/5] Resolving and downloading %d packages (parallel)", len(enabled))

    with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, args.jobs)) as pool:
        future_map = {
            pool.submit(download_one, package, downloads_root): package
            for package in enabled
        }
        for future in concurrent.futures.as_completed(future_map):
            package = future_map[future]
            try:
                result = future.result()
                results.append(result)
                if result.status == "Cached":
                    logger.info("Cache hit %-20s %s", package.name, result.version)
                else:
                    logger.info("Downloaded %-20s %s", package.name, result.version)
            except Exception as exc:
                result = ResolvedPackage(
                    package=package,
                    version="unknown",
                    url="",
                    asset_name="",
                    status="Failed",
                    error=str(exc),
                )
                results.append(result)
                logger.error("Download failed for %s: %s", package.name, exc)

    logger.info("[3/5] Installing downloaded packages into staging")
    seven_zip = find_seven_zip(source_base, staging_base, build_dir)
    if seven_zip:
        logger.info("7-Zip: %s", seven_zip)
    else:
        logger.warning("7-Zip not found. Optional ConEmu archive update will be skipped.")
    # Bootstrap the portable 7-Zip CLI before packages that require 7z/RAR/SFX extraction.
    install_order = sorted(results, key=lambda item: (item.package.name != "seven_zip", item.package.name))
    for result in install_order:
        if result.status not in {"Downloaded", "Cached"}:
            continue
        try:
            install_package(result, staging_base, work_root, seven_zip)
            if result.package.name == "seven_zip":
                seven_zip = find_seven_zip(staging_base, source_base, build_dir)
                logger.info("Bootstrapped 7-Zip: %s", seven_zip or "not found")
            result.status = "Installed"
            logger.info("Installed %-20s %s", result.package.name, result.version)
        except Exception as exc:
            result.status = "Failed"
            result.error = str(exc)
            logger.error("Installation failed for %s: %s", result.package.name, exc)

    logger.info("[4/6] Installing frozen VS Code extensions")
    vscode_dir = staging_base / "_Tools" / "vscode"
    frozen_dir = vscode_dir / "frozen-extensions"
    if (frozen_dir / "extensions.lock.json").is_file():
        try:
            count = install_frozen_extensions(vscode_dir, frozen_dir)
            logger.info("Installed %d frozen VS Code extensions", count)
        except Exception as exc:
            logger.error("Frozen VS Code extension installation failed: %s", exc)
            results.append(ResolvedPackage(
                package=next((p for p in packages if p.name == "vscode"), packages[0]),
                version="locked",
                url="",
                asset_name="frozen-extensions",
                status="Failed",
                error=str(exc),
            ))
    else:
        logger.info("No frozen VS Code lock found; skipping extension installation.")

    # Final postcondition after package installation: the portable VS Code
    # tree must not contain VSIX installers or an empty data directory.
    try:
        cleanup_vscode_build_artifacts(vscode_dir, frozen_dir)
        logger.info("VS Code cleanup verified: no VSIX installers or empty data directory")
    except Exception as exc:
        logger.error("VS Code cleanup verification failed: %s", exc)
        results.append(ResolvedPackage(
            package=next((p for p in packages if p.name == "vscode"), packages[0]),
            version="cleanup",
            url="",
            asset_name="vscode-cleanup",
            status="Failed",
            error=str(exc),
        ))

    logger.info("[5/6] Validating staged WinDev-Base")
    validate_base(staging_base, required_directories, source_base)

    logger.info("[6/7] Auditing README _Tools inventory")
    inventory = audit_tools_inventory(staging_base / "_Tools")
    for category, entries in inventory.items():
        if entries:
            logger.warning("%s (%d): %s", category, len(entries), ", ".join(entries))
        else:
            logger.info("%s: complete", category)

    logger.info("[7/7] Writing build manifest")
    manifest_path = write_manifest(staging_base, build_id, results, source_base, inventory)

    failures = [item for item in results if item.status != "Installed"]
    required_failures = [item for item in failures if item.package.required]
    if args.include_optional:
        required_failures = failures

    logger.info("Manifest: %s", manifest_path)
    logger.info("Build staging completed: %s", staging_base)
    if failures:
        logger.warning("%d package(s) were not installed; see manifest.", len(failures))
        for item in failures:
            logger.warning("  %s: %s", item.package.name, item.error)
    if required_failures:
        logger.error("Build finished with package failures.")
        return 10

    logger.info("Build completed. Original WinDev-Base was not modified.")
    return 0
