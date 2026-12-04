from __future__ import annotations

import concurrent.futures
import shutil
from pathlib import Path

from .archive import find_seven_zip
from .build_state import (
    BuildLock,
    build_status_payload,
    new_build_id,
    publish_staging,
    utc_now,
    write_build_status,
    write_staging_status,
)
from .config import load_config
from .downloader import download_one
from .installer import install_package
from .logger import create_logger
from .manifest import write_manifest
from .models import ResolvedPackage
from .validator import validate_base, audit_tools_inventory
from .vscode_extensions import (
    freeze_extensions,
    install_frozen_extensions,
    cleanup_vscode_build_artifacts,
)


MODULE = "WinDev-Base"


def select_packages(packages, *, full: bool):
    """Return enabled packages for minimal (required-only) or full builds."""
    return [
        package for package in packages
        if package.enabled and (full or package.required)
    ]


def _status(
    *,
    build_id: str,
    state: str,
    started_at: str,
    output_root: Path,
    final_root: Path,
    log_path: Path,
    error: str | None = None,
    validation: dict | None = None,
    manifest_path: Path | None = None,
) -> dict:
    return build_status_payload(
        MODULE,
        build_id,
        state,
        started_at_utc=started_at,
        staging_path=str(final_root.relative_to(output_root)),
        module_path=str((final_root / MODULE).relative_to(output_root)),
        manifest_path=(str(manifest_path.relative_to(output_root)) if manifest_path else None),
        log_path=str(log_path.relative_to(output_root)),
        validation=validation or {"status": "not_run"},
        error=error,
    )


