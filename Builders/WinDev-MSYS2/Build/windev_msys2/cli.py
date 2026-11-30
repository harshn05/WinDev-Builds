from __future__ import annotations

import argparse
import json
import shutil
from datetime import datetime
from pathlib import Path

from .config import load_config
from .integration import install_profile_loader
from .installer import download_installer, extract_sfx
from .logging_utils import make_logger
from .manifest import write_manifest
from .process import initialize, install_packages, query_packages, update_system
from .validator import validate


def _find_repo_root(explicit: Path) -> Path:
    root = explicit.resolve()
    if not (root / "WinDev-Base").exists():
        raise RuntimeError(f"WinDev-Base directory not found under repository root: {root}")
    return root


def run(args: argparse.Namespace) -> int:
    build_dir = Path(__file__).resolve().parents[1]
    repo_root = _find_repo_root(args.repo_root)
    config = load_config(build_dir / "config" / "packages.toml")
    output_root = (args.output_root or repo_root / "Build-Output").resolve()

    if args.action == "plan":
        print("WinDev-MSYS2 test build plan")
        print(f"Installer: {config['installer']['version']}")
        print(f"URL:       {config['installer']['url']}")
        print("Packages:")
        for package in config["packages"]:
            print(f"  - {package}")
        print(f"Full system update: {config['build']['update_system']}")
        return 0

    if args.action == "validate":
        source = repo_root / "WinDev-MSYS2"
        if not source.is_dir():
            raise RuntimeError(f"WinDev-MSYS2 source directory not found: {source}")
        validate(source, config["required_paths"], config["packages"])
        print(f"[WinDev] Validation passed: {source}")
        return 0

    if args.action == "clean":
        work = output_root / "Work" / "MSYS2"
        if work.exists():
            shutil.rmtree(work)
            print(f"[WinDev] Removed work directory: {work}")
        else:
            print("[WinDev] No MSYS2 work directory to clean.")
        return 0

    build_id = datetime.now().strftime("%Y%m%d-%H%M%S")
    logger = make_logger(output_root / "Logs" / "WinDev-MSYS2-Build.log")
    downloads = output_root / "Downloads"
    work_parent = output_root / "Work" / "MSYS2" / build_id
    stage_root = output_root / "Staging" / f"WinDev-MSYS2-{build_id}"
    stage_root.mkdir(parents=True, exist_ok=False)
    work_parent.mkdir(parents=True, exist_ok=False)

    logger.info("Starting WinDev-MSYS2 build %s", build_id)
    logger.info("Repository: %s", repo_root)
    logger.info("Staging: %s", stage_root)

    installer_path = downloads / config["installer"]["filename"]
    status, digest = download_installer(
        config["installer"]["url"], installer_path, logger
    )
    msys_work = extract_sfx(installer_path, work_parent, logger)

    if config["build"]["initialize_shell"]:
        initialize(msys_work, logger)
    if config["build"]["update_system"]:
        update_system(msys_work, logger)

    install_packages(msys_work, config["packages"], logger)
    inventory = query_packages(msys_work, logger)

    # Remove downloaded package archives before staging, but preserve pacman's
    # local database under var/lib/pacman.
    if config["build"]["remove_pacman_cache"]:
        cache = msys_work / "var" / "cache" / "pacman" / "pkg"
        if cache.is_dir():
            shutil.rmtree(cache)
            cache.mkdir(parents=True, exist_ok=True)
            logger.info("Removed pacman package cache")

    added_loader = install_profile_loader(msys_work)
    logger.info("WinDev profile loader: %s", "added" if added_loader else "already present")

    validate(msys_work, config["required_paths"], config["packages"])
    for package in config["packages"]:
        if not any(line.split()[0] == package for line in inventory.splitlines() if line.strip()):
            raise RuntimeError(f"Requested package is not installed according to pacman -Q: {package}")

    staged_msys = stage_root / "WinDev-MSYS2"
    shutil.copytree(msys_work, staged_msys)
    manifest_path = write_manifest(
        staged_msys,
        build_id,
        {
            "version": config["installer"]["version"],
            "url": config["installer"]["url"],
            "filename": installer_path.name,
            "download_status": status,
            "sha256": digest,
        },
        config["packages"],
        inventory,
    )

    logger.info("Staged MSYS2: %s", staged_msys)
    logger.info("Manifest: %s", manifest_path)
    logger.info("Build completed. Source WinDev-MSYS2 was not modified.")

    if not args.keep_work:
        shutil.rmtree(work_parent, ignore_errors=True)
    return 0
