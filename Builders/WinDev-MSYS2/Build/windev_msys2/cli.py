from __future__ import annotations

import json
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

from .build_state import (
    BuildLock, cleanup_build_artifacts, clean_incomplete_builds,
    write_build_status, write_staging_status,
)
from .config import load_config, resolve_package_cache_dir
from .integration import install_profile_loader
from .installer import download_installer, extract_sfx
from .itk_patches import apply_itk_hdf5_patches
from .itk_runtime import ensure_itk_runtime_dll
from .logging_utils import make_logger
from .manifest import write_manifest
from .pacman_config import temporary_pacman_config
from .process import initialize, install_packages, query_packages, update_system
from .validator import validate



def _write_third_party_notices(
    *, repo_root: Path, candidate_msys: Path, build_id: str,
    manifest_path: Path, logger,
) -> None:
    """Generate third-party notices inside the unpublished MSYS2 candidate."""
    notices_source = repo_root / "ThirdPartyNotices"
    if not notices_source.is_dir():
        raise FileNotFoundError(f"ThirdPartyNotices foundation not found: {notices_source}")

    notices_path = str(notices_source.resolve())
    if notices_path not in sys.path:
        sys.path.insert(0, notices_path)

    from adapters.msys2 import discover as discover_msys2
    from engine.license_discovery import collect_legal_files
    from engine.models import ComponentInventory
    from engine.report import write_inventory_reports

    with manifest_path.open("r", encoding="utf-8") as stream:
        manifest = json.load(stream)
    build_mode = manifest.get("build_mode")
    if build_mode not in ("minimal", "full"):
        raise ValueError(f"Invalid WinDev-MSYS2 manifest build_mode: {build_mode!r}")

    components = discover_msys2(candidate_msys, manifest_path)
    output_dir = candidate_msys / "ThirdPartyNotices"
    collected = collect_legal_files(candidate_msys, output_dir)
    inventory = ComponentInventory(
        module="WinDev-MSYS2",
        build_id=build_id,
        build_mode=build_mode,
        generated_at_utc=datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z"),
        components=tuple(components),
        inventory_source="staged-payload",
    )
    json_path, markdown_path = write_inventory_reports(
        inventory, output_dir, collected_legal_files=collected,
        schema_path=notices_source / "schemas" / "component-inventory.schema.json",
    )
    logger.info(
        "Third-party notices generated: %d component(s), %d legal file(s)",
        len(components), len(collected),
    )
    logger.info("Inventory: %s", json_path)
    logger.info("Notices: %s", markdown_path)


def _find_repo_root(explicit: Path) -> Path:
    root = explicit.resolve()
    if not (root / "WinDev-Base").exists():
        raise RuntimeError(f"WinDev-Base directory not found under repository root: {root}")
    return root


def _new_build_id(output_root: Path) -> str:
    base = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S-%f")
    candidate, suffix = base, 1
    while (
        (output_root / "Staging" / f"WinDev-MSYS2-{candidate}").exists()
        or (output_root / "Build-Status" / f"WinDev-MSYS2-{candidate}.json").exists()
    ):
        candidate = f"{base}-{suffix:02d}"
        suffix += 1
    return candidate


def _installed_package_version(inventory: str, package_name: str) -> str | None:
    prefix = package_name + " "
    for line in inventory.splitlines():
        if line.startswith(prefix):
            return line[len(prefix):].strip() or None
    return None


