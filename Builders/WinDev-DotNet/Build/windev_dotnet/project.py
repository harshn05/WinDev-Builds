from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any, Callable


class ProjectError(RuntimeError):
    pass


def fetch_project_file(url: str, destination: Path) -> dict[str, str]:
    request = urllib.request.Request(
        url,
        headers={"User-Agent": "WinDev-DotNet-Builder/1.0", "Accept": "text/plain"},
    )
    try:
        with urllib.request.urlopen(request, timeout=45) as response:
            payload = response.read()
            final_url = response.geturl()
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise ProjectError(f"Could not download the MicrostructureStudio project file from {url}: {exc}") from exc

    try:
        text = payload.decode("utf-8-sig")
        ET.fromstring(text)
    except (UnicodeDecodeError, ET.ParseError) as exc:
        raise ProjectError(f"Downloaded project file is not valid UTF-8 MSBuild XML: {exc}") from exc

    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(text, encoding="utf-8", newline="\n")
    return {
        "url": final_url,
        "sha256": hashlib.sha256(payload).hexdigest(),
        "bytes": str(len(payload)),
    }


def copy_local_project(source: Path, destination: Path) -> dict[str, str]:
    source = source.expanduser().resolve()
    if not source.is_file() or source.suffix.lower() != ".csproj":
        raise ProjectError(f"Project file does not exist or is not a .csproj file: {source}")
    payload = source.read_bytes()
    try:
        ET.fromstring(payload.decode("utf-8-sig"))
    except (UnicodeDecodeError, ET.ParseError) as exc:
        raise ProjectError(f"Local project file is not valid MSBuild XML: {source}: {exc}") from exc
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source, destination)
    return {
        "url": str(source),
        "sha256": hashlib.sha256(payload).hexdigest(),
        "bytes": str(len(payload)),
    }



def derive_sdk_channel(project_file: Path) -> tuple[str, list[str]]:
    """Infer the .NET SDK feature band channel from the project TFM(s).

    The project remains the source of truth. The builder does not pin a
    particular SDK patch/build version or a separate major/minor channel.
    For multi-target projects, use the highest .NET/.NET Core TFM.
    """
    try:
        root = ET.parse(project_file).getroot()
    except (ET.ParseError, OSError) as exc:
        raise ProjectError(f"Could not read target framework from {project_file}: {exc}") from exc

    frameworks: list[str] = []
    for node in root.iter():
        if node.tag.split("}")[-1] not in ("TargetFramework", "TargetFrameworks"):
            continue
        if node.text and node.text.strip():
            frameworks.extend(value.strip() for value in node.text.split(";") if value.strip())

    if not frameworks:
        raise ProjectError(
            f"No literal TargetFramework or TargetFrameworks property was found in {project_file}. "
            "The .NET SDK channel must be inferred from the project target framework."
        )

    candidates: list[tuple[tuple[int, int], str]] = []
    for framework in frameworks:
        match = re.match(r"^(?:net|netcoreapp)(\d+)\.(\d+)(?:-|$)", framework, flags=re.IGNORECASE)
        if not match:
            continue
        major, minor = int(match.group(1)), int(match.group(2))
        candidates.append(((major, minor), f"{major}.{minor}"))

    if not candidates:
        raise ProjectError(
            f"Could not infer a .NET SDK release channel from target framework(s): {frameworks}. "
            "Expected a framework such as net10.0 or net11.0."
        )

    candidates.sort(key=lambda item: item[0])
    channel = candidates[-1][1]
    return channel, frameworks

def write_nuget_config(path: Path, source_name: str, source_url: str) -> None:
    # Restrict the build to the official NuGet.org feed so the meaning of
    # "latest stable" is deterministic and no machine-specific feeds leak in.
    xml = f'''<?xml version="1.0" encoding="utf-8"?>
<configuration>
  <packageSources>
    <clear />
    <add key="{source_name}" value="{source_url}" protocolVersion="3" />
  </packageSources>
</configuration>
'''
    path.write_text(xml, encoding="utf-8", newline="\n")


