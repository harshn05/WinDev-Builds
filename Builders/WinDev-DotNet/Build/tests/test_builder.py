from __future__ import annotations

import json
import tempfile
import unittest
import zipfile
import sys
from unittest.mock import patch
from pathlib import Path

BUILD_DIR = Path(__file__).resolve().parents[1]
if str(BUILD_DIR) not in sys.path:
    sys.path.insert(0, str(BUILD_DIR))

from windev_dotnet.archive import ArchiveError, safe_extract_zip
from windev_dotnet.config import load_config
from windev_dotnet.project import (
    ProjectError,
    copy_resolved_packages,
    create_dotnet_environment,
    derive_sdk_channel,
    list_cached_packages,
    merge_package_cache,
    promote_transitive_references,
    read_direct_package_references,
    update_and_restore_project,
)
from windev_dotnet.cli import _local_project_candidate, shutdown_dotnet_build_servers
from windev_dotnet.releases import ReleaseError, select_sdk_asset
from windev_dotnet.validator import ValidationError, validate_module


class ReleaseSelectionTests(unittest.TestCase):
    def test_selects_latest_stable_win_x64_binary_zip(self):
        digest = "a" * 128
        index = {"releases-index": [{"channel-version": "11.0", "latest-sdk": "11.0.100", "releases.json": "https://example.test/11.json"}]}
        releases = {
            "releases": [
                {"release-version": "11.0.0-preview.1", "release-date": "2026-03-01", "sdks": [
                    {"version": "11.0.100-preview.1", "files": []}
                ]},
                {"release-version": "11.0.0", "release-date": "2026-11-10", "sdks": [
                    {"version": "11.0.100", "files": [
                        {"rid": "win-x64", "name": "dotnet-sdk-win-x64.zip", "url": "https://builds.dotnet.microsoft.com/dotnet/Sdk/11.0.100/dotnet-sdk-11.0.100-win-x64.zip", "hash": digest},
                        {"rid": "win-x64", "name": "dotnet-sdk-win-x64.exe", "url": "https://builds.dotnet.microsoft.com/dotnet/Sdk/11.0.100/dotnet-sdk-11.0.100-win-x64.exe", "hash": digest},
                    ]}
                ]},
            ]
        }
        asset = select_sdk_asset("11.0", index, releases, release_metadata_url="https://example.test/11.json")
        self.assertEqual(asset.version, "11.0.100")
        self.assertEqual(asset.file_name, "dotnet-sdk-11.0.100-win-x64.zip")
        self.assertEqual(asset.sha512, digest)

    def test_sdk_patch_version_is_taken_from_release_index_not_filename_assumption(self):
        digest = "b" * 128
        index = {"releases-index": [{"channel-version": "11.0", "latest-sdk": "11.0.104", "releases.json": "https://example.test/11.json"}]}
        releases = {"releases": [{"release-version": "11.0.4", "release-date": "2026-12-01", "sdks": [
            {"version": "11.0.104", "files": [
                {"rid": "win-x64", "name": "dotnet-sdk-win-x64.zip", "url": "https://builds.dotnet.microsoft.com/dotnet/Sdk/11.0.104/dotnet-sdk-11.0.104-win-x64.zip", "hash": digest}
            ]}
        ]}]}
        asset = select_sdk_asset("11.0", index, releases)
        self.assertEqual(asset.version, "11.0.104")
        self.assertEqual(asset.file_name, "dotnet-sdk-11.0.104-win-x64.zip")

    def test_rejects_missing_sha512(self):
        index = {"releases-index": [{"channel-version": "11.0"}]}
        releases = {"releases": [{"release-version": "11.0.0", "sdks": [
            {"version": "11.0.100", "files": [{"rid": "win-x64", "name": "dotnet-sdk-win-x64.zip", "url": "https://builds.dotnet.microsoft.com/dotnet/Sdk/11.0.100/dotnet-sdk-11.0.100-win-x64.zip", "hash": "bad"}]}
        ]}]}
        with self.assertRaises(ReleaseError):
            select_sdk_asset("11.0", index, releases)