def run(args) -> int:
    build_dir = Path(__file__).resolve().parents[1]
    repo_root = _find_repo_root(args.repo_root)
    config = load_config(build_dir / "config" / "packages.toml")
    output_root = (args.output_root or repo_root / "Build-Output").resolve()
    cache_dir = resolve_package_cache_dir(output_root, config)

    if args.action == "plan":
        print("WinDev-MSYS2 build plan")
        print(f"Installer: {config['installer']['version']}")
        print(f"URL:       {config['installer']['url']}")
        selected_packages = config["packages"] if args.full else []
        print(f"Build mode:                {'full' if args.full else 'minimal'}")
        print(f"Requested package targets: {len(selected_packages)}")
        print(f"Persistent pacman cache:   {cache_dir}")
        print(f"Parallel downloads:        {config['build']['parallel_downloads']}")
        print(f"Disable download timeout:  {config['build']['disable_download_timeout']}")
        if args.full:
            print("Packages:")
            for package in selected_packages:
                print(f"  - {package}")
            print("WinDev /etc/profile:        YES (profile loader)")
            print("Full integrations:         enabled")
        else:
            print("Package installation:      skipped (use --full)")
            print("ITK/HDF5 patches:           skipped")
            print("MINC2 runtime correction:   skipped")
            print("WinDev /etc/profile:        YES (profile loader)")
            print("Full integrations:         disabled")
        print(f"System update:              {config['build']['update_system']} (two passes)")
        return 0

    if args.action == "validate":
        source = repo_root / "WinDev-MSYS2"
        if not source.is_dir():
            raise RuntimeError(f"WinDev-MSYS2 source directory not found: {source}")
        required_paths = config["required_paths"] if args.full else config["minimal_required_paths"]
        validate(source, required_paths, config["packages"] if args.full else [])
        print(f"[WinDev] {'Full' if args.full else 'Minimal'} validation passed: {source}")
        return 0

    if args.action == "clean":
        with BuildLock(output_root):
            print("[WinDev] Cleaning abandoned MSYS2 build artifacts.")
            removed = clean_incomplete_builds(output_root)
            for path in removed:
                print(f"[WinDev] Removed: {path}")
            if not removed:
                print("[WinDev] No abandoned MSYS2 build artifacts found.")
            print("[WinDev] Completed staging builds, pacman cache, downloads, logs, status history, and --keep-work directories were preserved.")
        return 0

    with BuildLock(output_root):
        return _run_build(args, repo_root, config, output_root, cache_dir)


