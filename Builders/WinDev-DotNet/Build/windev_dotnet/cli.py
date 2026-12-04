from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

from .archive import download_verified, safe_extract_zip
from .config import load_config
from .manifest import new_build_id, utc_now, write_json_atomic
from .project import (
    ProjectError,
    copy_local_project,
    copy_resolved_packages,
    create_dotnet_environment,
    list_cached_packages,
    merge_package_cache,
    derive_sdk_channel,
    fetch_project_file,
    run_command,
    update_and_restore_project,
    write_nuget_config,
)
from .releases import discover_sdk
from .validator import validate_module


class BuildLockError(RuntimeError):
    pass


def _write_third_party_notices(
    *, repo_root: Path, candidate_dotnet: Path, build_id: str,
    manifest_path: Path, logger,
) -> None:
    """Generate third-party notices inside the unpublished DotNet candidate."""
    notices_source = repo_root / "ThirdPartyNotices"
    if not notices_source.is_dir():
        raise FileNotFoundError(f"ThirdPartyNotices foundation not found: {notices_source}")

    # The notices foundation is a repository tool, not part of the runtime
    # payload. Add it only to this builder process's import path.
    notices_path = str(notices_source.resolve())
    if notices_path not in sys.path:
        sys.path.insert(0, notices_path)

    from adapters.dotnet import discover as discover_dotnet
    from engine.license_discovery import collect_legal_files
    from engine.models import ComponentInventory
    from engine.report import write_inventory_reports

    components = discover_dotnet(candidate_dotnet, manifest_path)
    output_dir = candidate_dotnet / "ThirdPartyNotices"
    collected = collect_legal_files(candidate_dotnet, output_dir)
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    build_mode = manifest["nuget"]["build_mode"]
    inventory = ComponentInventory(
        module="WinDev-DotNet",
        build_id=build_id,
        build_mode=build_mode,
        generated_at_utc=(
            datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
        ),
        components=tuple(components),
        inventory_source="staged-payload",
    )
    json_path, markdown_path = write_inventory_reports(
        inventory, output_dir, collected_legal_files=collected,
        schema_path=notices_source / "schemas" / "component-inventory.schema.json",
    )
    logger(
        f"Third-party notices generated: {len(components)} component(s), "
        f"{len(collected)} legal file(s)."
    )
    logger(f"Inventory: {json_path}")
    logger(f"Notices: {markdown_path}")