def create_dotnet_environment(
    module_dir: Path,
    work_dir: Path,
    packages_cache: Path,
    http_cache: Path,
    plugins_cache: Path,
    scratch: Path,
) -> dict[str, str]:
    for path in (packages_cache, http_cache, plugins_cache, scratch, work_dir / "dotnet-cli-home"):
        path.mkdir(parents=True, exist_ok=True)
    env = os.environ.copy()
    env.update({
        "DOTNET_ROOT": str(module_dir.resolve()),
        "DOTNET_ROOT_X64": str(module_dir.resolve()),
        "DOTNET_MULTILEVEL_LOOKUP": "0",
        "DOTNET_CLI_TELEMETRY_OPTOUT": "1",
        "DOTNET_NOLOGO": "1",
        "DOTNET_SKIP_FIRST_TIME_EXPERIENCE": "1",
        # .NET 11 enables the persistent MSBuild server by default. A server
        # launched from this staged SDK can keep SDK DLLs open and prevent the
        # candidate directory from being renamed during publication.
        "DOTNET_CLI_DO_NOT_USE_MSBUILD_SERVER": "1",
        "DOTNET_CLI_USE_MSBUILD_SERVER": "false",
        "MSBUILDDISABLENODEREUSE": "1",
        "DOTNET_CLI_HOME": str((work_dir / "dotnet-cli-home").resolve()),
        "NUGET_PACKAGES": str(packages_cache.resolve()),
        "NUGET_HTTP_CACHE_PATH": str(http_cache.resolve()),
        "NUGET_PLUGINS_CACHE_PATH": str(plugins_cache.resolve()),
        "NUGET_SCRATCH": str(scratch.resolve()),
    })
    env["PATH"] = str(module_dir.resolve()) + os.pathsep + env.get("PATH", "")
    return env


