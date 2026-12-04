from __future__ import annotations

import json
import logging
import os
import shutil
import sys
import tomllib
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath

from .archive import extract_7z, extract_tar_zst, find_single_directory, move_directory_contents
from .build_state import (
    BuildLock, cleanup_build_artifacts, clean_incomplete_builds,
    new_build_id, write_build_status, write_staging_status,
)
from .downloader import download_asset, download_script
from .manifest import write_manifest
from .msvc import build_portable_msvc
from .release import discover_llvm, discover_mingw
from .validator import validate

MODULE = "WinDev-ToolChains"


def _write_third_party_notices(
    *, repo_root: Path, candidate_toolchains: Path, build_id: str,
    manifest_path: Path, logger,
) -> None:
    """Generate third-party notices inside the unpublished ToolChains candidate."""
    notices_source = repo_root / "ThirdPartyNotices"
    if not notices_source.is_dir():
        raise FileNotFoundError(f"ThirdPartyNotices foundation not found: {notices_source}")

    notices_path = str(notices_source.resolve())
    if notices_path not in sys.path:
        sys.path.insert(0, notices_path)

    from adapters.toolchains import discover as discover_toolchains
    from engine.license_discovery import collect_legal_files
    from engine.models import ComponentInventory
    from engine.report import write_inventory_reports

    with manifest_path.open("r", encoding="utf-8") as stream:
        manifest = json.load(stream)
    build_mode = manifest.get("build_mode")
    if build_mode not in ("minimal", "full"):
        raise ValueError(f"Invalid WinDev-ToolChains manifest build_mode: {build_mode!r}")

    components = discover_toolchains(candidate_toolchains, manifest_path)
    output_dir = candidate_toolchains / "ThirdPartyNotices"
    collected = collect_legal_files(candidate_toolchains, output_dir)
    inventory = ComponentInventory(
        module=MODULE,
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


def _logger(path: Path) -> logging.Logger:
    path.parent.mkdir(parents=True, exist_ok=True)
    logger = logging.getLogger("windev_toolchains")
    logger.setLevel(logging.INFO)
    for handler in logger.handlers[:]:
        handler.close()
        logger.removeHandler(handler)
    formatter = logging.Formatter("%(asctime)s %(levelname)s %(message)s")
    file_handler = logging.FileHandler(path, encoding="utf-8")
    stream_handler = logging.StreamHandler()
    file_handler.setFormatter(formatter)
    stream_handler.setFormatter(formatter)
    logger.addHandler(file_handler)
    logger.addHandler(stream_handler)
    return logger


def _close_logger(logger: logging.Logger) -> None:
    for handler in logger.handlers[:]:
        try:
            handler.flush()
            handler.close()
        finally:
            logger.removeHandler(handler)


def _load_config(build_dir: Path) -> dict:
    with (build_dir / "config" / "toolchains.toml").open("rb") as stream:
        return tomllib.load(stream)


def _copy_module_documentation(source: Path, destination: Path) -> None:
    destination.mkdir(parents=True, exist_ok=True)
    # Only the small module documentation and license-awareness note are copied.
    # Existing compiler trees are never copied from the source directory.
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


def _safe_relative_path(output_root: Path, value: str) -> Path:
    rel = PurePosixPath(value)
    if rel.is_absolute() or not rel.parts or any(part in ("", ".", "..") for part in rel.parts):
        raise ValueError(f"Unsafe build metadata path: {value!r}")
    candidate = output_root.joinpath(*rel.parts).resolve()
    try:
        candidate.relative_to(output_root.resolve())
    except ValueError as exc:
        raise ValueError(f"Build metadata path escapes output root: {value!r}") from exc
    return candidate


def get_latest_valid_build(output_root: Path) -> tuple[str, Path]:
    """Return newest completed, internally consistent staged ToolChains module."""
    history_root = output_root / "Build-Status"
    if not history_root.is_dir():
        raise RuntimeError(
            f"No completed WinDev-ToolChains build history found under {history_root}. Run Build.cmd build first."
        )
    records = sorted(history_root.glob(f"{MODULE}-*.json"), key=lambda p: p.name, reverse=True)
    rejected: list[str] = []
    for history_file in records:
        try:
            history = json.loads(history_file.read_text(encoding="utf-8"))
            build_id = str(history.get("build_id", ""))
            if history.get("schema_version") != 1 or history.get("module") != MODULE:
                raise ValueError("history schema/module mismatch")
            if history.get("status") != "completed":
                raise ValueError(f"build status is {history.get('status')!r}")
            if (history.get("validation") or {}).get("status") != "passed":
                raise ValueError("history validation is not passed")
            if not build_id or history_file.name != f"{MODULE}-{build_id}.json":
                raise ValueError("history filename/build ID mismatch")

            stage_rel = f"Staging/{MODULE}-{build_id}"
            module_rel = f"{stage_rel}/{MODULE}"
            manifest_rel = f"{module_rel}/Build-Manifest.json"
            if history.get("staging_path") != stage_rel:
                raise ValueError("history staging_path mismatch")
            if history.get("module_path") != module_rel:
                raise ValueError("history module_path mismatch")
            if history.get("manifest_path") != manifest_rel:
                raise ValueError("history manifest_path mismatch")

            stage_root = _safe_relative_path(output_root, stage_rel)
            module_root = _safe_relative_path(output_root, module_rel)
            manifest_path = _safe_relative_path(output_root, manifest_rel)
            marker = json.loads((stage_root / "Build-Status.json").read_text(encoding="utf-8"))
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            for item, label in ((marker, "staging marker"), (manifest, "manifest")):
                if item.get("schema_version") != 1 or item.get("module") != MODULE:
                    raise ValueError(f"{label} schema/module mismatch")
                if item.get("build_id") != build_id:
                    raise ValueError(f"{label} build ID mismatch")
            if marker.get("staging_path") != stage_rel:
                raise ValueError("staging marker staging_path mismatch")
            if marker.get("module_path") != module_rel:
                raise ValueError("staging marker module_path mismatch")
            if marker.get("manifest_path") != manifest_rel:
                raise ValueError("staging marker manifest_path mismatch")
            if marker.get("status") != "completed":
                raise ValueError("staging marker is not completed")
            if (marker.get("validation") or {}).get("status") != "passed":
                raise ValueError("staging marker validation is not passed")
            if manifest.get("build_status") != "completed":
                raise ValueError("manifest build_status is not completed")
            if not module_root.is_dir():
                raise ValueError("staged module directory is missing")
            return build_id, module_root
        except (OSError, ValueError, TypeError, json.JSONDecodeError) as exc:
            rejected.append(f"{history_file.name}: {exc}")
    detail = "\n  ".join(rejected[:8])
    raise RuntimeError(
        "No valid completed WinDev-ToolChains build was found. Run Build.cmd build first."
        + (f"\nRejected candidates:\n  {detail}" if detail else "")
    )


def run(args) -> int:
    if sys.version_info < (3, 12):
        raise RuntimeError(
            "Python 3.12 or later is required. The upstream portable MSVC script uses pathlib.Path.walk()."
        )

    build_dir = Path(__file__).resolve().parents[1]
    repo_root = args.repo_root.resolve()
    config = _load_config(build_dir)
    source = repo_root / config["build"]["source_directory"]
    output_root = (args.output_root or repo_root / config["build"]["output_directory"]).resolve()
    msvc_config = config["msvc"]

    if args.action == "validate":
        if args.accept_msvc_license:
            raise RuntimeError("--accept-msvc-license applies only to the build action")
        if args.module_dir:
            module = args.module_dir.resolve()
            result = validate(module, full=bool(getattr(args, "full", False)))
            result["module_root"] = str(module)
        else:
            build_id, module = get_latest_valid_build(output_root)
            result = validate(module, full=bool(getattr(args, "full", False)))
            result["build_id"] = build_id
            result["module_root"] = str(module)
        print(json.dumps(result, indent=2))
        return 0

    if args.action == "clean":
        if args.accept_msvc_license:
            raise RuntimeError("--accept-msvc-license applies only to the build action")
        with BuildLock(output_root):
            print("[WinDev] Cleaning abandoned WinDev-ToolChains build artifacts.")
            removed = clean_incomplete_builds(output_root)
            for path in removed:
                print(f"[WinDev] Removed: {path}")
            if not removed:
                print("[WinDev] No abandoned WinDev-ToolChains build artifacts found.")
            print("[WinDev] Completed staging builds, Downloads (including the MSVC runner cache), logs, status history and --keep-work directories were preserved.")
        return 0

    if args.action == "plan":
        mingw = discover_mingw(config)
        llvm = discover_llvm(config) if args.full else None
        print(f"WinDev-ToolChains build plan ({'full' if args.full else 'minimal'} mode)")
        if llvm is None:
            print("  LLVM/Clang: skipped (use --full to include)")
        else:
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

    if args.action != "build":
        raise ValueError(f"Unsupported action: {args.action}")
    if os.name != "nt":
        raise RuntimeError("WinDev-ToolChains must be built on Windows x64 (MSVC extraction uses msiexec).")
    if not source.is_dir():
        raise RuntimeError(f"WinDev-ToolChains source directory not found: {source}")

    with BuildLock(output_root):
        return _run_build(args, repo_root, source, output_root, config)


def _run_build(args, repo_root: Path, source: Path, output_root: Path, config: dict) -> int:
    build_id = new_build_id()
    started_at = datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    downloads_root = output_root / "Downloads" / MODULE
    work_root = output_root / "Work" / f"{MODULE}-{build_id}"
    staging_parent = output_root / "Staging"
    final_stage = staging_parent / f"{MODULE}-{build_id}"
    temporary_stage = staging_parent / f".{MODULE}-{build_id}.building"
    module_stage = temporary_stage / MODULE
    log_path = output_root / "Logs" / f"{MODULE}-{build_id}.log"
    logger = _logger(log_path)
    published = False

    try:
        write_build_status(
            output_root, build_id, "building", started_at_utc=started_at,
            staging_path=final_stage, log_path=log_path, keep_work=args.keep_work,
        )
        staging_parent.mkdir(parents=True, exist_ok=True)
        work_root.mkdir(parents=True, exist_ok=False)
        temporary_stage.mkdir(parents=True, exist_ok=False)
        module_stage.mkdir(parents=True, exist_ok=True)
        logger.info("Starting %s build %s", MODULE, build_id)
        logger.info("Source: %s", source)
        logger.info("Temporary staging: %s", temporary_stage)
        logger.info("Final staging: %s", final_stage)
        _copy_module_documentation(source, module_stage)

        # Resolve the MSVC license decision before downloading the large LLVM
        # and MinGW archives. The default remains the upstream interactive prompt.
        msvc_config = config["msvc"]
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

        # MinGW is included in both modes; LLVM/Clang is full-mode only.
        logger.info("[2/4] Discovering, downloading and verifying MinGW")
        mingw = discover_mingw(config)
        logger.info("MinGW selected: %s (%s)", mingw.tag, mingw.version)
        mingw_archive, mingw_hash, mingw_status = download_asset(mingw, downloads_root / "MinGW", logger)
        llvm = None
        llvm_hash = llvm_status = None
        if args.full:
            logger.info("Discovering, downloading and verifying LLVM")
            llvm = discover_llvm(config)
            logger.info("LLVM selected: %s (%s)", llvm.tag, llvm.version)
            llvm_archive, llvm_hash, llvm_status = download_asset(llvm, downloads_root / "LLVM", logger)
            llvm_work = work_root / "llvm-extract"
            extract_tar_zst(llvm_archive, llvm_work, repo_root, logger)
            clang_executables = list(llvm_work.rglob("clang.exe"))
            clang_roots = sorted({item.parent.parent for item in clang_executables if item.parent.name.lower() == "bin"})
            if len(clang_roots) != 1:
                raise RuntimeError(f"Expected exactly one LLVM release root containing bin\\clang.exe; found {len(clang_roots)}")
            move_directory_contents(clang_roots[0], module_stage / "clang")
            shutil.rmtree(llvm_work, ignore_errors=True)
        else:
            logger.info("LLVM/Clang skipped in minimal mode.")
        mingw_work = work_root / "mingw-extract"
        extract_7z(mingw_archive, mingw_work, repo_root, logger)
        mingw_root = find_single_directory(mingw_work, "mingw64")
        shutil.move(str(mingw_root), str(module_stage / "mingw64"))
        shutil.rmtree(mingw_work, ignore_errors=True)
        logger.info("[4/4] Validating selected compiler environments")
        validation = validate(module_stage, full=args.full)
        sources = {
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
        if llvm is not None:
            sources["llvm"] = {"version": llvm.version, "release_tag": llvm.tag,
                "release_url": llvm.release_url, "asset": llvm.asset_name,
                "asset_url": llvm.asset_url, "sha256": llvm_hash,
                "download_status": llvm_status, "published_at": llvm.published_at}
        manifest_path = write_manifest(
            module_stage, build_id, sources, validation,
            accept_msvc_license=args.accept_msvc_license,
            build_mode="full" if args.full else "minimal",
        )
        logger.info("Manifest: %s", manifest_path)
        logger.info("Generating third-party notices in candidate payload")
        _write_third_party_notices(
            repo_root=repo_root, candidate_toolchains=module_stage,
            build_id=build_id, manifest_path=manifest_path, logger=logger,
        )

        # Write candidate marker with the final destination encoded in its paths,
        # then atomically publish the entire directory.
        write_staging_status(temporary_stage, build_id)
        temporary_stage.replace(final_stage)
        write_build_status(
            output_root, build_id, "completed", started_at_utc=started_at,
            staging_path=final_stage, log_path=log_path, keep_work=args.keep_work,
        )
        published = True
        logger.info("Staged module: %s", final_stage / MODULE)
        logger.info("Build completed. Source WinDev-ToolChains was not modified.")
        return 0

    except KeyboardInterrupt:
        logger.warning("Build cancelled by user.")
        cleanup_build_artifacts(temporary_stage, final_stage, work_root,
                                keep_work=args.keep_work, published=published)
        write_build_status(
            output_root, build_id, "cancelled", started_at_utc=started_at,
            staging_path=final_stage, log_path=log_path, keep_work=args.keep_work,
            error="Cancelled by user (Ctrl+C).",
        )
        raise
    except Exception as exc:
        logger.exception("Build failed: %s", exc)
        cleanup_build_artifacts(temporary_stage, final_stage, work_root,
                                keep_work=args.keep_work, published=published)
        write_build_status(
            output_root, build_id, "failed", started_at_utc=started_at,
            staging_path=final_stage, log_path=log_path, keep_work=args.keep_work,
            error=f"{type(exc).__name__}: {exc}",
        )
        raise
    finally:
        if not args.keep_work and work_root.exists():
            shutil.rmtree(work_root, ignore_errors=True)
        _close_logger(logger)