class ArchiveTests(unittest.TestCase):
    def test_extracts_normal_zip(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            archive = root / "sdk.zip"
            with zipfile.ZipFile(archive, "w") as zf:
                zf.writestr("dotnet.exe", b"dotnet")
                zf.writestr("sdk/11.0.100/test.txt", b"ok")
            target = root / "out"
            safe_extract_zip(archive, target)
            self.assertEqual((target / "dotnet.exe").read_bytes(), b"dotnet")
            self.assertTrue((target / "sdk/11.0.100/test.txt").is_file())

    def test_rejects_zip_slip(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            archive = root / "bad.zip"
            with zipfile.ZipFile(archive, "w") as zf:
                zf.writestr("../outside.txt", b"bad")
            with self.assertRaises(ArchiveError):
                safe_extract_zip(archive, root / "out")


class ProjectTests(unittest.TestCase):
    def test_derives_sdk_channel_from_project_target_framework(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp) / "App.csproj"
            project.write_text(
                '<Project Sdk="Microsoft.NET.Sdk"><PropertyGroup><TargetFramework>net11.0</TargetFramework></PropertyGroup></Project>',
                encoding="utf-8",
            )
            channel, frameworks = derive_sdk_channel(project)
            self.assertEqual(channel, "11.0")
            self.assertEqual(frameworks, ["net11.0"])

    def test_derives_highest_channel_for_multi_target_project(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp) / "App.csproj"
            project.write_text(
                '<Project><PropertyGroup><TargetFrameworks>net10.0;net11.0-windows</TargetFrameworks></PropertyGroup></Project>',
                encoding="utf-8",
            )
            channel, frameworks = derive_sdk_channel(project)
            self.assertEqual(channel, "11.0")
            self.assertEqual(frameworks, ["net10.0", "net11.0-windows"])

    def test_rejects_target_framework_without_supported_sdk_channel(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp) / "App.csproj"
            project.write_text(
                '<Project><PropertyGroup><TargetFramework>netstandard2.0</TargetFramework></PropertyGroup></Project>',
                encoding="utf-8",
            )
            with self.assertRaisesRegex(ProjectError, "Could not infer"):
                derive_sdk_channel(project)

    def test_reads_package_references(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp) / "App.csproj"
            project.write_text(
                '<Project><ItemGroup><PackageReference Include="Avalonia" Version="12.2.0" />'
                '<PackageReference Include="Avalonia.Desktop"><Version>12.2.0</Version></PackageReference>'
                '</ItemGroup></Project>',
                encoding="utf-8",
            )
            refs = read_direct_package_references(project)
            self.assertEqual(refs, [
                {"id": "Avalonia", "version": "12.2.0"},
                {"id": "Avalonia.Desktop", "version": "12.2.0"},
            ])

    def test_update_cycle_promotes_new_transitives_until_graph_converges(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            project_root = root / "project"
            project_file = project_root / "managed" / "MicrostructureStudio.csproj"
            project_file.parent.mkdir(parents=True)
            project_file.write_text(
                '<Project><ItemGroup><PackageReference Include="Avalonia" Version="12.2.0" />'
                '</ItemGroup></Project>',
                encoding="utf-8",
            )
            assets_path = project_file.parent / "obj" / "project.assets.json"
            restore_graphs = [
                ["Avalonia/12.2.0"],  # project as authored (baseline)
                ["Avalonia/12.2.0", "SkiaSharp/3.119.4"],
                ["Avalonia/12.2.0", "SkiaSharp/3.119.4", "HarfBuzzSharp/8.3.1.3"],
                ["Avalonia/12.2.0", "SkiaSharp/3.119.4", "HarfBuzzSharp/8.3.1.3"],
            ]
            call_state = {"restore": 0, "update": 0}

            def fake_run_command(command, cwd, env, log_path, emit):
                if len(command) > 1 and command[1] == "package":
                    call_state["update"] += 1
                    return 2, "No packages needed updating."
                if len(command) > 1 and command[1] == "restore":
                    graph = restore_graphs[call_state["restore"]]
                    call_state["restore"] += 1
                    assets_path.parent.mkdir(parents=True, exist_ok=True)
                    libraries = {
                        identity: {"type": "package"}
                        for identity in graph
                    }
                    assets_path.write_text(json.dumps({
                        "libraries": libraries,
                        "project": {"frameworks": {"net11.0": {}}},
                    }), encoding="utf-8")
                    return 0, "Restore succeeded."
                raise AssertionError(f"Unexpected command: {command}")

            with patch("windev_dotnet.project.run_command", side_effect=fake_run_command):
                result = update_and_restore_project(
                    dotnet_exe=root / "dotnet.exe",
                    project_file=project_file,
                    project_root=project_root,
                    env={},
                    restore_rid="win-x64",
                    self_contained=True,
                    log_path=root / "build.log",
                    emit=lambda _message: None,
                )

            self.assertEqual(call_state["update"], 3)
            self.assertEqual(call_state["restore"], 4)
            self.assertEqual(
                {item["id"] for item in result["promoted_transitive_packages"]},
                {"SkiaSharp", "HarfBuzzSharp"},
            )
            self.assertEqual(result["package_count"], 3)
            self.assertEqual(result["baseline_package_count"], 1)
            self.assertEqual(
                {(item["id"], item["version"]) for item in result["cached_packages"]},
                {("Avalonia", "12.2.0"), ("SkiaSharp", "3.119.4"), ("HarfBuzzSharp", "8.3.1.3")},
            )

    def test_merges_existing_user_package_cache_without_overwriting(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source_root = root / "existing"
            destination_root = root / "persistent"
            source = source_root / "skiasharp.nativeassets.win32" / "3.119.4"
            destination = destination_root / "skiasharp.nativeassets.win32" / "3.119.4"
            source.mkdir(parents=True)
            destination.mkdir(parents=True)
            (source / "skiasharp.nativeassets.win32.3.119.4.nupkg").write_bytes(b"seed")
            (source / ".nupkg.metadata").write_text("metadata", encoding="utf-8")
            (destination / "existing.marker").write_text("keep", encoding="utf-8")

            merged = merge_package_cache(source_root, destination_root)

            self.assertEqual(merged, 1)
            self.assertTrue((destination / "skiasharp.nativeassets.win32.3.119.4.nupkg").is_file())
            self.assertEqual((destination / "existing.marker").read_text(encoding="utf-8"), "keep")
            self.assertEqual(
                list_cached_packages(destination_root),
                [{"id": "skiasharp.nativeassets.win32", "version": "3.119.4"}],
            )

    def test_copies_nuget_packages_and_skips_sdk_owned_packs(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cache = root / "global-packages"
            module_packages = root / "module" / "NuGet" / "Packages"
            sdk_packs = root / "module" / "packs"
            nuget_package = cache / "avalonia" / "12.2.0"
            sdk_pack = sdk_packs / "Microsoft.NETCore.App.Ref" / "11.0.0"
            nuget_package.mkdir(parents=True)
            sdk_pack.mkdir(parents=True)
            (nuget_package / "avalonia.12.2.0.nupkg").write_bytes(b"package")
            packages = [
                {"id": "Avalonia", "version": "12.2.0"},
                {"id": "Microsoft.NETCore.App.Ref", "version": "11.0.0"},
            ]
            copied, sdk_only = copy_resolved_packages(
                cache, module_packages, packages, lambda _message: None, sdk_packs_root=sdk_packs
            )
            self.assertEqual(copied, [{"id": "Avalonia", "version": "12.2.0"}])
            self.assertEqual(sdk_only, [{"id": "Microsoft.NETCore.App.Ref", "version": "11.0.0"}])
            self.assertTrue((module_packages / "avalonia" / "12.2.0" / "avalonia.12.2.0.nupkg").is_file())

    def test_fails_when_resolved_nuget_package_is_missing(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with self.assertRaisesRegex(Exception, "Resolved NuGet packages are missing"):
                copy_resolved_packages(
                    root / "empty-cache",
                    root / "module-packages",
                    [{"id": "Avalonia", "version": "12.2.0"}],
                    lambda _message: None,
                    sdk_packs_root=root / "sdk-packs",
                )

    def test_promotes_transitives_but_not_sdk_runtime_packs(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp) / "App.csproj"
            project.write_text(
                '<Project Sdk="Microsoft.NET.Sdk"><ItemGroup>'
                '<PackageReference Include="Avalonia" Version="12.2.0" />'
                '</ItemGroup></Project>',
                encoding="utf-8",
            )
            packages = [
                {"id": "Avalonia", "version": "12.2.0"},
                {"id": "SkiaSharp", "version": "3.119.4"},
                {"id": "Microsoft.NETCore.App.Runtime.win-x64", "version": "11.0.0"},
            ]
            promoted = promote_transitive_references(project, packages, [{"id": "Avalonia", "version": "12.2.0"}])
            self.assertEqual(promoted, [{"id": "SkiaSharp", "version": "3.119.4"}])
            refs = read_direct_package_references(project)
            self.assertEqual({item["id"] for item in refs}, {"Avalonia", "SkiaSharp"})


class DotNetProcessLifetimeTests(unittest.TestCase):
    def test_environment_disables_persistent_msbuild_servers_and_node_reuse(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            module = root / "module"
            module.mkdir()
            env = create_dotnet_environment(
                module_dir=module,
                work_dir=root / "work",
                packages_cache=root / "cache" / "packages",
                http_cache=root / "cache" / "http",
                plugins_cache=root / "cache" / "plugins",
                scratch=root / "cache" / "scratch",
            )
        self.assertEqual(env["DOTNET_CLI_DO_NOT_USE_MSBUILD_SERVER"], "1")
        self.assertEqual(env["DOTNET_CLI_USE_MSBUILD_SERVER"], "false")
        self.assertEqual(env["MSBUILDDISABLENODEREUSE"], "1")

    def test_shutdown_invokes_candidate_sdk_build_server_shutdown(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            module = root / "module"
            module.mkdir()
            (module / "dotnet.exe").write_bytes(b"stub")
            expected_command = [str(module / "dotnet.exe"), "build-server", "shutdown"]
            with patch("windev_dotnet.cli.run_command", return_value=(0, "Shutting down MSBuild server...")) as run:
                shutdown_dotnet_build_servers(
                    module, {}, root / "build.log", lambda _message: None, required=True
                )
            self.assertEqual(run.call_args.args[0], expected_command)

    def test_shutdown_failure_is_fatal_before_publish_when_required(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            module = root / "module"
            module.mkdir()
            (module / "dotnet.exe").write_bytes(b"stub")
            with patch("windev_dotnet.cli.run_command", return_value=(1, "shutdown failed")):
                with self.assertRaisesRegex(RuntimeError, "Could not shut down"):
                    shutdown_dotnet_build_servers(
                        module, {}, root / "build.log", lambda _message: None, required=True
                    )


class ProjectSourceTests(unittest.TestCase):
    def test_prefers_sibling_local_microstructurestudio_checkout(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "WinDev-Builds"
            local_project = Path(tmp) / "MicrostructureStudio" / "managed" / "MicrostructureStudio.csproj"
            root.mkdir(parents=True)
            local_project.parent.mkdir(parents=True)
            local_project.write_text("<Project />", encoding="utf-8")
            config = {
                "project": {
                    "repository": "https://github.com/harshn05/MicrostructureStudio",
                    "project_path": "managed/MicrostructureStudio.csproj",
                }
            }
            self.assertEqual(_local_project_candidate(root, config), local_project)


class ConfigTests(unittest.TestCase):
    def test_loads_runtime_config(self):
        config_path = Path(__file__).resolve().parents[1] / "config" / "runtime.toml"
        config = load_config(config_path)
        self.assertNotIn("channel", config["dotnet"])
        self.assertEqual(config["nuget"]["restore_rid"], "win-x64")


class ValidatorTests(unittest.TestCase):
    def test_accepts_expected_module_layout_without_running_exe(self):
        with tempfile.TemporaryDirectory() as tmp:
            module = Path(tmp)
            for relative in (
                "host/fxr/11.0.0", "sdk/11.0.100", "packs/Microsoft.NETCore.App.Ref/11.0.0",
                "packs/Microsoft.NETCore.App.Host.win-x64/11.0.0", "shared/Microsoft.NETCore.App/11.0.0",
                "NuGet/Packages/example.package/1.0.0",
                "NuGet/HttpCache", "NuGet/PluginsCache",
            ):
                (module / relative).mkdir(parents=True, exist_ok=True)
            for relative in ("dotnet.exe", "LICENSE.txt", "ThirdPartyNotices.txt", "dnx.cmd", "Build-Manifest.json", "README.md"):
                (module / relative).write_bytes(b"x")
            (module / "NuGet/Packages/example.package/1.0.0/example.package.1.0.0.nupkg").write_bytes(b"x")
            (module / "NuGet/PackageInventory.json").write_text(json.dumps({
                "sdk_version": "11.0.100", "packages": [{"id": "Example.Package", "version": "1.0.0"}]
            }), encoding="utf-8")
            result = validate_module(module, run_dotnet=False)
            self.assertTrue(result["validated"])
            self.assertEqual(result["package_count"], 1)

    def test_accepts_minimal_module_with_empty_nuget_packages_directory(self):
        with tempfile.TemporaryDirectory() as tmp:
            module = Path(tmp)
            for relative in (
                "host/fxr/11.0.0", "sdk/11.0.100", "packs/Microsoft.NETCore.App.Ref/11.0.0",
                "packs/Microsoft.NETCore.App.Host.win-x64/11.0.0", "shared/Microsoft.NETCore.App/11.0.0",
                "NuGet/Packages", "NuGet/HttpCache", "NuGet/PluginsCache",
            ):
                (module / relative).mkdir(parents=True, exist_ok=True)
            for relative in ("dotnet.exe", "LICENSE.txt", "ThirdPartyNotices.txt", "dnx.cmd", "Build-Manifest.json", "README.md"):
                (module / relative).write_bytes(b"x")
            (module / "NuGet/PackageInventory.json").write_text(json.dumps({
                "build_mode": "minimal", "sdk_version": "11.0.100", "packages": [], "package_count": 0
            }), encoding="utf-8")
            result = validate_module(module, run_dotnet=False)
            self.assertTrue(result["validated"])
            self.assertEqual(result["build_mode"], "minimal")
            self.assertEqual(result["package_count"], 0)

    def test_rejects_packages_in_minimal_module(self):
        with tempfile.TemporaryDirectory() as tmp:
            module = Path(tmp)
            for relative in (
                "host/fxr/11.0.0", "sdk/11.0.100", "packs/Microsoft.NETCore.App.Ref/11.0.0",
                "packs/Microsoft.NETCore.App.Host.win-x64/11.0.0", "shared/Microsoft.NETCore.App/11.0.0",
                "NuGet/Packages/example.package", "NuGet/HttpCache", "NuGet/PluginsCache",
            ):
                (module / relative).mkdir(parents=True, exist_ok=True)
            for relative in ("dotnet.exe", "LICENSE.txt", "ThirdPartyNotices.txt", "dnx.cmd", "Build-Manifest.json", "README.md"):
                (module / relative).write_bytes(b"x")
            (module / "NuGet/PackageInventory.json").write_text(json.dumps({
                "build_mode": "minimal", "sdk_version": "11.0.100", "packages": [], "package_count": 0
            }), encoding="utf-8")
            with self.assertRaisesRegex(ValidationError, "must not contain installed packages"):
                validate_module(module, run_dotnet=False)

    def test_rejects_missing_dotnet_exe(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValidationError):
                validate_module(Path(tmp), run_dotnet=False)


if __name__ == "__main__":
    unittest.main()