@contextmanager
def build_lock(path: Path) -> Iterator[None]:
    path.parent.mkdir(parents=True, exist_ok=True)
    stream = path.open("a+b")
    try:
        stream.seek(0, os.SEEK_END)
        if stream.tell() == 0:
            stream.write(b"\0")
            stream.flush()
        stream.seek(0)
        if os.name == "nt":
            import msvcrt
            try:
                msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
            except OSError as exc:
                raise BuildLockError(f"Another WinDev-DotNet build or cleanup is active ({path}).") from exc
        else:
            import fcntl
            try:
                fcntl.flock(stream.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError as exc:
                raise BuildLockError(f"Another WinDev-DotNet build or cleanup is active ({path}).") from exc
        yield
    finally:
        try:
            stream.seek(0)
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                import fcntl
                fcntl.flock(stream.fileno(), fcntl.LOCK_UN)
        except OSError:
            pass
        stream.close()


def say(message: str) -> None:
    print(f"[WinDev-DotNet] {message}", flush=True)


def shutdown_dotnet_build_servers(
    module_dir: Path,
    env: dict[str, str],
    log_path: Path,
    emit,
    *,
    required: bool = True,
) -> None:
    """Stop SDK-owned persistent build servers before moving/removing the SDK.

    .NET 11 enables the MSBuild server by default. Explicitly disabling it in
    the build environment prevents most lingering processes; this shutdown is
    a final safeguard for servers started by any SDK command in this build.
    """
    dotnet_exe = module_dir / "dotnet.exe"
    if not dotnet_exe.is_file():
        return

    command = [str(dotnet_exe), "build-server", "shutdown"]
    code, output = run_command(command, module_dir, env, log_path, emit)
    if code != 0 and required:
        raise RuntimeError(
            "Could not shut down .NET build servers before staging publication "
            f"(exit code {code}). The staged SDK may still have open file handles."
        )
    if code != 0:
        emit(
            "WARNING: .NET build-server shutdown failed during error cleanup "
            f"(exit code {code}); continuing with best-effort cleanup."
        )


def _resolve_roots(args: Any) -> tuple[Path, Path, Path]:
    repo_root = args.repo_root.expanduser().resolve()
    output_root = (args.output_root or (repo_root / "Build-Output")).expanduser().resolve()
    build_dir = Path(__file__).resolve().parents[1]
    config_path = build_dir / "config" / "runtime.toml"
    return repo_root, output_root, config_path


def _get_module_from_staging(staging_root: Path) -> Path | None:
    if not staging_root.is_dir():
        return None
    candidates = sorted(
        (p for p in staging_root.glob("WinDev-DotNet-*" ) if p.is_dir() and not p.name.startswith(".")),
        key=lambda p: p.name,
        reverse=True,
    )
    for candidate in candidates:
        module = candidate / "WinDev-DotNet"
        if module.is_dir():
            return module
    return None


def _local_project_candidate(repo_root: Path, config: dict[str, Any]) -> Path | None:
    """Prefer a sibling local MicrostructureStudio checkout when present."""
    repository_name = config["project"]["repository"].rstrip("/").rsplit("/", 1)[-1]
    candidate = repo_root.resolve().parent / repository_name / Path(config["project"]["project_path"])
    return candidate if candidate.is_file() else None


def _copy_project_source(args: Any, repo_root: Path, config: dict[str, Any], destination: Path) -> dict[str, str]:
    if args.project_file:
        return copy_local_project(args.project_file, destination)
    local_candidate = _local_project_candidate(repo_root, config)
    if local_candidate:
        return copy_local_project(local_candidate, destination)
    return fetch_project_file(config["project"]["raw_url"], destination)


def plan(args: Any, config: dict[str, Any], output_root: Path) -> int:
    repo_root = args.repo_root.expanduser().resolve()
    with tempfile.TemporaryDirectory(prefix="windev-dotnet-plan-") as temporary:
        project_file = Path(temporary) / Path(config["project"]["project_path"]).name
        project_info = _copy_project_source(args, repo_root, config, project_file)
        channel, frameworks = derive_sdk_channel(project_file)

        say(f"Project source: {project_info['url']}")
        say(f"Target framework(s): {', '.join(frameworks)}")
        say(f"Derived SDK channel: {channel} (from the project, not pinned in builder config)")
        say("Discovering the latest stable .NET SDK from Microsoft's release metadata...")
        asset = discover_sdk(config, channel)
        say(f"SDK channel : {asset.channel}")
        say(f"SDK version : {asset.version}")
        say(f"Release date: {asset.release_date}")
        say(f"SDK ZIP    : {asset.url}")
        say(f"SHA-512    : {asset.sha512}")
        if getattr(args, "full", False):
            say("Build mode : full")
            say("NuGet      : latest stable direct and transitive dependencies, restored for win-x64")
        else:
            say("Build mode : minimal (default)")
            say("NuGet      : directory layout only; no restore, update, or package installation")
        say(f"Output     : {output_root}")
    return 0


def build(args: Any, repo_root: Path, output_root: Path, config: dict[str, Any]) -> int:
    staging_root = output_root / "Staging"
    downloads_root = output_root / "Downloads" / "WinDev-DotNet"
    work_root = output_root / "Work"
    logs_root = output_root / "Logs"
    status_root = output_root / "Build-Status"
    lock_path = output_root / "Locks" / "WinDev-DotNet.lock"
    persistent_packages = output_root / "Cache" / "WinDev-DotNet" / "NuGet" / "Packages"

    for path in (staging_root, downloads_root, work_root, logs_root, status_root, persistent_packages, lock_path.parent):
        path.mkdir(parents=True, exist_ok=True)

    with build_lock(lock_path):
        build_id = new_build_id()
        suffix = 1
        while (staging_root / f"WinDev-DotNet-{build_id}").exists() or (staging_root / f".WinDev-DotNet-{build_id}.building").exists():
            build_id = f"{new_build_id()}-{suffix}"
            suffix += 1

        final_dir = staging_root / f"WinDev-DotNet-{build_id}"
        candidate = staging_root / f".WinDev-DotNet-{build_id}.building"
        work_dir = work_root / f"WinDev-DotNet-{build_id}"
        module_dir = candidate / "WinDev-DotNet"
        log_path = logs_root / f"WinDev-DotNet-{build_id}.log"
        status_path = status_root / f"WinDev-DotNet-{build_id}.json"
        status: dict[str, Any] = {
            "module": "WinDev-DotNet",
            "build_id": build_id,
            "status": "building",
            "started_at": utc_now(),
            "completed_at": None,
            "staging_candidate": str(candidate),
            "published_path": None,
            "error": None,
        }
        write_json_atomic(status_path, status)

        def log(message: str) -> None:
            say(message)
            with log_path.open("a", encoding="utf-8") as stream:
                stream.write(message + "\n")

        try:
            work_dir.mkdir(parents=True, exist_ok=False)
            project_root = work_dir / "MicrostructureStudio"
            project_file = project_root / "managed" / Path(config["project"]["project_path"]).name
            project_info = _copy_project_source(args, repo_root, config, project_file)
            source_kind = "local" if Path(project_info["url"]).is_absolute() else "remote"
            log(f"Using {source_kind} MicrostructureStudio project: {project_info['url']}")

            channel, target_frameworks = derive_sdk_channel(project_file)
            log(f"Project target framework(s): {', '.join(target_frameworks)}")
            log(f"Derived .NET SDK channel from project: {channel}")

            asset = discover_sdk(config, channel)
            log(f"Selected latest stable .NET SDK {asset.version} ({asset.release_date})")
            archive_path = downloads_root / asset.file_name
            download_verified(asset, archive_path, log)

            candidate.mkdir(parents=True, exist_ok=False)
            module_dir.mkdir(parents=True, exist_ok=False)
            log("Extracting the official binary ZIP into the staging candidate...")
            safe_extract_zip(archive_path, module_dir)
            runtime_readme = repo_root / "WinDev-DotNet" / "README.md"
            if runtime_readme.is_file():
                shutil.copy2(runtime_readme, module_dir / "README.md")

            for relative in ("dotnet.exe", "sdk", "host/fxr", "packs", "shared"):
                if not (module_dir / relative).exists():
                    raise RuntimeError(f"Official SDK archive is missing expected content: {relative}")

            # Always create the portable NuGet layout. Minimal mode deliberately
            # leaves Packages empty and never invokes restore or package update.
            nuget_root = module_dir / "NuGet"
            module_packages = module_dir / config["nuget"]["packages_dir"]
            module_http = module_dir / config["nuget"]["http_cache_dir"]
            module_plugins = module_dir / config["nuget"]["plugins_cache_dir"]
            for path in (module_packages, module_http, module_plugins):
                path.mkdir(parents=True, exist_ok=True)

            write_nuget_config(project_root / "NuGet.Config", config["nuget"]["source_name"], config["nuget"]["source_url"])

            work_nuget = work_dir / "NuGet"
            http_cache = work_nuget / "HttpCache"
            plugins_cache = work_nuget / "PluginsCache"
            scratch = work_nuget / config["nuget"]["scratch_dir"]
            env = create_dotnet_environment(module_dir, work_dir, persistent_packages, http_cache, plugins_cache, scratch)

            if getattr(args, "full", False):
                # Preserve the existing project-specific cache from the runtime
                # source module and newest completed staging module before restore.
                cache_seeds: list[Path] = []
                source_module_cache = repo_root / "WinDev-DotNet" / "NuGet" / "Packages"
                if source_module_cache.is_dir():
                    cache_seeds.append(source_module_cache)
                previous_module = _get_module_from_staging(staging_root)
                if previous_module is not None:
                    previous_cache = previous_module / "NuGet" / "Packages"
                    if previous_cache.is_dir() and previous_cache.resolve() != source_module_cache.resolve():
                        cache_seeds.append(previous_cache)
                for seed in cache_seeds:
                    merged_count = merge_package_cache(seed, persistent_packages)
                    log(f"Preserved {merged_count} existing NuGet package versions from {seed}.")

                log("Updating direct PackageReference entries to the highest stable NuGet versions...")
                graph = update_and_restore_project(
                    dotnet_exe=module_dir / "dotnet.exe",
                    project_file=project_file,
                    project_root=project_root,
                    env=env,
                    restore_rid=config["nuget"]["restore_rid"],
                    self_contained=bool(config["nuget"].get("self_contained", True)),
                    log_path=log_path,
                    emit=log,
                )
                log(
                    f"Baseline restore resolved {graph['baseline_package_count']} package libraries; "
                    f"latest-stable restore resolved {graph['package_count']} for {graph['runtime_identifier']}."
                )
                cached_package_list = list_cached_packages(persistent_packages)
                copied_packages, sdk_packs = copy_resolved_packages(
                    persistent_packages,
                    module_packages,
                    cached_package_list,
                    log,
                    sdk_packs_root=module_dir / "packs",
                )
                graph_target_frameworks = graph.get("target_frameworks", target_frameworks)
                graph_runtime_identifier = graph["runtime_identifier"]
                graph_self_contained = graph["self_contained"]
                graph_direct_packages = graph["direct_packages"]
                graph_baseline_packages = graph["baseline_packages"]
                graph_latest_packages = graph["packages"]
                graph_promoted_packages = graph["promoted_transitive_packages"]
                graph_resolved_packages = graph["packages"]
                update_strategy = "baseline and latest-stable direct/transitive NuGet dependency graphs"
            else:
                log("Minimal mode: skipping NuGet restore, package update, and package cache seeding.")
                copied_packages = []
                sdk_packs = []
                graph_target_frameworks = target_frameworks
                graph_runtime_identifier = None
                graph_self_contained = None
                graph_direct_packages = []
                graph_baseline_packages = []
                graph_latest_packages = []
                graph_promoted_packages = []
                graph_resolved_packages = []
                update_strategy = "none; minimal mode installs only the .NET SDK and creates empty NuGet directories"

            copied_count = len(copied_packages)
            module_http.mkdir(parents=True, exist_ok=True)
            module_plugins.mkdir(parents=True, exist_ok=True)

            inventory = {
                "schema_version": 1,
                "build_mode": "full" if getattr(args, "full", False) else "minimal",
                "sdk_version": asset.version,
                "project": config["project"]["repository"],
                "project_branch": config["project"]["branch"],
                "project_file": config["project"]["project_path"],
                "project_file_sha256": project_info["sha256"],
                "sdk_channel_derived_from_target_frameworks": channel,
                "target_frameworks": graph_target_frameworks,
                "runtime_identifier": graph_runtime_identifier,
                "self_contained": graph_self_contained,
                "direct_packages": graph_direct_packages,
                "baseline_packages": graph_baseline_packages,
                "latest_stable_packages": graph_latest_packages,
                "promoted_transitive_packages": graph_promoted_packages,
                "packages": copied_packages,
                "package_count": copied_count,
                "sdk_provided_packs": sdk_packs,
                "resolved_package_graph": graph_resolved_packages,
                "generated_at": utc_now(),
            }
            write_json_atomic(module_dir / "NuGet" / "PackageInventory.json", inventory)

            sdk_manifest = {
                "schema_version": 1,
                "module": "WinDev-DotNet",
                "build_id": build_id,
                "built_at": utc_now(),
                "sdk": {
                    "channel": asset.channel,
                    "version": asset.version,
                    "release_date": asset.release_date,
                    "architecture": config["dotnet"]["architecture"],
                    "archive_name": asset.file_name,
                    "archive_url": asset.url,
                    "archive_sha512": asset.sha512,
                    "release_metadata_url": asset.release_metadata_url,
                },
                "project": {
                    "repository": config["project"]["repository"],
                    "branch": config["project"]["branch"],
                    "project_file": config["project"]["project_path"],
                    "target_frameworks": target_frameworks,
                    "sdk_channel_derived_from_target_frameworks": channel,
                    "source_url": project_info["url"],
                    "source_sha256": project_info["sha256"],
                },
                "nuget": {
                    "source": config["nuget"]["source_url"],
                    "build_mode": "full" if getattr(args, "full", False) else "minimal",
                    "update_strategy": update_strategy,
                    "runtime_identifier": graph_runtime_identifier,
                    "self_contained": graph_self_contained,
                    "direct_packages": graph_direct_packages,
                    "baseline_packages": graph_baseline_packages,
                    "latest_stable_packages": graph_latest_packages,
                    "promoted_transitive_packages": graph_promoted_packages,
                    "promoted_transitive_count": len(graph_promoted_packages),
                    "resolved_packages": copied_packages,
                    "baseline_graph_package_count": len(graph_baseline_packages),
                    "resolved_graph_package_count": len(graph_resolved_packages),
                    "sdk_provided_packs": sdk_packs,
                    "package_count": copied_count,
                    "copied_package_directories": copied_count,
                    "http_cache_included": False,
                    "plugins_cache_included": False,
                },
                "validation": {"sdk_layout": "passed", "nuget_inventory": "passed"},
            }
            write_json_atomic(module_dir / "Build-Manifest.json", sdk_manifest)

            log("Validating the staged .NET SDK and NuGet directory layout...")
            validation = validate_module(module_dir, run_dotnet=True)
            sdk_manifest["validation"]["dotnet_version"] = validation["dotnet_version"]
            sdk_manifest["validation"]["status"] = "passed"
            # The adapter accepts only a completed build manifest. At this
            # point validation has succeeded, while the candidate is still
            # unpublished and can still fail closed if notices generation fails.
            sdk_manifest["build_status"] = "completed"
            write_json_atomic(module_dir / "Build-Manifest.json", sdk_manifest)

            log("Generating third-party notices in the unpublished candidate...")
            _write_third_party_notices(
                repo_root=repo_root,
                candidate_dotnet=module_dir,
                build_id=build_id,
                manifest_path=module_dir / "Build-Manifest.json",
                logger=log,
            )

            # Re-read SDK version through the module's own dotnet.exe and ensure
            # it matches the selected official metadata before publishing.
            log(f"Validated .NET SDK {asset.version}; portable NuGet package versions: {copied_count}.")
            log("Shutting down .NET build servers before publishing the staging directory...")
            shutdown_dotnet_build_servers(module_dir, env, log_path, log, required=True)
            os.replace(candidate, final_dir)
            status.update({
                "status": "completed",
                "completed_at": utc_now(),
                "staging_candidate": None,
                "published_path": str(final_dir / "WinDev-DotNet"),
            })
            write_json_atomic(status_path, status)
            write_json_atomic(final_dir / "Build-Status.json", status)
            log(f"Published: {final_dir / 'WinDev-DotNet'}")
            log("WinDev-DotNet build completed successfully.")
            return 0
        except KeyboardInterrupt:
            status.update({"status": "cancelled", "completed_at": utc_now(), "error": "Cancelled by user (Ctrl+C)."})
            write_json_atomic(status_path, status)
            if module_dir.is_dir():
                shutdown_dotnet_build_servers(module_dir, env if "env" in locals() else {}, log_path, log, required=False)
            if candidate.exists():
                shutil.rmtree(candidate, ignore_errors=True)
            raise
        except Exception as exc:
            status.update({"status": "failed", "completed_at": utc_now(), "error": f"{type(exc).__name__}: {exc}"})
            write_json_atomic(status_path, status)
            if module_dir.is_dir():
                try:
                    shutdown_dotnet_build_servers(module_dir, env if "env" in locals() else {}, log_path, log, required=False)
                except Exception as shutdown_exc:
                    log(f"WARNING: Best-effort build-server shutdown raised: {shutdown_exc}")
            if candidate.exists():
                shutil.rmtree(candidate, ignore_errors=True)
            raise
        finally:
            if not args.keep_work:
                shutil.rmtree(work_dir, ignore_errors=True)
            elif work_dir.exists():
                say(f"Temporary work retained for diagnostics: {work_dir}")


def validate(args: Any, repo_root: Path, output_root: Path) -> int:
    module_dir = args.module_dir.expanduser().resolve() if args.module_dir else _get_module_from_staging(output_root / "Staging")
    if module_dir is None:
        raise RuntimeError("No completed WinDev-DotNet staging build was found. Use --module-dir to validate a specific module.")
    result = validate_module(module_dir, run_dotnet=True)
    say(f"Validation passed: {result['module_dir']}")
    say(f"SDK version: {result['sdk_version']}")
    say(f"NuGet packages: {result['package_count']}")
    return 0


def clean(output_root: Path) -> int:
    lock_path = output_root / "Locks" / "WinDev-DotNet.lock"
    with build_lock(lock_path):
        work_root = output_root / "Work"
        staging_root = output_root / "Staging"
        removed = 0
        retained_work_ids: set[str] = set()
        invalid_history_ids: set[str] = set()
        status_root = output_root / "Build-Status"
        if status_root.is_dir():
            for history_path in status_root.glob("WinDev-DotNet-*.json"):
                try:
                    payload = json.loads(history_path.read_text(encoding="utf-8"))
                except (OSError, json.JSONDecodeError):
                    invalid_history_ids.add(history_path.stem[len("WinDev-DotNet-"):])
                    continue
                build_id = history_path.stem[len("WinDev-DotNet-"):]
                if not isinstance(payload, dict):
                    invalid_history_ids.add(build_id)
                    continue
                if payload.get("module") != "WinDev-DotNet" or payload.get("build_id") != build_id:
                    invalid_history_ids.add(build_id)
                    continue
                if payload.get("keep_work") is True:
                    retained_work_ids.add(build_id)
        if work_root.is_dir():
            for path in work_root.glob("WinDev-DotNet-*"):
                build_id = path.name[len("WinDev-DotNet-"):]
                if path.is_dir() and build_id not in retained_work_ids and build_id not in invalid_history_ids:
                    shutil.rmtree(path, ignore_errors=True)
                    removed += 1
        if staging_root.is_dir():
            for path in staging_root.glob(".WinDev-DotNet-*.building"):
                if path.is_dir():
                    shutil.rmtree(path, ignore_errors=True)
                    removed += 1
        downloads = output_root / "Downloads" / "WinDev-DotNet"
        if downloads.is_dir():
            for path in downloads.glob("*.part"):
                path.unlink(missing_ok=True)
                removed += 1
        say(f"Cleanup removed {removed} abandoned work/staging/download parts.")
        say("Completed staging builds, SDK downloads, NuGet package cache, logs, and status history were preserved.")
    return 0


def run(args: Any) -> int:
    repo_root, output_root, config_path = _resolve_roots(args)
    config = load_config(config_path)
    if args.action == "plan":
        return plan(args, config, output_root)
    if args.action == "validate":
        return validate(args, repo_root, output_root)
    if args.action == "clean":
        return clean(output_root)
    return build(args, repo_root, output_root, config)