def _run_build(args, repo_root: Path, config: dict, output_root: Path, cache_dir: Path) -> int:
    build_id = _new_build_id(output_root)
    started_at = datetime.now(timezone.utc).isoformat()
    log_path = output_root / "Logs" / f"WinDev-MSYS2-{build_id}.log"
    logger = make_logger(log_path)
    downloads = output_root / "Downloads"
    work_parent = output_root / "Work" / "MSYS2" / build_id
    staging_parent = output_root / "Staging"
    final_stage = staging_parent / f"WinDev-MSYS2-{build_id}"
    temporary_stage = staging_parent / f".WinDev-MSYS2-{build_id}.building"
    published = False

    try:
        write_build_status(
            output_root, build_id, "building", started_at_utc=started_at,
            staging_path=str(final_stage), work_path=str(work_parent),
            log_path=str(log_path), keep_work=args.keep_work,
        )
        downloads.mkdir(parents=True, exist_ok=True)
        work_parent.mkdir(parents=True, exist_ok=False)
        staging_parent.mkdir(parents=True, exist_ok=True)
        cache_dir.mkdir(parents=True, exist_ok=True)
        logger.info("Starting WinDev-MSYS2 build %s", build_id)
        logger.info("Repository: %s", repo_root)
        logger.info("Persistent pacman cache: %s", cache_dir)
        logger.info("Temporary staging: %s", temporary_stage)
        logger.info("Final staging: %s", final_stage)

        installer_path = downloads / config["installer"]["filename"]
        download_status, digest = download_installer(config["installer"]["url"], installer_path, logger)
        msys_work = extract_sfx(installer_path, work_parent, logger)

        # Keep the cache path and download tuning active for every pacman
        # operation, including the two system-update passes. Restore the exact
        # stock config before staging so no machine-specific path is embedded.
        with temporary_pacman_config(
            msys_work,
            cache_dir,
            parallel_downloads=config["build"]["parallel_downloads"],
            disable_download_timeout=config["build"]["disable_download_timeout"],
        ):
            logger.info(
                "Pacman download settings: ParallelDownloads=%d, DisableDownloadTimeout=%s",
                config["build"]["parallel_downloads"],
                config["build"]["disable_download_timeout"],
            )
            if config["build"]["initialize_shell"]:
                initialize(msys_work, logger)
            if config["build"]["update_system"]:
                update_system(msys_work, logger)

            selected_packages = config["packages"] if args.full else []
            if args.full:
                install_packages(msys_work, selected_packages, logger)
            inventory = query_packages(msys_work, logger)

        itk_patch_result = {"status": "skipped", "reason": "minimal build"} 
        itk_runtime_dll_result = {"status": "skipped", "reason": "minimal build"}
        if args.full:
            # ITK exports HDF5 library names that do not match MSYS2 UCRT64.
            itk_version = _installed_package_version(
                inventory, "mingw-w64-ucrt-x86_64-itk"
            )
            itk_patch_result = apply_itk_hdf5_patches(
                msys_work, logger, itk_package_version=itk_version,
            )
            # Preserve the package DLL and provide a verified UCRT64/bin copy.
            itk_runtime_dll_result = ensure_itk_runtime_dll(msys_work, logger)

        added_loader = install_profile_loader(msys_work)
        logger.info("WinDev /etc/profile loader: %s", "added" if added_loader else "already present")

        required_paths = config["required_paths"] if args.full else config["minimal_required_paths"]
        validate(msys_work, required_paths, selected_packages)
        installed_names = {
            parts[0] for line in inventory.splitlines()
            if (parts := line.split())
        }
        for package in selected_packages:
            if package not in installed_names:
                raise RuntimeError(f"Requested package is not installed according to pacman -Q: {package}")

        temporary_stage.mkdir(parents=True, exist_ok=False)
        staged_msys = temporary_stage / "WinDev-MSYS2"
        shutil.copytree(msys_work, staged_msys)
        if args.full:
            staged_itk_runtime_result = ensure_itk_runtime_dll(staged_msys, logger)
            itk_runtime_dll_result["staging_verification"] = staged_itk_runtime_result["status"]
        manifest_path = write_manifest(
            staged_msys, build_id,
            {
                "version": config["installer"]["version"],
                "url": config["installer"]["url"],
                "filename": installer_path.name,
                "download_status": download_status,
                "sha256": digest,
            },
            selected_packages, inventory,
            build_mode="full" if args.full else "minimal",
            build_settings={
                "build_mode": "full" if args.full else "minimal",
                "package_cache_dir": config["build"]["package_cache_dir"].replace("\\", "/"),
                "parallel_downloads": config["build"]["parallel_downloads"],
                "disable_download_timeout": config["build"]["disable_download_timeout"],
                "itk_hdf5_patches": itk_patch_result,
                "itk_runtime_dll": itk_runtime_dll_result,
                "windev_profile_loader": {
                    "status": "added" if added_loader else "already_present",
                    "target": "/etc/profile",
                },
            },
        )
        validate(staged_msys, required_paths, selected_packages)
        logger.info("Generating third-party notices in candidate payload")
        _write_third_party_notices(
            repo_root=repo_root, candidate_msys=staged_msys,
            build_id=build_id, manifest_path=manifest_path, logger=logger,
        )
        write_staging_status(temporary_stage, build_id)

        temporary_stage.replace(final_stage)
        published = True
        write_build_status(
            output_root, build_id, "completed", started_at_utc=started_at,
            staging_path=str(final_stage), work_path=str(work_parent),
            log_path=str(log_path), keep_work=args.keep_work,
        )
        logger.info("Staged MSYS2: %s", final_stage / "WinDev-MSYS2")
        logger.info("Manifest: %s", final_stage / "WinDev-MSYS2" / manifest_path.name)
        logger.info("Persistent pacman cache retained: %s", cache_dir)
        logger.info("Build completed. Source WinDev-MSYS2 was not modified.")
        return 0

    except KeyboardInterrupt:
        logger.warning("Build cancelled by user.")
        cleanup_build_artifacts(temporary_stage, final_stage, work_parent,
                                keep_work=args.keep_work, published=published)
        write_build_status(
            output_root, build_id, "cancelled", started_at_utc=started_at,
            staging_path=str(final_stage), work_path=str(work_parent),
            log_path=str(log_path), keep_work=args.keep_work,
            error="Cancelled by user (Ctrl+C).",
        )
        raise
    except Exception as exc:
        logger.exception("Build failed: %s", exc)
        cleanup_build_artifacts(temporary_stage, final_stage, work_parent,
                                keep_work=args.keep_work, published=published)
        write_build_status(
            output_root, build_id, "failed", started_at_utc=started_at,
            staging_path=str(final_stage), work_path=str(work_parent),
            log_path=str(log_path), keep_work=args.keep_work,
            error=f"{type(exc).__name__}: {exc}",
        )
        raise
    finally:
        if not args.keep_work and work_parent.exists():
            shutil.rmtree(work_parent, ignore_errors=True)