def _run_build(args, *, build_dir: Path, repo_root: Path, output_root: Path,
               source_base: Path, packages, required_directories, logger,
               log_path: Path) -> int:
    staging_parent = output_root / "Staging"
    downloads_root = output_root / "Downloads"
    work_root = output_root / "Work"
    staging_parent.mkdir(parents=True, exist_ok=True)
    downloads_root.mkdir(parents=True, exist_ok=True)
    work_root.mkdir(parents=True, exist_ok=True)

    # The lock covers candidate creation, build, validation and publication.
    with BuildLock(output_root, MODULE):
        build_id = new_build_id()
        started_at = utc_now()
        candidate_root = staging_parent / f".{MODULE}-{build_id}.building"
        final_root = staging_parent / f"{MODULE}-{build_id}"
        candidate_base = candidate_root / MODULE
        candidate_root.mkdir(parents=False, exist_ok=False)

        try:
            initial = _status(
                build_id=build_id,
                state="building",
                started_at=started_at,
                output_root=output_root,
                final_root=final_root,
                log_path=log_path,
            )
            write_staging_status(candidate_root, initial)
            write_build_status(output_root, initial)

            logger.info("Starting %s build %s", MODULE, build_id)
            logger.info("Source: %s", source_base)
            logger.info("Candidate: %s", candidate_base)

            logger.info("[1/7] Copying existing WinDev-Base to candidate staging")
            shutil.copytree(source_base, candidate_base, dirs_exist_ok=True)

            selected_packages = select_packages(packages, full=getattr(args, "full", False))
            results: list[ResolvedPackage] = []
            full_mode = getattr(args, "full", False)
            mode = "full" if full_mode else "minimal"
            logger.info(
                "[2/7] Resolving and downloading %d %s packages (parallel)",
                len(selected_packages),
                mode,
            )

            with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, args.jobs)) as pool:
                future_map = {
                    pool.submit(download_one, package, downloads_root): package
                    for package in selected_packages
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
                        results.append(ResolvedPackage(
                            package=package,
                            version="unknown",
                            url="",
                            asset_name="",
                            status="Failed",
                            error=str(exc),
                        ))
                        logger.error("Download failed for %s: %s", package.name, exc)

            logger.info("[3/7] Installing downloaded packages into candidate staging")
            seven_zip = find_seven_zip(source_base, candidate_base, build_dir)
            if seven_zip:
                logger.info("7-Zip: %s", seven_zip)
            else:
                logger.warning("7-Zip not found. Optional ConEmu archive update will be skipped.")

            install_order = sorted(results, key=lambda item: (item.package.name != "seven_zip", item.package.name))
            for result in install_order:
                if result.status not in {"Downloaded", "Cached"}:
                    continue
                try:
                    install_package(result, candidate_base, work_root, seven_zip)
                    if result.package.name == "seven_zip":
                        seven_zip = find_seven_zip(candidate_base, source_base, build_dir)
                        logger.info("Bootstrapped 7-Zip: %s", seven_zip or "not found")
                    result.status = "Installed"
                    logger.info("Installed %-20s %s", result.package.name, result.version)
                except Exception as exc:
                    result.status = "Failed"
                    result.error = str(exc)
                    logger.error("Installation failed for %s: %s", result.package.name, exc)

            logger.info("[4/7] Installing frozen VS Code extensions")
            vscode_dir = candidate_base / "_Tools" / "vscode"
            frozen_dir = vscode_dir / "frozen-extensions"
            if (frozen_dir / "extensions.lock.json").is_file():
                try:
                    count = install_frozen_extensions(vscode_dir, frozen_dir)
                    logger.info("Installed %d frozen VS Code extensions", count)
                except Exception as exc:
                    logger.error("Frozen VS Code extension installation failed: %s", exc)
                    vscode_package = next((p for p in packages if p.name == "vscode"), packages[0])
                    results.append(ResolvedPackage(
                        package=vscode_package,
                        version="locked",
                        url="",
                        asset_name="frozen-extensions",
                        status="Failed",
                        error=str(exc),
                    ))
            else:
                logger.info("No frozen VS Code lock found; skipping extension installation.")

            try:
                cleanup_vscode_build_artifacts(vscode_dir, frozen_dir)
                logger.info("VS Code cleanup verified: no VSIX installers or empty data directory")
            except Exception as exc:
                logger.error("VS Code cleanup verification failed: %s", exc)
                vscode_package = next((p for p in packages if p.name == "vscode"), packages[0])
                results.append(ResolvedPackage(
                    package=vscode_package,
                    version="cleanup",
                    url="",
                    asset_name="vscode-cleanup",
                    status="Failed",
                    error=str(exc),
                ))

            logger.info("[5/7] Validating candidate WinDev-Base")
            validate_base(candidate_base, required_directories, source_base)

            logger.info("[6/7] Auditing README _Tools inventory")
            inventory = audit_tools_inventory(candidate_base / "_Tools")
            for category, entries in inventory.items():
                if entries:
                    logger.warning("%s (%d): %s", category, len(entries), ", ".join(entries))
                else:
                    logger.info("%s: complete", category)

            failures = [item for item in results if item.status != "Installed"]
            required_failures = [item for item in failures if item.package.required]
            if args.include_optional:
                required_failures = failures
            final_state = "failed" if required_failures else "completed"

            logger.info("[7/7] Writing build manifest")
            manifest_path = write_manifest(
                candidate_base,
                build_id,
                results,
                source_base,
                inventory,
                build_status=final_state,
            )

            if failures:
                logger.warning("%d package(s) were not installed; see manifest.", len(failures))
                for item in failures:
                    logger.warning("  %s: %s", item.package.name, item.error)

            if required_failures:
                error = "Required package failures: " + ", ".join(
                    item.package.name for item in required_failures
                )
                logger.error("Build finished with package failures; candidate will not be published.")
                failed = _status(
                    build_id=build_id,
                    state="failed",
                    started_at=started_at,
                    output_root=output_root,
                    final_root=final_root,
                    log_path=log_path,
                    error=error,
                    validation={"status": "passed"},
                )
                write_staging_status(candidate_root, failed)
                write_build_status(output_root, failed)
                if not getattr(args, "keep_work", False):
                    shutil.rmtree(candidate_root, ignore_errors=True)
                else:
                    logger.warning("Diagnostic candidate preserved: %s", candidate_root)
                return 10

            completed = _status(
                build_id=build_id,
                state="completed",
                started_at=started_at,
                output_root=output_root,
                final_root=final_root,
                log_path=log_path,
                validation={"status": "passed"},
                manifest_path=final_root / MODULE / "Build-Manifest.json",
            )
            write_staging_status(candidate_root, completed)
            published = publish_staging(candidate_root, final_root)
            try:
                write_build_status(output_root, completed)
            except Exception:
                # Never leave a deployable-looking output without its history record.
                shutil.rmtree(published, ignore_errors=True)
                raise

            logger.info("Build completed and published: %s", published / MODULE)
            logger.info("Original WinDev-Base was not modified.")
            return 0

        except KeyboardInterrupt:
            cancelled = _status(
                build_id=build_id,
                state="cancelled",
                started_at=started_at,
                output_root=output_root,
                final_root=final_root,
                log_path=log_path,
                error="Build cancelled by user.",
            )
            try:
                write_build_status(output_root, cancelled)
            finally:
                if not getattr(args, "keep_work", False):
                    shutil.rmtree(candidate_root, ignore_errors=True)
                else:
                    logger.warning("Diagnostic candidate preserved: %s", candidate_root)
            raise
        except Exception as exc:
            failed = _status(
                build_id=build_id,
                state="failed",
                started_at=started_at,
                output_root=output_root,
                final_root=final_root,
                log_path=log_path,
                error=f"{type(exc).__name__}: {exc}",
            )
            try:
                write_build_status(output_root, failed)
            finally:
                if not getattr(args, "keep_work", False):
                    shutil.rmtree(candidate_root, ignore_errors=True)
                else:
                    logger.warning("Diagnostic candidate preserved: %s", candidate_root)
            raise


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
        full_mode = getattr(args, "full", False)
        mode = "full" if full_mode else "minimal"
        print(f"WinDev-Base package plan ({mode} mode, latest upstream releases)")
        for package in packages:
            selected = package.enabled and (full_mode or package.required)
            selection = "selected" if selected else "skipped"
            state = "enabled" if package.enabled else "disabled"
            requirement = "required" if package.required else "optional"
            print(
                f"  {package.name:22} {selection:8} {state:8} "
                f"{requirement:8} {package.source}"
            )
        print("\nREADME-defined _Tools program folders and standalone executables are")
        print("configured where a verified Windows release asset is available.")
        print("Wrappers, _Toolchains, MSYS2 collection and custom settings are preserved.")
        return 0

    if args.action == "freeze-vscode":
        frozen_dir = source_base / "_Tools" / "vscode" / "frozen-extensions"
        vscode_cache = output_root / "Cache" / "VSCode"
        lock = freeze_extensions(frozen_dir, cache_dir=vscode_cache)
        print(f"[WinDev] Frozen {len(lock['extensions'])} VS Code extensions in {frozen_dir}")
        print(f"[WinDev] VS Code extension cache: {vscode_cache}")
        return 0

    if args.action == "validate":
        validate_base(source_base, required_directories, source_base)
        logger.info("Source WinDev-Base validation passed: %s", source_base)
        return 0

    if not source_base.is_dir():
        raise RuntimeError(f"WinDev-Base source directory not found: {source_base}")

    return _run_build(
        args,
        build_dir=build_dir,
        repo_root=repo_root,
        output_root=output_root,
        source_base=source_base,
        packages=packages,
        required_directories=required_directories,
        logger=logger,
        log_path=log_path,
    )