def run_command(command: list[str], cwd: Path, env: dict[str, str], log_path: Path, emit: Callable[[str], None]) -> tuple[int, str]:
    emit("$ " + subprocess.list2cmdline(command))
    output_lines: list[str] = []
    process = subprocess.Popen(
        command,
        cwd=cwd,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    assert process.stdout is not None
    for line in process.stdout:
        line = line.rstrip("\r\n")
        output_lines.append(line)
        emit(line)
    code = process.wait()
    return code, "\n".join(output_lines)


def _read_assets_packages(assets_path: Path) -> tuple[list[dict[str, str]], list[str]]:
    try:
        assets = json.loads(assets_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ProjectError(f"Could not parse NuGet restore graph {assets_path}: {exc}") from exc

    packages: list[dict[str, str]] = []
    for identity, metadata in assets.get("libraries", {}).items():
        if metadata.get("type", "").lower() != "package":
            continue
        if "/" not in identity:
            continue
        package_id, version = identity.rsplit("/", 1)
        packages.append({"id": package_id, "version": version})
    packages.sort(key=lambda item: (item["id"].casefold(), item["version"].casefold()))
    frameworks = assets.get("project", {}).get("frameworks", {})
    target_frameworks = sorted(frameworks.keys()) if isinstance(frameworks, dict) else []
    if not packages:
        raise ProjectError("NuGet restore completed but no package libraries were found in project.assets.json.")
    return packages, target_frameworks


def _is_sdk_runtime_pack(package_id: str) -> bool:
    name = package_id.casefold()
    return name.startswith((
        "microsoft.netcore.app.",
        "microsoft.aspnetcore.app.",
        "microsoft.windowsdesktop.app.",
    ))


def promote_transitive_references(project_file: Path, packages: list[dict[str, str]], direct_packages: list[dict[str, str]]) -> list[dict[str, str]]:
    direct_ids = {item["id"].casefold() for item in direct_packages}
    candidates_by_id: dict[str, dict[str, str]] = {}
    for item in packages:
        package_id = item["id"]
        folded_id = package_id.casefold()
        if folded_id in direct_ids or _is_sdk_runtime_pack(package_id):
            continue
        previous = candidates_by_id.get(folded_id)
        if previous and previous["version"].casefold() != item["version"].casefold():
            raise ProjectError(
                f"NuGet restore graph contains multiple versions of transitive package {package_id}: "
                f"{previous['version']} and {item['version']}."
            )
        candidates_by_id[folded_id] = item
    candidates = sorted(candidates_by_id.values(), key=lambda item: item["id"].casefold())
    if not candidates:
        return []

    try:
        tree = ET.parse(project_file)
    except (ET.ParseError, OSError) as exc:
        raise ProjectError(f"Could not parse project before promoting transitive packages: {exc}") from exc
    root = tree.getroot()
    namespace = root.tag[1:].split("}", 1)[0] if root.tag.startswith("{") else ""
    item_group_tag = f"{{{namespace}}}ItemGroup" if namespace else "ItemGroup"
    package_ref_tag = f"{{{namespace}}}PackageReference" if namespace else "PackageReference"
    group = ET.SubElement(root, item_group_tag, {"Label": "WinDev.TransitivePackagePins"})
    for item in candidates:
        ET.SubElement(group, package_ref_tag, {"Include": item["id"], "Version": item["version"]})

    try:
        ET.indent(tree, space="  ")
    except AttributeError:
        pass
    tree.write(project_file, encoding="utf-8", xml_declaration=True)
    return candidates


def _check_dependency_warnings(output: str, phase: str) -> None:
    import re
    codes = sorted(set(re.findall(r"\b(NU(?:1605|1608|1107|1108))\b", output, flags=re.IGNORECASE)))
    if codes:
        raise ProjectError(
            f"{phase} reported dependency version conflicts ({', '.join(codes)}). "
            "The builder will not publish a NuGet graph with incompatible transitive pins."
        )


def update_and_restore_project(
    dotnet_exe: Path,
    project_file: Path,
    project_root: Path,
    env: dict[str, str],
    restore_rid: str,
    self_contained: bool,
    log_path: Path,
    emit: Callable[[str], None],
) -> dict[str, Any]:
    def update_packages(label: str) -> str:
        update_command = [
            str(dotnet_exe), "package", "update",
            "--project", str(project_file),
            "--verbosity", "minimal",
        ]
        code, output = run_command(update_command, project_root, env, log_path, emit)
        # .NET package update uses exit code 2 when all referenced packages are
        # already at their highest available versions. That is a successful
        # no-op for this builder; all other non-zero codes are failures.
        if code not in (0, 2):
            raise ProjectError(f"{label} failed with exit code {code}. See {log_path}")
        _check_dependency_warnings(output, label)
        return output

    def restore_packages(label: str) -> tuple[str, list[dict[str, str]], list[str]]:
        restore_command = [
            str(dotnet_exe), "restore", str(project_file),
            "--runtime", restore_rid,
            "--force", "--force-evaluate",
            "--verbosity", "minimal",
            "-p:SelfContained=" + ("true" if self_contained else "false"),
        ]
        code, output = run_command(restore_command, project_root, env, log_path, emit)
        if code != 0:
            raise ProjectError(f"{label} failed with exit code {code}. See {log_path}")
        _check_dependency_warnings(output, label)
        assets_path = project_file.parent / "obj" / "project.assets.json"
        if not assets_path.is_file():
            raise ProjectError(f"NuGet restore did not produce the expected assets file: {assets_path}")
        packages, frameworks = _read_assets_packages(assets_path)
        return output, packages, frameworks

    # Restore the project exactly as authored first. This baseline graph is
    # needed for offline builds of the user's existing checkout, which may
    # still have PackageReference versions older than the updated dependency graph.
    source_direct_packages = read_direct_package_references(project_file)
    baseline_restore_output, baseline_packages, baseline_frameworks = restore_packages(
        "Baseline NuGet restore (project as authored)"
    )

    # Update only the disposable project copy; never rewrite the user's source repo.
    update_outputs = [update_packages("Direct NuGet package update")]
    restore_output, current_packages, target_frameworks = restore_packages("Initial restore after package update")

    # NuGet normally resolves transitive dependencies using the lowest
    # applicable version rule. Promote each currently-unpinned transitive
    # package into the disposable project so `dotnet package update` can move
    # it to the highest stable version too. Repeat because an updated package
    # can introduce new transitive dependencies that were not in the prior
    # graph. SDK-owned reference/runtime packs remain managed by the SDK.
    promoted_by_id: dict[str, dict[str, str]] = {}
    max_passes = 8
    for pass_number in range(1, max_passes + 1):
        current_direct = read_direct_package_references(project_file)
        newly_promoted = promote_transitive_references(project_file, current_packages, current_direct)
        if not newly_promoted:
            break

        for item in newly_promoted:
            promoted_by_id[item["id"].casefold()] = item
        emit(
            f"NuGet dependency update pass {pass_number}: "
            f"promoting {len(newly_promoted)} newly discovered transitive packages..."
        )
        update_outputs.append(update_packages(f"Transitive NuGet package update pass {pass_number}"))
        restore_output, current_packages, target_frameworks = restore_packages(
            f"NuGet restore after update pass {pass_number}"
        )
    else:
        # The loop only exhausts naturally when no unpinned transitive package
        # remains. If all eight passes were used, do one final graph check.
        current_direct = read_direct_package_references(project_file)
        remaining = promote_transitive_references_preview(current_packages, current_direct)
        if remaining:
            raise ProjectError(
                f"NuGet dependency graph kept expanding after {max_passes} update passes. "
                "The builder stopped rather than publishing a partially updated graph."
            )

    direct_after_updates = read_direct_package_references(project_file)
    promoted_ids = set(promoted_by_id)
    promoted_final = [
        item for item in direct_after_updates
        if item["id"].casefold() in promoted_ids
    ]

    # Preserve both the baseline graph and the latest-stable graph. NuGet cache
    # consumers compiling the unmodified working copy need the baseline versions;
    # the module also carries the versions discovered by the update workflow.
    combined: dict[tuple[str, str], dict[str, str]] = {}
    for item in [*baseline_packages, *current_packages]:
        combined[(item["id"].casefold(), item["version"].casefold())] = item
    combined_packages = sorted(
        combined.values(), key=lambda item: (item["id"].casefold(), item["version"].casefold())
    )

    assets_path = project_file.parent / "obj" / "project.assets.json"
    return {
        "update_exit_code": 0,
        "target_frameworks": target_frameworks,
        "baseline_target_frameworks": baseline_frameworks,
        "update_output": "\n".join(update_outputs)[-16000:],
        "baseline_restore_output": baseline_restore_output[-8000:],
        "restore_output": restore_output[-8000:],
        "assets_file": str(assets_path),
        "direct_packages": source_direct_packages,
        "promoted_transitive_packages": promoted_final,
        "promoted_transitive_count": len(promoted_final),
        "baseline_packages": baseline_packages,
        "baseline_package_count": len(baseline_packages),
        "packages": current_packages,
        "package_count": len(current_packages),
        "cached_packages": combined_packages,
        "cached_package_count": len(combined_packages),
        "runtime_identifier": restore_rid,
        "self_contained": self_contained,
    }


def promote_transitive_references_preview(
    packages: list[dict[str, str]], direct_packages: list[dict[str, str]]
) -> list[dict[str, str]]:
    """Return graph packages not yet represented by a project PackageReference."""
    direct_ids = {item["id"].casefold() for item in direct_packages}
    return [
        item for item in packages
        if item["id"].casefold() not in direct_ids and not _is_sdk_runtime_pack(item["id"])
    ]


def read_direct_package_references(project_file: Path) -> list[dict[str, str]]:
    try:
        root = ET.parse(project_file).getroot()
    except (ET.ParseError, OSError) as exc:
        raise ProjectError(f"Could not parse project package references: {project_file}: {exc}") from exc

    refs: list[dict[str, str]] = []
    for item in root.iter():
        if item.tag.split("}")[-1] != "PackageReference":
            continue
        package_id = item.attrib.get("Include") or item.attrib.get("Update")
        version = item.attrib.get("Version", "")
        if not version:
            version_node = next((child for child in item if child.tag.split("}")[-1] == "Version"), None)
            if version_node is not None and version_node.text:
                version = version_node.text.strip()
        if package_id:
            refs.append({"id": package_id, "version": version})
    refs.sort(key=lambda item: item["id"].casefold())
    if not refs:
        raise ProjectError(f"No PackageReference entries were found in {project_file}")
    return refs


def list_cached_packages(packages_cache: Path) -> list[dict[str, str]]:
    """List complete package ID/version folders in a NuGet global cache."""
    result: list[dict[str, str]] = []
    if not packages_cache.is_dir():
        return result
    for id_dir in sorted((p for p in packages_cache.iterdir() if p.is_dir()), key=lambda p: p.name.casefold()):
        for version_dir in sorted((p for p in id_dir.iterdir() if p.is_dir()), key=lambda p: p.name.casefold()):
            if any(version_dir.glob("*.nupkg")):
                result.append({"id": id_dir.name, "version": version_dir.name})
    return result


def merge_package_cache(source: Path, destination: Path) -> int:
    """Merge existing user-managed package versions without replacing files."""
    if not source.is_dir():
        return 0
    destination.mkdir(parents=True, exist_ok=True)
    merged = 0
    for item in list_cached_packages(source):
        source_version = source / item["id"] / item["version"]
        destination_version = destination / item["id"].lower() / item["version"].lower()
        for file_path in source_version.rglob("*"):
            if not file_path.is_file():
                continue
            target = destination_version / file_path.relative_to(source_version)
            if not target.exists():
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(file_path, target)
        merged += 1
    return merged


def copy_resolved_packages(
    packages_cache: Path,
    module_packages: Path,
    packages: list[dict[str, str]],
    emit: Callable[[str], None],
    sdk_packs_root: Path | None = None,
) -> tuple[list[dict[str, str]], list[dict[str, str]]]:
    """Copy restored global NuGet packages and identify SDK-provided packs.

    Some package identities in project.assets.json are supplied directly by
    the installed SDK under `packs/`, rather than by the NuGet global-packages
    folder. Those must not be treated as missing NuGet downloads.
    """
    module_packages.mkdir(parents=True, exist_ok=True)
    copied_packages: list[dict[str, str]] = []
    sdk_packs: list[dict[str, str]] = []
    missing: list[str] = []

    for item in packages:
        package_id = item["id"]
        version = item["version"]
        source = packages_cache / package_id.lower() / version.lower()
        if not source.is_dir():
            # Be tolerant of a cache whose on-disk ID/version casing differs.
            id_dir = next(
                (p for p in packages_cache.iterdir() if p.is_dir() and p.name.casefold() == package_id.casefold()),
                None,
            ) if packages_cache.is_dir() else None
            source = next(
                (p for p in id_dir.iterdir() if p.is_dir() and p.name.casefold() == version.casefold()),
                None,
            ) if id_dir else source

        if source.is_dir():
            destination = module_packages / package_id.lower() / version.lower()
            destination.parent.mkdir(parents=True, exist_ok=True)
            if destination.exists():
                shutil.rmtree(destination)
            shutil.copytree(source, destination)
            copied_packages.append(item)
            continue

        sdk_pack = None
        if sdk_packs_root is not None:
            id_dir = next(
                (p for p in sdk_packs_root.iterdir() if p.is_dir() and p.name.casefold() == package_id.casefold()),
                None,
            ) if sdk_packs_root.is_dir() else None
            sdk_pack = next(
                (p for p in id_dir.iterdir() if p.is_dir() and p.name.casefold() == version.casefold()),
                None,
            ) if id_dir else None
        if sdk_pack is not None:
            sdk_packs.append(item)
        else:
            missing.append(f"{package_id}/{version}")

    if missing:
        raise ProjectError(
            "Resolved NuGet packages are missing from the persistent global-packages cache "
            "and are not supplied by the SDK packs directory: " + ", ".join(missing[:20])
        )

    emit(
        f"Copied {len(copied_packages)} NuGet package folders into the portable cache; "
        f"{len(sdk_packs)} package identities are supplied by the SDK packs directory."
    )
    return copied_packages, sdk_packs

