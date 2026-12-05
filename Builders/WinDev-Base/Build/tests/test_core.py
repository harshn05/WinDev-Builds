from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
import unittest
import zipfile
from unittest.mock import patch
from pathlib import Path

import sys

BUILD = Path(__file__).resolve().parents[1]
if str(BUILD) not in sys.path:
    sys.path.insert(0, str(BUILD))

from windev_build.archive import extract_archive
from windev_build.installer import merge_tree, _copy_selected, _find_windows_terminal_root, install_package
from windev_build.config import load_config
from windev_build.cli import select_packages
from windev_build.github import resolve_github_release
from windev_build.models import Package, ResolvedPackage


class CoreTests(unittest.TestCase):
    @patch("windev_build.archive.subprocess.run")
    def test_portable_git_7z_sfx_uses_7zip(self, run):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            archive = root / "PortableGit-2.56.1-64-bit.7z.exe"
            archive.write_bytes(b"MZ-self-extracting-7z-fixture")
            tool = root / "7z.exe"
            tool.write_bytes(b"7z")
            destination = root / "payload"

            extract_archive(archive, destination, tool)

            run.assert_called_once_with(
                [str(tool), "x", str(archive), f"-o{destination}", "-y"],
                check=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
            )
            self.assertTrue(destination.is_dir())

    def test_zip_extraction_rejects_path_traversal(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            archive = root / "bad.zip"
            with zipfile.ZipFile(archive, "w") as z:
                z.writestr("../outside.txt", "bad")
            with self.assertRaises(RuntimeError):
                extract_archive(archive, root / "out")

    def test_merge_preserves_custom_file(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / "src"
            target = root / "dst"
            source.mkdir()
            target.mkdir()
            (source / "settings.json").write_text("vendor")
            (source / "binary.exe").write_text("new")
            (target / "settings.json").write_text("custom")
            merge_tree(source, target, ("settings.json",))
            self.assertEqual((target / "settings.json").read_text(), "custom")
            self.assertEqual((target / "binary.exe").read_text(), "new")

    def test_packages_config_loads(self):
        config_path = Path(__file__).resolve().parents[1] / "config" / "packages.toml"
        packages, required = load_config(config_path)
        names = {item.name for item in packages}
        self.assertIn("oh_my_posh", names)
        self.assertIn("windows_terminal", names)
        self.assertIn("_Tools", required)

    def test_minimal_package_selection_includes_only_enabled_required(self):
        config_path = Path(__file__).resolve().parents[1] / "config" / "packages.toml"
        packages, _ = load_config(config_path)

        selected = select_packages(packages, full=False)

        self.assertTrue(selected)
        self.assertTrue(all(item.enabled and item.required for item in selected))
        self.assertEqual(
            {item.name for item in selected},
            {item.name for item in packages if item.enabled and item.required},
        )

    def test_full_package_selection_includes_all_enabled_packages(self):
        config_path = Path(__file__).resolve().parents[1] / "config" / "packages.toml"
        packages, _ = load_config(config_path)

        selected = select_packages(packages, full=True)

        self.assertTrue(selected)
        self.assertEqual(
            {item.name for item in selected},
            {item.name for item in packages if item.enabled},
        )

    @patch.dict(os.environ, {"GITHUB_TOKEN": "test-token"})
    @patch("windev_build.github._get_json")
    def test_github_release_asset_regex(self, get_json):
        get_json.return_value = {
            "tag_name": "v1.2.3",
            "assets": [
                {"name": "tool-symbols.zip", "browser_download_url": "https://example/symbols.zip"},
                {"name": "tool-windows-x64.zip", "browser_download_url": "https://example/tool.zip"},
            ],
        }
        package = Package(
            name="sample", enabled=True, required=True,
            source_type="github_release", source="owner/repo",
            asset_pattern=r"windows-x64\.zip$", install_type="zip_merge",
            destination="sample",
        )
        result = resolve_github_release(package)
        self.assertEqual(result.version, "v1.2.3")
        self.assertEqual(result.name, "tool-windows-x64.zip")



    @patch("windev_build.github._request")
    def test_github_release_html_resolver_avoids_api(self, request):
        class FakeResponse:
            def __init__(self, url, body=b""):
                self.url = url
                self.body = body
            def __enter__(self):
                return self
            def __exit__(self, *args):
                return False
            def geturl(self):
                return self.url
            def read(self, *args):
                if args:
                    return self.body[:args[0]]
                return self.body

        request.side_effect = [
            FakeResponse("https://github.com/owner/repo/releases/tag/v2.0.0"),
            FakeResponse(
                "https://github.com/owner/repo/releases/expanded_assets/v2.0.0",
                b'<a href="/owner/repo/releases/download/v2.0.0/tool-windows-x64.zip">tool</a>',
            ),
        ]
        package = Package(
            name="sample", enabled=True, required=True,
            source_type="github_release", source="owner/repo",
            asset_pattern=r"windows-x64\.zip$", install_type="zip_merge",
            destination="sample",
        )
        with patch.dict(os.environ, {}, clear=True):
            result = resolve_github_release(package)
        self.assertEqual(result.version, "v2.0.0")
        self.assertEqual(result.name, "tool-windows-x64.zip")
        self.assertEqual(request.call_count, 2)

    @patch("windev_build.github._request")
    def test_release_metadata_cache_prevents_repeat_requests(self, request):
        from windev_build.github import resolve_github_release
        class FakeResponse:
            def __init__(self, url, body=b""):
                self.url, self.body = url, body
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def geturl(self): return self.url
            def read(self, *args): return self.body[:args[0]] if args else self.body
        request.side_effect = [
            FakeResponse("https://github.com/owner/repo/releases/tag/v2.0.0"),
            FakeResponse("https://github.com/owner/repo/releases/expanded_assets/v2.0.0",
                         b'<a href="/owner/repo/releases/download/v2.0.0/tool.zip">tool</a>')
        ]
        package = Package(
            name="sample", enabled=True, required=True, source_type="github_release",
            source="owner/repo", asset_pattern=r"tool\.zip$", install_type="zip_merge",
            destination="sample"
        )
        with tempfile.TemporaryDirectory() as temp, patch.dict(os.environ, {}, clear=True):
            first = resolve_github_release(package, Path(temp))
            second = resolve_github_release(package, Path(temp))
        self.assertEqual(first, second)
        self.assertEqual(request.call_count, 2)

    def test_windows_terminal_versioned_folder_is_flattened(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            payload = root / "payload"
            versioned = payload / "terminal-1.25.3131.0"
            versioned.mkdir(parents=True)
            (versioned / "WindowsTerminal.exe").write_text("exe")
            (versioned / "WindowsTerminal.dll").write_text("dll")
            (versioned / "settings").mkdir()
            (versioned / "settings" / "settings.json").write_text("{}")

            app_root = _find_windows_terminal_root(payload)
            target = root / "terminal"
            merge_tree(app_root, target, ("settings/**", ".portable"))

            self.assertTrue((target / "WindowsTerminal.exe").is_file())
            self.assertTrue((target / "WindowsTerminal.dll").is_file())
            self.assertFalse((target / "terminal-1.25.3131.0").exists())
            self.assertFalse((target / "settings" / "settings.json").exists())

    def test_selective_copy_requires_all_named_files(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / "src"
            source.mkdir()
            (source / "one.ttf").write_text("font")
            with self.assertRaises(RuntimeError):
                _copy_selected(source, root / "dst", ("one.ttf", "two.ttf"), {})


    def test_optional_tool_sources_and_cpldd_package(self):
        config_path = Path(__file__).resolve().parents[1] / "config" / "packages.toml"
        packages, _ = load_config(config_path)
        by_name = {item.name: item for item in packages}
        self.assertIn("cpldd", by_name)
        self.assertTrue(by_name["cpldd"].enabled)
        self.assertEqual(by_name["cpldd"].source, "harshn05/cpldd")
        self.assertEqual(by_name["cpldd"].asset_pattern, r"^cpldd\.zip$")
        self.assertEqual(by_name["cpldd"].install_type, "zip_select")
        self.assertEqual(by_name["cpldd"].destination, "_Tools")
        self.assertEqual(by_name["cpldd"].include, ("cpldd.exe",))
        self.assertTrue(by_name["cppcheck"].enabled)
        self.assertEqual(by_name["cppcheck"].source, "cppcheck-opensource/cppcheck")
        self.assertTrue(by_name["graphviz"].enabled)
        self.assertEqual(
            by_name["graphviz"].source,
            "https://gitlab.com/api/v4/projects/4207231/packages/generic/graphviz-releases/16.1.1/windows_10_cmake_Release_Graphviz-16.1.1-win64.zip",
        )
        self.assertTrue(by_name["swigwin"].enabled)
        self.assertTrue(by_name["vscode"].enabled)
        self.assertTrue(by_name["neovim"].enabled)

    def test_inventory_requires_cpldd_exe_but_not_python_script(self):
        from windev_build.validator import STANDALONE_FILES
        self.assertIn("cpldd.exe", STANDALONE_FILES)
        self.assertNotIn("cpldd.py", STANDALONE_FILES)
        self.assertNotIn("MarkdownEditor.exe", STANDALONE_FILES)
        self.assertIn("tinta.exe", STANDALONE_FILES)
        self.assertIn("tokei.exe", STANDALONE_FILES)

    def test_cppcheck_msi_uses_admin_layout_and_copies_runtime_dlls(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            msi = root / "cppcheck.msi"
            msi.write_bytes(b"fake msi")
            result = ResolvedPackage(
                package=Package(
                    name="cppcheck", enabled=True, required=False,
                    source_type="github_release", source="cppcheck-opensource/cppcheck",
                    asset_pattern=r"cppcheck.*\.msi$", install_type="program_folder",
                    destination="_Tools/Cppcheck", executable="cppcheck.exe", strip_root=True,
                ),
                version="2.22.0", url="https://example/cppcheck.msi",
                asset_name="cppcheck.msi", download_path=msi, status="Downloaded",
            )

            def fake_admin_extract(_msi, destination):
                app = destination / "PFiles" / "Cppcheck"
                system = destination / "PFiles" / "System64"
                app.mkdir(parents=True)
                system.mkdir(parents=True)
                (app / "cppcheck.exe").write_text("exe")
                (app / "cppcheckgui.exe").write_text("gui")
                (app / "addons").mkdir()
                (app / "addons" / "misra.py").write_text("addon")
                (system / "vcruntime140.dll").write_text("runtime")
                (system / "msvcp140.dll").write_text("runtime")

            with patch("windev_build.installer._extract_cppcheck_msi", side_effect=fake_admin_extract):
                install_package(result, root, root / "work", None)

            target = root / "_Tools" / "Cppcheck"
            self.assertTrue((target / "cppcheck.exe").is_file())
            self.assertTrue((target / "cppcheckgui.exe").is_file())
            self.assertTrue((target / "addons" / "misra.py").is_file())
            self.assertTrue((target / "vcruntime140.dll").is_file())
            self.assertTrue((target / "msvcp140.dll").is_file())

    def test_program_folder_preserves_bin_layout_for_neovim(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            payload = root / "payload"
            (payload / "nvim-win64" / "bin").mkdir(parents=True)
            (payload / "nvim-win64" / "share" / "nvim").mkdir(parents=True)
            (payload / "nvim-win64" / "bin" / "nvim.exe").write_text("exe")
            (payload / "nvim-win64" / "share" / "nvim" / "runtime.txt").write_text("rt")
            result = ResolvedPackage(
                package=Package(
                    name="neovim", enabled=True, required=False,
                    source_type="direct", source="x", asset_pattern="",
                    install_type="program_folder", destination="_Tools/nvim",
                    executable="nvim.exe", strip_root=True,
                ),
                version="v", url="x", asset_name="x", download_path=root/"nvim.zip",
                status="Downloaded",
            )
            # Installer extracts the archive; mock the extraction step to reuse fixture.
            result.download_path.write_text("fixture")
            with patch("windev_build.installer.extract_archive", side_effect=lambda a, d, sz: shutil.copytree(payload, d, dirs_exist_ok=True)):
                install_package(result, root, root/"work", None)
            self.assertTrue((root / "_Tools" / "nvim" / "bin" / "nvim.exe").is_file())
            self.assertTrue((root / "_Tools" / "nvim" / "share" / "nvim" / "runtime.txt").is_file())


    @patch("windev_build.github._request")
    def test_gitlab_release_asset_resolver(self, request):
        class FakeResponse:
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def read(self, *args):
                return json.dumps({
                    "assets": {"links": [{
                        "name": "graphviz-14.1.5-win64.zip",
                        "url": "https://gitlab.com/example/graphviz.zip",
                        "direct_asset_url": "https://gitlab.com/example/graphviz.zip",
                    }]}
                }).encode("utf-8")
        request.return_value = FakeResponse()
        from windev_build.github import resolve_gitlab_release
        package = Package(
            name="graphviz", enabled=True, required=False,
            source_type="gitlab_release", source="graphviz/graphviz@14.1.5",
            asset_pattern=r"graphviz-14\.1\.5.*win64.*\.zip$",
            install_type="program_folder", destination="_Tools/graphviz",
            executable="dot.exe",
        )
        result = resolve_gitlab_release(package)
        self.assertEqual(result.version, "14.1.5")
        self.assertEqual(result.name, "graphviz-14.1.5-win64.zip")


    def test_vscode_extension_list_parser_deduplicates(self):
        from windev_build.vscode_extensions import read_extension_ids
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "extensions.txt"
            path.write_text("# comment\nms-python.python\nMS-PYTHON.PYTHON\nredhat.java\n")
            self.assertEqual(read_extension_ids(path), ["ms-python.python", "redhat.java"])

    @patch("windev_build.vscode_extensions._request")
    def test_vscode_marketplace_resolver_selects_windows_x64(self, request):
        from windev_build.vscode_extensions import _marketplace_extension
        request.return_value = json.dumps({
            "results": [{"extensions": [{
                "displayName": "Sample",
                "versions": [
                    {"version": "1.0.0", "targetPlatform": "universal",
                     "lastUpdated": "2025-01-01", "files": [
                         {"assetType": "Microsoft.VisualStudio.Services.VSIXPackage",
                          "source": "https://example/universal.vsix"}]},
                    {"version": "1.1.0", "targetPlatform": "win32-x64",
                     "lastUpdated": "2025-02-01", "files": [
                         {"assetType": "Microsoft.VisualStudio.Services.VSIXPackage",
                          "source": "https://example/win.vsix"}]},
                ],
            }]}]
        }).encode()
        item = _marketplace_extension("sample.publisher")
        self.assertEqual(item["version"], "1.1.0")
        self.assertEqual(item["targetPlatform"], "win32-x64")
        self.assertEqual(item["downloadUrl"], "https://example/win.vsix")

    @patch("windev_build.vscode_extensions._request")
    def test_marketplace_query_uses_fully_qualified_extension_id(self, request):
        from windev_build.vscode_extensions import _marketplace_extension
        request.return_value = json.dumps({
            "results": [{"extensions": [{
                "displayName": "Cython",
                "versions": [{
                    "version": "0.1.0",
                    "targetPlatform": "universal",
                    "lastUpdated": "2026-01-01T00:00:00Z",
                    "files": [{
                        "assetType": "Microsoft.VisualStudio.Services.VSIXPackage",
                        "source": "https://example.invalid/cython.vsix",
                    }],
                }],
            }]}]
        }).encode()

        result = _marketplace_extension("ktnrg45.vscode-cython")
        args, _kwargs = request.call_args
        payload = json.loads(args[1].decode())
        self.assertEqual(payload["filters"][0]["criteria"], [
            {"filterType": 8, "value": "Microsoft.VisualStudio.Code"},
            {"filterType": 7, "value": "ktnrg45.vscode-cython"},
        ])
        self.assertEqual(result["id"], "ktnrg45.vscode-cython")
        self.assertEqual(result["version"], "0.1.0")


    @patch("windev_build.downloader.urllib.request.urlopen")
    @patch("windev_build.downloader.resolve_package")
    def test_download_cache_reuses_verified_archive(self, resolve, urlopen):
        from windev_build.downloader import download_one
        from windev_build.github import ReleaseAsset

        package = Package(
            name="sample", enabled=True, required=False,
            source_type="github_release", source="owner/repo",
            asset_pattern=r"sample\.zip$", install_type="zip_merge",
            destination="sample",
        )
        asset = ReleaseAsset(
            version="v1.2.3", name="sample.zip",
            url="https://example.invalid/sample.zip",
        )
        resolve.return_value = asset

        import io
        class FakeResponse(io.BytesIO):
            headers = {}
            def __enter__(self): return self
            def __exit__(self, *args): self.close()

        urlopen.return_value = FakeResponse(b"cached-archive")
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            first = download_one(package, root)
            self.assertEqual(first.status, "Downloaded")
            self.assertTrue(first.download_path.is_file())

            second = download_one(package, root)
            self.assertEqual(second.status, "Cached")
            self.assertEqual(second.sha256, first.sha256)
            self.assertEqual(urlopen.call_count, 1)

    @patch("windev_build.downloader.urllib.request.urlopen")
    @patch("windev_build.downloader.resolve_package")
    def test_download_cache_redownloads_corrupt_archive(self, resolve, urlopen):
        from windev_build.downloader import download_one
        from windev_build.github import ReleaseAsset

        package = Package(
            name="sample", enabled=True, required=False,
            source_type="github_release", source="owner/repo",
            asset_pattern=r"sample\.zip$", install_type="zip_merge",
            destination="sample",
        )
        resolve.return_value = ReleaseAsset(
            version="v1.2.3", name="sample.zip",
            url="https://example.invalid/sample.zip",
        )

        import io
        class FakeResponse(io.BytesIO):
            headers = {}
            def __enter__(self): return self
            def __exit__(self, *args): self.close()

        urlopen.side_effect = lambda *args, **kwargs: FakeResponse(b"good-archive")
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            first = download_one(package, root)
            first.download_path.write_bytes(b"corrupt")
            second = download_one(package, root)
            self.assertEqual(second.status, "Downloaded")
            self.assertEqual(second.download_path.read_bytes(), b"good-archive")
            self.assertEqual(urlopen.call_count, 2)


    def test_migrates_all_remaining_vsix_when_first_extension_already_extracted(self):
        import hashlib
        from windev_build.vscode_extensions import install_frozen_extensions
        with tempfile.TemporaryDirectory() as temp:
            vscode = Path(temp) / "vscode"
            frozen = vscode / "frozen-extensions"
            frozen.mkdir(parents=True)
            entries = []
            # First extension is already expanded, matching the user's reported state.
            first = frozen / "sample.one-1.0.0"
            first.mkdir()
            (first / "package.json").write_text(json.dumps({
                "publisher": "sample", "name": "one", "version": "1.0.0"
            }))
            entries.append({
                "id": "sample.one", "version": "1.0.0",
                "installedFolder": "sample.one-1.0.0",
            })

            for name, version in [("two", "2.0.0"), ("three", "3.0.0")]:
                vsix = frozen / f"sample.{name}-{version}.vsix"
                with zipfile.ZipFile(vsix, "w") as archive:
                    archive.writestr("extension/package.json", json.dumps({
                        "publisher": "sample", "name": name, "version": version
                    }))
                    archive.writestr("extension/out/main.js", "module.exports = {};")
                entries.append({
                    "id": f"sample.{name}", "version": version,
                    "file": vsix.name, "sha256": hashlib.sha256(vsix.read_bytes()).hexdigest(),
                })

            (frozen / "extensions.lock.json").write_text(json.dumps({
                "schemaVersion": 1, "extensions": entries, "failures": []
            }))
            self.assertEqual(install_frozen_extensions(vscode, frozen), 3)
            for entry in entries:
                folder = entry.get("installedFolder") or f"{entry['id']}-{entry['version']}"
                self.assertTrue((frozen / folder / "package.json").is_file())
            self.assertFalse(list(frozen.glob("*.vsix")))
            self.assertFalse((vscode / "data").exists())


    def test_hilleer_yaml_plus_json_is_excluded_from_extension_list(self):
        from windev_build.vscode_extensions import read_extension_ids
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "extensions.txt"
            path.write_text(
                "ms-python.python\nhilleer.yaml-plus-json\nredhat.java\n",
                encoding="utf-8",
            )
            self.assertEqual(
                read_extension_ids(path),
                ["ms-python.python", "redhat.java"],
            )

    def test_cleanup_removes_all_vsix_and_excluded_extension(self):
        from windev_build.vscode_extensions import install_frozen_extensions
        with tempfile.TemporaryDirectory() as temp:
            vscode = Path(temp) / "vscode"
            frozen = vscode / "frozen-extensions"
            frozen.mkdir(parents=True)

            supported = frozen / "sample.extension-1.0.0"
            supported.mkdir()
            (supported / "package.json").write_text(json.dumps({
                "publisher": "sample", "name": "extension", "version": "1.0.0"
            }), encoding="utf-8")

            excluded = frozen / "hilleer.yaml-plus-json-1.17.2"
            excluded.mkdir()
            (excluded / "package.json").write_text(json.dumps({
                "publisher": "hilleer", "name": "yaml-plus-json", "version": "1.17.2"
            }), encoding="utf-8")

            (frozen / "sample.extension-1.0.0.vsix").write_bytes(b"old installer")
            nested = frozen / ".vsix-staging"
            nested.mkdir()
            (nested / "leftover.vsix").write_bytes(b"partial installer")

            lock = {
                "schemaVersion": 2,
                "extensions": [
                    {
                        "id": "sample.extension",
                        "version": "1.0.0",
                        "installedFolder": "sample.extension-1.0.0",
                    },
                    {
                        "id": "hilleer.yaml-plus-json",
                        "version": "1.17.2",
                        "installedFolder": "hilleer.yaml-plus-json-1.17.2",
                    },
                ],
                "failures": [],
            }
            (frozen / "extensions.lock.json").write_text(
                json.dumps(lock), encoding="utf-8"
            )

            self.assertEqual(install_frozen_extensions(vscode, frozen), 1)
            self.assertTrue(supported.is_dir())
            self.assertFalse(excluded.exists())
            self.assertEqual(list(frozen.rglob("*.vsix")), [])
            updated = json.loads((frozen / "extensions.lock.json").read_text())
            self.assertEqual(
                [item["id"] for item in updated["extensions"]],
                ["sample.extension"],
            )
            self.assertFalse((vscode / "data").exists())


    def test_cleanup_removes_uppercase_nested_vsix_and_empty_data_dir(self):
        from windev_build.vscode_extensions import (
            _remove_all_vsix_files,
            _remove_empty_portable_data_dir,
        )
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            frozen = root / "frozen-extensions"
            nested = frozen / ".cache" / "partial"
            nested.mkdir(parents=True)
            (nested / "leftover.VSIX").write_bytes(b"installer")
            (frozen / "old.vsix").write_bytes(b"installer")
            self.assertEqual(_remove_all_vsix_files(frozen), [])
            self.assertEqual(
                [p for p in frozen.rglob("*") if p.is_file() and p.suffix.lower() == ".vsix"],
                [],
            )

            vscode = root / "vscode"
            data = vscode / "data"
            data.mkdir(parents=True)
            _remove_empty_portable_data_dir(vscode)
            self.assertFalse(data.exists())

    def test_cleanup_preserves_nonempty_data_dir(self):
        from windev_build.vscode_extensions import _remove_empty_portable_data_dir
        with tempfile.TemporaryDirectory() as temp:
            vscode = Path(temp) / "vscode"
            data = vscode / "data"
            data.mkdir(parents=True)
            (data / "user-data.txt").write_text("keep")
            _remove_empty_portable_data_dir(vscode)
            self.assertTrue((data / "user-data.txt").is_file())


    def test_additional_standalone_packages_are_configured_from_base(self):
        config_path = Path(__file__).resolve().parents[1] / "config" / "packages.toml"
        packages, _ = load_config(config_path)
        by_name = {item.name: item for item in packages}
        for name in ("jom", "just", "pandoc", "fs", "nano", "yazi", "seven_zip", "clang_format"):
            self.assertIn(name, by_name)
            self.assertTrue(by_name[name].enabled)
        self.assertIn("uvw.exe", by_name["uv"].include)
        self.assertEqual(by_name["fs"].source, "harshn05/fs")
        self.assertEqual(by_name["tinta"].source, "oipoistar/tinta")
        self.assertEqual(by_name["tokei"].source_type, "winget")
        self.assertEqual(by_name["tokei"].source, "XAMPPRocky.Tokei")
        self.assertEqual(by_name["zstd"].source, "meta/zstd")
        self.assertRegex("zstd-v1.5.7-win64.zip", by_name["zstd"].asset_pattern)
        self.assertEqual(by_name["fs"].install_type, "file")
        self.assertEqual(by_name["nano"].source_type, "winget")
        self.assertEqual(by_name["nano"].source, "GNU.Nano")
        self.assertEqual(by_name["nano"].architecture, "neutral")

    def test_cmake_program_folder_keeps_bin_share_and_doc_layout(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            payload = root / "payload"
            package_root = payload / "cmake-4.2.0-windows-x86_64"
            (package_root / "bin").mkdir(parents=True)
            (package_root / "share" / "cmake-4.2.0" / "Modules").mkdir(parents=True)
            (package_root / "doc").mkdir()
            (package_root / "bin" / "cmake.exe").write_text("exe")
            (package_root / "share" / "cmake-4.2.0" / "Modules" / "Test.cmake").write_text("module")
            (package_root / "doc" / "cmake.txt").write_text("doc")
            archive = root / "cmake.zip"
            archive.write_text("fixture")
            result = ResolvedPackage(
                package=Package(
                    name="cmake", enabled=True, required=False, source_type="direct",
                    source="x", asset_pattern="", install_type="program_folder",
                    destination="_Tools/cmake", executable="cmake.exe", strip_root=True,
                ),
                version="v", url="x", asset_name="cmake.zip", download_path=archive, status="Downloaded",
            )
            with patch("windev_build.installer.extract_archive",
                       side_effect=lambda a, d, sz: shutil.copytree(payload, d, dirs_exist_ok=True)):
                install_package(result, root, root / "work", None)
            target = root / "_Tools" / "cmake"
            self.assertTrue((target / "bin" / "cmake.exe").is_file())
            self.assertTrue((target / "share" / "cmake-4.2.0" / "Modules" / "Test.cmake").is_file())
            self.assertTrue((target / "doc" / "cmake.txt").is_file())

    def test_tokei_winget_download_uses_x64_portable_installer_and_cache(self):
        from windev_build.downloader import download_one
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            pkg = Package(
                name="tokei", enabled=True, required=False,
                source_type="winget", source="XAMPPRocky.Tokei",
                asset_pattern="", install_type="file",
                destination="_Tools/tokei.exe",
            )
            fake = subprocess.CompletedProcess(
                args=[], returncode=0, stdout="Found Tokei [12.1.2]\nInstaller downloaded."
            )
            def fake_winget(command, **kwargs):
                winget_root = Path(command[command.index("--download-directory") + 1])
                downloaded = winget_root / "XAMPPRocky.Tokei_12.1.2_x64" / "tokei-x86_64-pc-windows-msvc.exe"
                downloaded.parent.mkdir(parents=True)
                downloaded.write_bytes(b"portable-tokei")
                return fake
            with patch("windev_build.downloader.shutil.which", return_value="winget.exe"), \
                 patch("windev_build.downloader.subprocess.run", side_effect=fake_winget) as run:
                result = download_one(pkg, root)
            self.assertEqual(result.version, "12.1.2")
            self.assertEqual(result.download_path.name, "tokei.exe")
            self.assertEqual(result.download_path.read_bytes(), b"portable-tokei")
            command = run.call_args.args[0]
            self.assertEqual(command[1:5], ["download", "--id", "XAMPPRocky.Tokei", "--exact"])
            self.assertIn("x64", command)

    def test_graphviz_full_zip_preserves_bin_and_runtime_dlls(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            payload = root / "payload"
            vendor = payload / "windows_10_cmake_Release_Graphviz-16.1.1-win64"
            (vendor / "bin").mkdir(parents=True)
            (vendor / "lib" / "graphviz").mkdir(parents=True)
            (vendor / "bin" / "dot.exe").write_text("dot")
            (vendor / "bin" / "libgcc_s_seh-1.dll").write_text("gcc")
            (vendor / "bin" / "libstdc++-6.dll").write_text("stdcpp")
            archive = root / "graphviz.zip"
            archive.write_text("fixture")
            result = ResolvedPackage(
                package=Package(
                    name="graphviz", enabled=True, required=False, source_type="direct",
                    source="https://example/graphviz.zip", asset_pattern="",
                    install_type="program_folder", destination="_Tools/graphviz",
                    executable="dot.exe", strip_root=True,
                ),
                version="16.1.1", url="https://example/graphviz.zip",
                asset_name="graphviz.zip", download_path=archive, status="Downloaded",
            )
            with patch("windev_build.installer.extract_archive",
                       side_effect=lambda a, d, sz: shutil.copytree(payload, d, dirs_exist_ok=True)):
                install_package(result, root, root / "work", None)
            target = root / "_Tools" / "graphviz"
            self.assertTrue((target / "bin" / "dot.exe").is_file())
            self.assertTrue((target / "bin" / "libgcc_s_seh-1.dll").is_file())
            self.assertTrue((target / "bin" / "libstdc++-6.dll").is_file())

    def test_seven_zip_msi_admin_extraction_copies_cli_and_dll(self):
        from windev_build.installer import _install_msi_tool
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            msi = root / "7zip.msi"
            msi.write_bytes(b"fixture")
            def fake_extract(_msi, destination, _label):
                app = destination / "PFiles" / "7-Zip"
                app.mkdir(parents=True)
                (app / "7z.exe").write_text("exe")
                (app / "7z.dll").write_text("dll")
            with patch("windev_build.installer._extract_msi_admin", side_effect=fake_extract):
                _install_msi_tool("seven_zip", msi, root / "_Tools", root / "work")
            self.assertTrue((root / "_Tools" / "7z.exe").is_file())
            self.assertTrue((root / "_Tools" / "7z.dll").is_file())




    def test_fs_release_executable_is_copied_as_file_not_extracted(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            exe = root / "fs.exe"
            exe.write_bytes(b"MZ-portable-fs")
            package = Package(
                name="fs", enabled=True, required=False,
                source_type="github_release", source="harshn05/fs",
                asset_pattern=r"^fs\.exe$", install_type="file",
                destination="_Tools/fs.exe",
            )
            result = ResolvedPackage(
                package=package, version="v1.1.0",
                url="https://github.com/harshn05/fs/releases/download/v1.1.0/fs.exe",
                asset_name="fs.exe", download_path=exe, status="Downloaded",
            )
            install_package(result, root, root / "work", None)
            self.assertEqual((root / "_Tools" / "fs.exe").read_bytes(), b"MZ-portable-fs")

    def test_nano_winget_uses_neutral_portable_download_and_package_specific_match(self):
        from windev_build.downloader import download_one
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            pkg = Package(
                name="nano", enabled=True, required=False,
                source_type="winget", source="GNU.Nano",
                asset_pattern="", install_type="file",
                destination="_Tools/nano.exe", executable="nano.exe",
                architecture="neutral",
            )
            completed = subprocess.CompletedProcess(
                args=[], returncode=0, stdout="Found GNU.Nano [2.7.5]\nInstaller downloaded."
            )
            def fake_winget(command, **kwargs):
                download_root = Path(command[command.index("--download-directory") + 1])
                downloaded = download_root / "GNU.Nano_2.7.5_neutral" / "nano-v2.7.5-55-g0d9a73472439.exe"
                downloaded.parent.mkdir(parents=True)
                downloaded.write_bytes(b"MZ-nano")
                return completed
            with patch("windev_build.downloader.shutil.which", return_value="winget.exe"), \
                 patch("windev_build.downloader.subprocess.run", side_effect=fake_winget) as run:
                result = download_one(pkg, root)
            command = run.call_args.args[0]
            self.assertNotIn("--architecture", command)
            self.assertEqual(result.download_path.name, "nano.exe")
            self.assertEqual(result.download_path.read_bytes(), b"MZ-nano")

    def test_cpldd_release_package_extracts_only_cpldd_exe(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            archive = root / "cpldd.zip"
            with zipfile.ZipFile(archive, "w") as z:
                z.writestr("cpldd.exe", b"MZ-cpldd")
                z.writestr("cpldd.py", "print('not installed')")
                z.writestr("README.md", "documentation")
            package = Package(
                name="cpldd", enabled=True, required=False,
                source_type="github_release", source="harshn05/cpldd",
                asset_pattern=r"^cpldd\.zip$", install_type="zip_select",
                destination="_Tools", include=("cpldd.exe",),
            )
            result = ResolvedPackage(
                package=package, version="2",
                url="https://github.com/harshn05/cpldd/releases/download/2/cpldd.zip",
                asset_name="cpldd.zip", download_path=archive, status="Downloaded",
            )
            install_package(result, root, root / "work", None)
            tools = root / "_Tools"
            self.assertEqual((tools / "cpldd.exe").read_bytes(), b"MZ-cpldd")
            self.assertFalse((tools / "cpldd.py").exists())
            self.assertFalse((tools / "README.md").exists())

    def test_cpldd_latest_release_resolver_selects_exact_zip_asset(self):
        package = Package(
            name="cpldd", enabled=True, required=False,
            source_type="github_release", source="harshn05/cpldd",
            asset_pattern=r"^cpldd\.zip$", install_type="zip_select",
            destination="_Tools", include=("cpldd.exe",),
        )
        with patch.dict(os.environ, {"GITHUB_TOKEN": "test-token"}), \
             patch("windev_build.github._get_json", return_value={
                 "tag_name": "2",
                 "assets": [
                     {"name": "cpldd.zip", "browser_download_url": "https://example/cpldd.zip"},
                     {"name": "Source.zip", "browser_download_url": "https://example/source.zip"},
                 ],
             }):
            asset = resolve_github_release(package)
        self.assertEqual(asset.version, "2")
        self.assertEqual(asset.name, "cpldd.zip")
        self.assertEqual(asset.url, "https://example/cpldd.zip")

    def test_cpldd_is_in_standalone_inventory(self):
        from windev_build.validator import STANDALONE_FILES
        self.assertIn("cpldd.exe", STANDALONE_FILES)



if __name__ == "__main__":
    unittest.main()


class Msys2UtilityTests(unittest.TestCase):
    def test_msys2_package_config_has_all_requested_files(self):
        config_path = Path(__file__).resolve().parents[1] / "config" / "packages.toml"
        packages, _ = load_config(config_path)
        selected = {
            path
            for package in packages if package.source_type == "msys2_package"
            for path in package.include
        }
        expected = {
            "usr/bin/axel.exe",
            "usr/bin/cygpath.exe", "usr/bin/ldd.exe",
            "usr/bin/strace.exe", "usr/bin/msys-2.0.dll",
            "usr/bin/msys-crypto-4.dll", "usr/bin/msys-ssl-4.dll",
            "usr/bin/tree.exe",
            "ucrt64/bin/upx.exe", "ucrt64/bin/ntldd.exe",
            "ucrt64/bin/libstdc++-6.dll",
            "ucrt64/bin/libwinpthread-1.dll",
            "ucrt64/bin/libgcc_s_seh-1.dll",
        }
        self.assertEqual(selected, expected)
        self.assertEqual(sum(p.source_type == "msys2_package" for p in packages), 9)

    @patch("windev_build.github._request")
    def test_msys2_resolver_selects_latest_matching_package(self, request):
        class FakeResponse:
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def read(self): return (
                b'<a href="axel-2.17.13-1-x86_64.pkg.tar.zst">old</a>'
                b'<a href="axel-2.17.14-2-x86_64.pkg.tar.zst">new</a>'
                b'<a href="tree-2.3.2-1-x86_64.pkg.tar.zst">other</a>'
            )
        request.return_value = FakeResponse()
        package = Package(
            name="msys2_axel", enabled=True, required=False,
            source_type="msys2_package", source="msys/axel",
            asset_pattern="", install_type="msys2_select",
            destination="_GNU_Utils/_MSYS2",
            include=("usr/bin/axel.exe",),
        )
        from windev_build.github import resolve_msys2_package
        with tempfile.TemporaryDirectory() as temp:
            resolved = resolve_msys2_package(package, Path(temp))
        self.assertEqual(resolved.version, "2.17.14-2")
        self.assertEqual(resolved.name, "axel-2.17.14-2-x86_64.pkg.tar.zst")
        self.assertIn("/msys/x86_64/", resolved.url)

    def test_msys2_selective_install_copies_only_configured_files(self):
        from windev_build.installer import install_package
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            archive = root / "package.pkg.tar.zst"
            archive.write_bytes(b"fixture")
            package = Package(
                name="msys2_runtime_test", enabled=True, required=False,
                source_type="msys2_package", source="msys/msys2-runtime",
                asset_pattern="", install_type="msys2_select",
                destination="_GNU_Utils/_MSYS2",
                include=("usr/bin/cygpath.exe", "usr/bin/msys-2.0.dll"),
            )
            result = ResolvedPackage(
                package=package, version="3.6.12-1", url="https://example/package",
                asset_name=archive.name, download_path=archive, status="Downloaded",
            )
            def fake_extract(_archive, payload, _seven_zip):
                (payload / "usr/bin").mkdir(parents=True)
                (payload / "usr/bin/cygpath.exe").write_bytes(b"exe")
                (payload / "usr/bin/msys-2.0.dll").write_bytes(b"dll")
                (payload / "usr/bin/unrequested.dll").write_bytes(b"extra")
            with patch("windev_build.installer._extract_msys2_package", side_effect=fake_extract):
                install_package(result, root, root / "work", None)
            target = root / "_GNU_Utils/_MSYS2"
            self.assertEqual((target / "cygpath.exe").read_bytes(), b"exe")
            self.assertEqual((target / "msys-2.0.dll").read_bytes(), b"dll")
            self.assertFalse((target / "unrequested.dll").exists())

    @patch("windev_build.installer.subprocess.run")
    def test_msys2_archive_extraction_uses_zstd_then_tar(self, run):
        from windev_build.installer import _extract_msys2_package
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            archive = root / "sample.pkg.tar.zst"
            archive.write_bytes(b"zstd")
            tool = root / "7z.exe"
            tool.write_bytes(b"7z")
            payload = root / "work/payload"
            def side_effect(command, **kwargs):
                out = Path(next(arg[2:] for arg in command if arg.startswith("-o")))
                out.mkdir(parents=True, exist_ok=True)
                if str(archive) in command:
                    (out / "sample.pkg.tar").write_bytes(b"tar")
                return subprocess.CompletedProcess(command, 0, "", "")
            run.side_effect = side_effect
            _extract_msys2_package(archive, payload, tool)
            self.assertEqual(run.call_count, 2)
            self.assertIn(str(archive), run.call_args_list[0].args[0])
            self.assertTrue(payload.is_dir())


    def test_msys2_inventory_audit_reports_missing_files(self):
        from windev_build.validator import audit_tools_inventory
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            tools = root / "_Tools"
            msys2 = root / "_GNU_Utils" / "_MSYS2"
            tools.mkdir(parents=True)
            msys2.mkdir(parents=True)
            (msys2 / "axel.exe").write_bytes(b"exe")
            inventory = audit_tools_inventory(tools)
            self.assertNotIn("axel.exe", inventory["missing_msys2_files"])
            self.assertIn("cygpath.exe", inventory["missing_msys2_files"])
            self.assertEqual(len(inventory["missing_msys2_files"]), 12)


    @patch("windev_build.github._request")
    def test_msys2_ucrt64_resolver_uses_mingw_ucrt64_repository(self, request):
        class FakeResponse:
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def read(self): return (
                b'<a href="mingw-w64-ucrt-x86_64-upx-5.3.0-1-any.pkg.tar.zst">upx</a>'
            )
        request.return_value = FakeResponse()
        package = Package(
            name="msys2_upx", enabled=True, required=False,
            source_type="msys2_package",
            source="ucrt64/mingw-w64-ucrt-x86_64-upx",
            asset_pattern="", install_type="msys2_select",
            destination="_GNU_Utils/_MSYS2",
            include=("ucrt64/bin/upx.exe",),
        )
        from windev_build.github import resolve_msys2_package
        with tempfile.TemporaryDirectory() as temp:
            resolved = resolve_msys2_package(package, Path(temp))
        self.assertEqual(
            request.call_args.args[0],
            "https://repo.msys2.org/mingw/ucrt64/",
        )
        self.assertIn("/mingw/ucrt64/", resolved.url)
        self.assertEqual(resolved.name, "mingw-w64-ucrt-x86_64-upx-5.3.0-1-any.pkg.tar.zst")
