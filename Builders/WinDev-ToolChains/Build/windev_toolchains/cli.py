from __future__ import annotations

import json
import logging
import os
import shutil
import sys
import tomllib
from datetime import datetime, timezone
from pathlib import Path

from .archive import extract_7z, extract_tar_zst, find_single_directory, move_directory_contents
from .downloader import download_asset, download_script
from .manifest import write_manifest
from .msvc import build_portable_msvc
from .release import discover_toolchains
from .validator import validate


def _logger(path: Path) -> logging.Logger:
    path.parent.mkdir(parents=True, exist_ok=True)
    logger = logging.getLogger("windev_toolchains")
    logger.setLevel(logging.INFO)
    logger.handlers.clear()
    formatter = logging.Formatter("%(asctime)s %(levelname)s %(message)s")
    file_handler = logging.FileHandler(path, encoding="utf-8")
    stream_handler = logging.StreamHandler()
    file_handler.setFormatter(formatter)
    stream_handler.setFormatter(formatter)
    logger.addHandler(file_handler)
    logger.addHandler(stream_handler)
    return logger


def _load_config(build_dir: Path) -> dict:
    with (build_dir / "config" / "toolchains.toml").open("rb") as stream:
        return tomllib.load(stream)


def _new_build_id(output_root: Path) -> str:
    base = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    candidate = base
    suffix = 1
    while (output_root / "Staging" / f"WinDev-ToolChains-{candidate}").exists():
        candidate = f"{base}-{suffix:02d}"
        suffix += 1
    return candidate


def _copy_module_documentation(source: Path, destination: Path) -> None:
    destination.mkdir(parents=True, exist_ok=True)
    # Only the small module documentation and license-awareness note are
    # carried forward. Existing extracted compiler trees are never copied.
    for name in ("README.md", "accept_license_for_msvc.txt"):
        item = source / name
        if not item.is_file():
            raise RuntimeError(f"Required WinDev-ToolChains documentation is missing: {item}")
        shutil.copy2(item, destination / name)


def _format_asset(asset) -> None:
    print(f"  {asset.component:8}: {asset.version}")
    print(f"    Release : {asset.tag}")
    print(f"    Asset   : {asset.asset_name}")
    print(f"    Size    : {asset.size / (1024 * 1024):.1f} MB")
    print(f"    SHA-256 : {asset.sha256}")
    print(f"    URL     : {asset.asset_url}")


