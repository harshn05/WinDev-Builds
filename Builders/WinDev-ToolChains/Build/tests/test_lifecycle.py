from __future__ import annotations

import argparse
import json
import re
import logging
import shutil
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

BUILD_DIR = Path(__file__).resolve().parents[1]
import sys
if str(BUILD_DIR) not in sys.path:
    sys.path.insert(0, str(BUILD_DIR))

from windev_toolchains import cli
from windev_toolchains.build_state import BuildLock, BuildLockError, clean_incomplete_builds, write_build_status


class LifecycleTests(unittest.TestCase):
    def test_build_id_uses_sortable_microsecond_format(self):
        self.assertIsNotNone(re.fullmatch(r"\d{8}-\d{6}-\d{6}", cli.new_build_id()))

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.repo = self.root / "repo"
        self.source = self.repo / "WinDev-ToolChains"
        self.source.mkdir(parents=True)
        (self.source / "README.md").write_text("ToolChains source docs", encoding="utf-8")
        (self.source / "accept_license_for_msvc.txt").write_text("Informational notice", encoding="utf-8")
        repository_root = BUILD_DIR.parents[2]
        shutil.copytree(repository_root / "ThirdPartyNotices", self.repo / "ThirdPartyNotices")
        self.output = self.root / "output"
        self.config = {
            "build": {"source_directory": "WinDev-ToolChains", "output_directory": "Build-Output"},
            "msvc": {
                "script_url": "https://invalid.example/portable-msvc.py",
                "visual_studio_channel": "latest", "host": "x64", "target": "x64",
                "msvc_version": "", "sdk_version": "",
            },
        }
        self.llvm = SimpleNamespace(
            component="LLVM", version="test-llvm", tag="llvm-tag", asset_name="llvm.tar.zst",
            size=100, sha256="a" * 64, asset_url="https://invalid.example/llvm",
            release_url="https://invalid.example/llvm-release", published_at="2026-12-01T00:00:00Z",
        )
        self.mingw = SimpleNamespace(
            component="MinGW", version="test-mingw", tag="mingw-tag", asset_name="mingw.7z",
            size=100, sha256="b" * 64, asset_url="https://invalid.example/mingw",
            release_url="https://invalid.example/mingw-release", published_at="2026-12-01T00:00:00Z",
        )

    def tearDown(self):
        # _run_build must close file handlers before TemporaryDirectory removes logs.
        self.temp.cleanup()

    def _args(self, **overrides):
        values = dict(
            action="build", repo_root=self.repo, output_root=self.output,
            keep_work=False, accept_msvc_license=False, full=True, vs=None,
            msvc_version=None, sdk_version=None, module_dir=None,
        )
        values.update(overrides)
        return argparse.Namespace(**values)

    def _run_mocked_build(self, fail_at=None, accept_license=False, full=True):
        args = self._args(accept_msvc_license=accept_license, full=full)

        def fake_download_script(url, target, logger):
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text("mock portable-msvc", encoding="utf-8")
            return target, "c" * 64

        def fake_msvc(script, runner, destination, **kwargs):
            if fail_at == "cancel":
                raise KeyboardInterrupt()
            if fail_at == "msvc":
                raise RuntimeError("injected MSVC failure")
            destination.mkdir(parents=True, exist_ok=True)
            (destination / "setup_x64.bat").write_text("@echo off", encoding="utf-8")
            (destination / "VC" / "Tools" / "MSVC" / "14.52").mkdir(parents=True)
            (destination / "VC" / "Tools" / "MSVC" / "14.52" / "LICENSE.txt").write_bytes(b"MSVC legal text\r\n\x00")
            return {"toolset": "14.52", "sdk": "28000"}

        def fake_download_asset(asset, cache, logger):
            cache.mkdir(parents=True, exist_ok=True)
            archive = cache / asset.asset_name
            archive.write_bytes(b"mock archive")
            return archive, asset.sha256, "Downloaded"

        def fake_extract_tar(archive, destination, repo_root, logger):
            root = destination / "llvm-package"
            (root / "bin").mkdir(parents=True)
            (root / "bin" / "clang.exe").write_bytes(b"clang")
            (root / "bin" / "clang-cl.exe").write_bytes(b"clang-cl")
            (root / "share" / "licenses" / "llvm").mkdir(parents=True)
            (root / "share" / "licenses" / "llvm" / "LICENSE.txt").write_bytes(b"LLVM legal text\r\n")
            (root / "lib").mkdir()
            (root / "lib" / "libomp.lib").write_bytes(b"omp")

        def fake_extract_7z(archive, destination, repo_root, logger):
            root = destination / "winlibs-package" / "mingw64"
            (root / "bin").mkdir(parents=True)
            (root / "bin" / "gcc.exe").write_bytes(b"gcc")
            (root / "bin" / "g++.exe").write_bytes(b"g++")
            (root / "share" / "licenses" / "mingw").mkdir(parents=True)
            (root / "share" / "licenses" / "mingw" / "COPYING").write_bytes(b"MinGW legal text\r\n")
            (root / "mingwvars.bat").write_text("@echo off", encoding="utf-8")

        def fake_validate(module, full=False):
            if fail_at == "validate":
                raise RuntimeError("injected validation failure")
            return {"validated": True, "clang_version": "test", "mingw_version": "test"}

        with (
            patch.object(cli, "_load_config", return_value=self.config),
            patch.object(cli, "download_script", side_effect=fake_download_script),
            patch.object(cli, "build_portable_msvc", side_effect=fake_msvc),
            patch.object(cli, "discover_llvm", return_value=self.llvm),
            patch.object(cli, "discover_mingw", return_value=self.mingw),
            patch.object(cli, "download_asset", side_effect=fake_download_asset),
            patch.object(cli, "extract_tar_zst", side_effect=fake_extract_tar),
            patch.object(cli, "extract_7z", side_effect=fake_extract_7z),
            patch.object(cli, "validate", side_effect=fake_validate),
            patch.object(
                cli, "_write_third_party_notices",
                side_effect=RuntimeError("injected notices generation failure")
                if fail_at == "notices" else cli._write_third_party_notices,
            ),
        ):
            with patch.object(cli, "find_single_directory", side_effect=lambda root, name: next(root.rglob(name))):
                def move_contents(source, destination):
                    destination.mkdir(parents=True, exist_ok=True)
                    import shutil
                    for child in source.iterdir():
                        shutil.move(str(child), str(destination / child.name))
                with patch.object(cli, "move_directory_contents", side_effect=move_contents):
                    return cli._run_build(args, self.repo, self.source, self.output, self.config)

    def test_success_publishes_canonical_status_manifest_and_license_choice(self):
        self.assertEqual(self._run_mocked_build(), 0)
        history_files = list((self.output / "Build-Status").glob("WinDev-ToolChains-*.json"))
        self.assertEqual(len(history_files), 1)
        history = json.loads(history_files[0].read_text(encoding="utf-8"))
        self.assertEqual(history["schema_version"], 1)
        self.assertEqual(history["module"], "WinDev-ToolChains")
        self.assertEqual(history["status"], "completed")
        self.assertEqual(history["validation"]["status"], "passed")
        stage = self.output / history["staging_path"]
        self.assertTrue((stage / "Build-Status.json").is_file())
        manifest = json.loads((stage / "WinDev-ToolChains" / "Build-Manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["schema_version"], 1)
        self.assertEqual(manifest["build_id"], history["build_id"])
        self.assertEqual(manifest["build_status"], "completed")
        self.assertFalse(manifest["license_notice"]["interpreted_as_acceptance"])
        self.assertFalse(manifest["license_notice"]["upstream_accept_license_flag_passed"])
        module = stage / "WinDev-ToolChains"
        self.assertTrue((module / "clang" / "bin" / "clang.exe").is_file())
        notices = module / "ThirdPartyNotices"
        inventory = json.loads((notices / "component-inventory.json").read_text(encoding="utf-8"))
        self.assertEqual(inventory["module"], "WinDev-ToolChains")
        self.assertEqual(inventory["build_mode"], "full")
        self.assertEqual(inventory["build_id"], history["build_id"])
        self.assertEqual(len(inventory["components"]), 3)
        msvc_record = next(item for item in inventory["components"] if item["name"] == "Microsoft Visual C++ Build Tools")
        self.assertIn("accept_license_for_msvc.txt", msvc_record["notices"])
        self.assertNotIn("accept_license_for_msvc.txt", msvc_record["license"]["files"])
        self.assertFalse(manifest["license_notice"]["interpreted_as_acceptance"])
        self.assertTrue((notices / "THIRD-PARTY-NOTICES.md").is_file())
        self.assertTrue((self.source / "README.md").is_file())
        self.assertFalse((self.output / "Staging" / f".WinDev-ToolChains-{history['build_id']}.building").exists())

    def test_minimal_build_skips_llvm_and_records_mode(self):
        self.assertEqual(self._run_mocked_build(full=False), 0)
        history = json.loads(next((self.output / "Build-Status").glob("WinDev-ToolChains-*.json")).read_text(encoding="utf-8"))
        module = self.output / history["staging_path"] / "WinDev-ToolChains"
        manifest = json.loads((module / "Build-Manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["build_mode"], "minimal")
        self.assertNotIn("llvm", manifest["sources"])
        self.assertTrue((module / "mingw64" / "bin" / "gcc.exe").is_file())
        self.assertTrue((module / "msvc" / "setup_x64.bat").is_file())
        self.assertFalse((module / "clang").exists())
        inventory = json.loads((module / "ThirdPartyNotices" / "component-inventory.json").read_text(encoding="utf-8"))
        self.assertEqual(inventory["build_mode"], "minimal")
        self.assertEqual(len(inventory["components"]), 2)

    def test_notices_failure_records_failure_and_removes_candidate(self):
        with self.assertRaisesRegex(RuntimeError, "injected notices generation failure"):
            self._run_mocked_build(fail_at="notices")
        history = json.loads(next((self.output / "Build-Status").glob("WinDev-ToolChains-*.json")).read_text(encoding="utf-8"))
        self.assertEqual(history["status"], "failed")
        self.assertIn("injected notices generation failure", history["error"])
        self.assertFalse((self.output / "Staging" / f".{cli.MODULE}-{history['build_id']}.building").exists())
        self.assertFalse((self.output / "Staging" / f"{cli.MODULE}-{history['build_id']}").exists())

    def test_explicit_license_opt_in_is_recorded(self):
        self.assertEqual(self._run_mocked_build(accept_license=True), 0)
        history = json.loads(next((self.output / "Build-Status").glob("WinDev-ToolChains-*.json")).read_text(encoding="utf-8"))
        manifest = json.loads(((self.output / history["staging_path"]) / "WinDev-ToolChains" / "Build-Manifest.json").read_text(encoding="utf-8"))
        self.assertTrue(manifest["license_notice"]["explicit_cli_opt_in_used"])
        self.assertTrue(manifest["license_notice"]["upstream_accept_license_flag_passed"])
        self.assertFalse(manifest["license_notice"]["interpreted_as_acceptance"])

    def test_failed_build_records_failure_and_removes_candidate(self):
        with self.assertRaisesRegex(RuntimeError, "injected MSVC failure"):
            self._run_mocked_build(fail_at="msvc")
        history = json.loads(next((self.output / "Build-Status").glob("WinDev-ToolChains-*.json")).read_text(encoding="utf-8"))
        self.assertEqual(history["status"], "failed")
        self.assertIn("injected MSVC failure", history["error"])
        self.assertFalse((self.output / "Staging" / f".{cli.MODULE}-{history['build_id']}.building").exists())
        self.assertFalse((self.output / "Staging" / f"{cli.MODULE}-{history['build_id']}").exists())

    def test_cancelled_build_records_cancelled_status_and_cleans_candidate(self):
        with self.assertRaises(KeyboardInterrupt):
            self._run_mocked_build(fail_at="cancel")
        history = json.loads(next((self.output / "Build-Status").glob("WinDev-ToolChains-*.json")).read_text(encoding="utf-8"))
        self.assertEqual(history["status"], "cancelled")
        self.assertFalse((self.output / "Staging" / f".{cli.MODULE}-{history['build_id']}.building").exists())

    def test_lock_rejects_second_owner(self):
        first = BuildLock(self.output).acquire()
        try:
            with self.assertRaises(BuildLockError):
                BuildLock(self.output).acquire()
        finally:
            first.release()

    def test_clean_marks_orphaned_build_abandoned_and_preserves_downloads(self):
        build_id = "20261202-120000-000001"
        stage = self.output / "Staging" / f".{cli.MODULE}-{build_id}.building"
        stage.mkdir(parents=True)
        published_stage = self.output / "Staging" / f"{cli.MODULE}-{build_id}"
        published_stage.mkdir(parents=True)
        work = self.output / "Work" / f"{cli.MODULE}-{build_id}"
        work.mkdir(parents=True)
        downloads = self.output / "Downloads" / cli.MODULE / "MSVC" / "runner" / "downloads"
        downloads.mkdir(parents=True)
        (downloads / "cache.cab").write_bytes(b"persistent cache")
        write_build_status(
            self.output, build_id, "building", started_at_utc="2026-12-02T12:00:00Z",
            staging_path=f"Staging/{cli.MODULE}-{build_id}", keep_work=True,
        )
        args = self._args(action="clean")
        with patch.object(cli, "_load_config", return_value=self.config):
            self.assertEqual(cli.run(args), 0)
        status = json.loads((self.output / "Build-Status" / f"{cli.MODULE}-{build_id}.json").read_text(encoding="utf-8"))
        self.assertEqual(status["status"], "abandoned")
        self.assertFalse(stage.exists())
        self.assertFalse(published_stage.exists())
        self.assertTrue(work.is_dir(), "--keep-work artifacts must survive cleanup of an interrupted build")
        self.assertTrue((downloads / "cache.cab").is_file())

    def test_clean_ignores_non_object_history_and_preserves_ambiguous_artifacts(self):
        build_id = "20261202-120000-000099"
        history = self.output / "Build-Status" / f"{cli.MODULE}-{build_id}.json"
        history.parent.mkdir(parents=True, exist_ok=True)
        history.write_text("[]", encoding="utf-8")
        published = self.output / "Staging" / f"{cli.MODULE}-{build_id}"
        published.mkdir(parents=True)
        work = self.output / "Work" / f"{cli.MODULE}-{build_id}"
        work.mkdir(parents=True)

        removed = clean_incomplete_builds(self.output)

        self.assertEqual(removed, [])
        self.assertTrue(published.is_dir(), "invalid history must not authorize published-stage deletion")
        self.assertTrue(work.is_dir(), "invalid history must not discard potentially retained diagnostics")
        self.assertEqual(history.read_text(encoding="utf-8"), "[]")


    def test_clean_does_not_remove_symlink_as_published_stage(self):
        build_id = "20261202-120000-000098"
        target = self.output / "outside-target"
        target.mkdir(parents=True)
        (target / "keep.txt").write_text("keep", encoding="utf-8")
        stage_link = self.output / "Staging" / f"{cli.MODULE}-{build_id}"
        stage_link.parent.mkdir(parents=True, exist_ok=True)
        try:
            stage_link.symlink_to(target, target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest("Directory symlinks are unavailable in this environment")
        write_build_status(
            self.output, build_id, "building", started_at_utc="2026-12-02T12:00:00Z",
            staging_path=f"Staging/{cli.MODULE}-{build_id}",
        )

        clean_incomplete_builds(self.output)

        self.assertTrue(stage_link.is_symlink())
        self.assertTrue((target / "keep.txt").is_file())

    def _make_candidate(self, build_id: str, *, status="completed", manifest_id=None):
        stage = self.output / "Staging" / f"{cli.MODULE}-{build_id}"
        module = stage / cli.MODULE
        module.mkdir(parents=True, exist_ok=True)
        (module / "Build-Manifest.json").write_text(json.dumps({
            "schema_version": 1, "module": cli.MODULE, "build_id": manifest_id or build_id,
            "build_status": "completed",
        }), encoding="utf-8")
        history_path = write_build_status(
            self.output, build_id, status, started_at_utc="2026-12-02T12:00:00Z", staging_path=stage
        )
        marker = json.loads(history_path.read_text(encoding="utf-8"))
        (stage / "Build-Status.json").write_text(json.dumps(marker), encoding="utf-8")
        return module

    def test_validate_selects_latest_valid_and_falls_back_from_failed(self):
        old = self._make_candidate("20261202-120000-000001")
        self._make_candidate("20261202-120000-000002", status="failed")
        args = self._args(action="validate")
        with patch.object(cli, "_load_config", return_value=self.config), \
             patch.object(cli, "validate", return_value={"validated": True}) as validator:
            self.assertEqual(cli.run(args), 0)
            self.assertEqual(validator.call_args.args[0], old)

    def test_validate_rejects_no_completed_history(self):
        args = self._args(action="validate")
        with patch.object(cli, "_load_config", return_value=self.config):
            with self.assertRaisesRegex(RuntimeError, "No completed WinDev-ToolChains build history"):
                cli.run(args)


if __name__ == "__main__":
    unittest.main()