def run(args) -> int:
    if sys.version_info < (3, 12):
        raise RuntimeError(
            "Python 3.12 or later is required. The upstream portable MSVC script uses pathlib.Path.walk()."
        )

    build_dir = Path(__file__).resolve().parents[1]
    repo_root = args.repo_root.resolve()
    config = _load_config(build_dir)
    source = repo_root / config["build"]["source_directory"]
    output_root = (args.output_root or (repo_root / config["build"]["output_directory"])).resolve()

    if args.action == "validate":
        if args.accept_msvc_license:
            raise RuntimeError("--accept-msvc-license applies only to the build action")
        module = (args.module_dir or source).resolve()
        print(json.dumps(validate(module), indent=2))
        return 0

    if args.action == "build":
        if os.name != "nt":
            raise RuntimeError("WinDev-ToolChains must be built on Windows x64 (MSVC extraction uses msiexec).")
        if not source.is_dir():
            raise RuntimeError(f"WinDev-ToolChains source directory not found: {source}")

    llvm, mingw = discover_toolchains(config)
    msvc_config = config["msvc"]

    if args.action == "plan":
        print("WinDev-ToolChains build plan (latest stable upstream releases)")
        _format_asset(llvm)
        _format_asset(mingw)
        print("  MSVC    : portable-msvc.py, Visual Studio channel", args.vs or msvc_config["visual_studio_channel"])
        print("  MSVC host/target: x64 / x64")
        print("  MSVC versions   : latest stable unless explicitly specified")
        if args.accept_msvc_license:
            print("  License         : explicit --accept-msvc-license opt-in; build will pass --accept-license upstream")
            print("  Authorization   : caller must have reviewed the Microsoft terms and be authorized to accept them")
        else:
            print("  License         : upstream interactive Y/N prompt (default); no acceptance flag will be passed")
        print("  Output          :", output_root / "Staging")
        return 0

    build_id = _new_build_id(output_root)
    downloads_root = output_root / "Downloads" / "WinDev-ToolChains"
    work_root = output_root / "Work" / f"WinDev-ToolChains-{build_id}"
    staging_root = output_root / "Staging" / f"WinDev-ToolChains-{build_id}"
    module_stage = staging_root / "WinDev-ToolChains"
    logger = _logger(output_root / "Logs" / f"WinDev-ToolChains-{build_id}.log")
    published = False

    work_root.mkdir(parents=True, exist_ok=False)
    staging_root.mkdir(parents=True, exist_ok=False)
    module_stage.mkdir(parents=True, exist_ok=True)

    try:
        logger.info("Starting WinDev-ToolChains build %s", build_id)
        logger.info("Source: %s", source)
        logger.info("Staging: %s", module_stage)
        _copy_module_documentation(source, module_stage)

        # Resolve the MSVC license decision before downloading the large LLVM
        # and MinGW archives. By default the upstream script asks interactively.
        # The acceptance flag is forwarded only after an explicit CLI opt-in.
        logger.info("[1/4] Preparing portable MSVC and Windows SDK")
        if args.accept_msvc_license:
            logger.warning(
                "Explicit license opt-in: --accept-msvc-license. The upstream script will "
                "receive --accept-license. The caller is responsible for reviewing the "
                "Microsoft terms and confirming authority to accept them."
            )
        else:
            logger.info("MSVC license mode: interactive upstream Y/N prompt")
        msvc_cache = downloads_root / "MSVC"
        script_path, script_hash = download_script(
            msvc_config["script_url"], msvc_cache / "portable-msvc.py", logger
        )
        # Runner is persistent because portable-msvc.py uses a relative
        # `downloads` directory for its own package cache. Its fresh `msvc`
        # output is moved into staging after each successful run.
        runner_dir = msvc_cache / "runner"
        msvc_options = build_portable_msvc(
            script_path,
            runner_dir,
            module_stage / "msvc",
            host=msvc_config["host"],
            target=msvc_config["target"],
            vs=args.vs or msvc_config["visual_studio_channel"],
            msvc_version=args.msvc_version or msvc_config.get("msvc_version", ""),
            sdk_version=args.sdk_version or msvc_config.get("sdk_version", ""),
            accept_license=args.accept_msvc_license,
            logger=logger,
        )

        # Resolve latest releases and download the large archives only after
        # the MSVC license step has completed successfully.
        logger.info("[2/4] Downloading and verifying LLVM and MinGW archives")
        logger.info("LLVM selected: %s (%s)", llvm.tag, llvm.version)
        logger.info("MinGW selected: %s (%s)", mingw.tag, mingw.version)
        llvm_archive, llvm_hash, llvm_status = download_asset(
            llvm, downloads_root / "LLVM", logger
        )
        mingw_archive, mingw_hash, mingw_status = download_asset(
            mingw, downloads_root / "MinGW", logger
        )

        logger.info("[3/4] Extracting LLVM and MinGW")
        llvm_work = work_root / "llvm-extract"
        extract_tar_zst(llvm_archive, llvm_work, repo_root, logger)
        clang_executables = list(llvm_work.rglob("clang.exe"))
        clang_roots = sorted({item.parent.parent for item in clang_executables if item.parent.name.lower() == "bin"})
        if len(clang_roots) != 1:
            raise RuntimeError(
                f"Expected exactly one LLVM release root containing bin\\clang.exe; found {len(clang_roots)}"
            )
        llvm_root = clang_roots[0]
        # All extracted files are moved, not copied, into staged `clang`.
        move_directory_contents(llvm_root, module_stage / "clang")
        shutil.rmtree(llvm_work, ignore_errors=True)

        mingw_work = work_root / "mingw-extract"
        extract_7z(mingw_archive, mingw_work, repo_root, logger)
        mingw_root = find_single_directory(mingw_work, "mingw64")
        shutil.move(str(mingw_root), str(module_stage / "mingw64"))
        shutil.rmtree(mingw_work, ignore_errors=True)

        logger.info("[4/4] Validating all compiler environments")
        validation = validate(module_stage)
        sources = {
            "llvm": {
                "version": llvm.version, "release_tag": llvm.tag,
                "release_url": llvm.release_url, "asset": llvm.asset_name,
                "asset_url": llvm.asset_url, "sha256": llvm_hash,
                "download_status": llvm_status, "published_at": llvm.published_at,
            },
            "mingw": {
                "version": mingw.version, "release_tag": mingw.tag,
                "release_url": mingw.release_url, "asset": mingw.asset_name,
                "asset_url": mingw.asset_url, "sha256": mingw_hash,
                "download_status": mingw_status, "published_at": mingw.published_at,
            },
            "msvc": {
                "script_url": msvc_config["script_url"],
                "script_sha256": script_hash,
                "visual_studio_channel": args.vs or msvc_config["visual_studio_channel"],
                "host": msvc_config["host"], "target": msvc_config["target"],
                **msvc_options,
            },
        }
        manifest_path = write_manifest(
            module_stage,
            build_id,
            sources,
            validation,
            accept_msvc_license=args.accept_msvc_license,
        )
        (staging_root / "BUILD-STATUS.json").write_text(
            json.dumps({
                "build_id": build_id,
                "status": "completed",
                "module": str(module_stage),
                "manifest": str(manifest_path),
            }, indent=2) + "\n",
            encoding="utf-8",
        )
        logger.info("Manifest: %s", manifest_path)
        logger.info("Staged module: %s", module_stage)
        logger.info("Build completed. Source WinDev-ToolChains was not modified.")
        published = True
        return 0
    except Exception:
        logger.exception("WinDev-ToolChains build failed")
        raise
    finally:
        if not args.keep_work and work_root.exists():
            shutil.rmtree(work_root, ignore_errors=True)
        if not published and staging_root.exists():
            shutil.rmtree(staging_root, ignore_errors=True)
