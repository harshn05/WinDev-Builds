from __future__ import annotations

import argparse
import json
import re
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

BUILD_DIR = Path(__file__).resolve().parents[1]
if str(BUILD_DIR) not in sys.path:
    sys.path.insert(0, str(BUILD_DIR))

from windev_python import cli
from windev_python.build_state import (
    BuildLock,
    BuildLockError,
    clean_incomplete_builds,
    write_build_status,
)


class LifecycleTests(unittest.TestCase):
    def test_build_id_uses_sortable_microsecond_format(self):
        self.assertIsNotNone(re.fullmatch(r"\d{8}-\d{6}-\d{6}", cli._new_build_id(self.output)))

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.repo = self.root / "repo"
        self.source = self.repo / "WinDev-Python"
        self.source.mkdir(parents=True)
        (self.source / "README.txt").write_text("source remains untouched", encoding="utf-8")
        repository_root = BUILD_DIR.parents[2]
        shutil.copytree(repository_root / "ThirdPartyNotices", self.repo / "ThirdPartyNotices")
        self.output = self.root / "output"
        self.runtime = {
            "build": {"source_directory": "WinDev-Python", "output_directory": "Build-Output"},
            "msys2": {"package_name": "mingw-w64-ucrt-x86_64-python", "package_url": "https://invalid.example/msys2-python"},
            "discovery": {"api_url": "https://invalid.example/releases", "checksum_inventory_url": "https://invalid.example/hashes"},
        }
        self.packages = ["mayavi", "pyvista"]
        self.msys2_package = SimpleNamespace(name="mingw-w64-ucrt-x86_64-python", package_version="3.14.1-1", python_version=(3, 14, 1))
        self.release = SimpleNamespace(
            name="WinPython test", tag="test-tag", version="3.14.1.0",
            python_version=(3, 14, 1), variant="dot", archive_format="zip", archive_name="WinPython-test.zip",
            archive_url="https://invalid.example/WinPython-test.7z", sha256="a" * 64,
            published_at="2026-01-01T00:00:00Z", release_url="https://invalid.example/release",
        )

    def tearDown(self):
        self.temp.cleanup()

    def _run_mocked_build(self, fail_at=None, full=False):
        args = argparse.Namespace(action="build", repo_root=self.repo, output_root=self.output, keep_work=False, full=full)

        def fake_download(url, archive, digest, logger):
            archive.parent.mkdir(parents=True, exist_ok=True)
            archive.write_bytes(b"test archive")
            return "Downloaded", digest

        def fake_extract(archive, destination, repo_root, logger):
            if fail_at == "cancel":
                raise KeyboardInterrupt()
            destination.mkdir(parents=True, exist_ok=True)

        def fake_normalize(extracted, module_root, logger):
            py = module_root / "python" / "python.exe"
            py.parent.mkdir(parents=True, exist_ok=True)
            py.write_bytes(b"mock interpreter")
            (module_root / "scripts").mkdir(parents=True, exist_ok=True)
            (module_root / "scripts" / "env.bat").write_text("@echo off", encoding="utf-8")
            return py

        def fake_run(*a, **kw):
            if fail_at == "pip":
                raise RuntimeError("injected package installation failure")
            return SimpleNamespace(returncode=0)

        def fake_check_output(command, **kwargs):
            return "pip 99.0 from test" if "pip" in command else "Python 3.14.1"

        def fake_validate(module_root, expected_python_version, build_mode):
            if fail_at == "validate":
                raise RuntimeError("injected validation failure")
            return {"python_version": "3.14.1"}

        with patch.object(cli, "_load_config", return_value=(self.runtime, self.packages)), \
             patch.object(cli, "_discover", return_value=(self.msys2_package, self.release)), \
             patch.object(cli, "download_verified", side_effect=fake_download), \
             patch.object(cli, "extract_archive", side_effect=fake_extract), \
             patch.object(cli, "normalize_winpython", side_effect=fake_normalize), \
             patch.object(cli.subprocess, "run", side_effect=fake_run), \
             patch.object(cli.subprocess, "check_output", side_effect=fake_check_output), \
             patch.object(cli, "validate", side_effect=fake_validate), \
             patch.object(
                 cli, "_write_third_party_notices",
                 side_effect=RuntimeError("injected notices generation failure")
                 if fail_at == "notices" else cli._write_third_party_notices,
             ):
            return cli.run(args)

    def test_success_publishes_canonical_status_and_manifest(self):
        self.assertEqual(self._run_mocked_build(), 0)
        history_files = list((self.output / "Build-Status").glob("WinDev-Python-*.json"))
        self.assertEqual(len(history_files), 1)
        history = json.loads(history_files[0].read_text(encoding="utf-8"))
        self.assertEqual(history["schema_version"], 1)
        self.assertEqual(history["module"], "WinDev-Python")
        self.assertEqual(history["status"], "completed")
        self.assertEqual(history["validation"]["status"], "passed")
        stage = self.output / history["staging_path"]
        self.assertTrue((stage / "Build-Status.json").is_file())
        manifest = json.loads((stage / "WinDev-Python" / "Build-Manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["schema_version"], 1)
        self.assertEqual(manifest["build_id"], history["build_id"])
        self.assertEqual(manifest["build_status"], "completed")
        self.assertEqual(manifest["build_mode"], "minimal")
        self.assertEqual(manifest["installed_packages"], [])
        self.assertEqual(manifest["runtime"]["msys2_package_version"], "3.14.1-1")
        self.assertEqual(manifest["runtime"]["variant"], "dot")
        notices = stage / "WinDev-Python" / "ThirdPartyNotices"
        inventory = json.loads((notices / "component-inventory.json").read_text(encoding="utf-8"))
        self.assertEqual(inventory["module"], "WinDev-Python")
        self.assertEqual(inventory["build_mode"], "minimal")
        self.assertEqual(inventory["build_id"], history["build_id"])
        self.assertTrue((notices / "THIRD-PARTY-NOTICES.md").is_file())
        self.assertFalse((self.output / "Staging" / f".WinDev-Python-{history['build_id']}.building").exists())
        self.assertTrue((self.source / "README.txt").is_file())

    def test_full_build_installs_configured_packages(self):
        self.assertEqual(self._run_mocked_build(full=True), 0)
        history_file = next((self.output / "Build-Status").glob("WinDev-Python-*.json"))
        history = json.loads(history_file.read_text(encoding="utf-8"))
        stage = self.output / history["staging_path"]
        manifest = json.loads((stage / "WinDev-Python" / "Build-Manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["build_mode"], "full")
        self.assertEqual(manifest["installed_packages"], self.packages)
        inventory = json.loads(
            (stage / "WinDev-Python" / "ThirdPartyNotices" / "component-inventory.json").read_text(encoding="utf-8")
        )
        self.assertEqual(inventory["build_mode"], "full")

    def test_notices_failure_records_failure_and_removes_candidate(self):
        with self.assertRaisesRegex(RuntimeError, "injected notices generation failure"):
            self._run_mocked_build(fail_at="notices")
        history_file = next((self.output / "Build-Status").glob("WinDev-Python-*.json"))
        history = json.loads(history_file.read_text(encoding="utf-8"))
        self.assertEqual(history["status"], "failed")
        self.assertIn("injected notices generation failure", history["error"])
        self.assertFalse((self.output / "Staging" / f".WinDev-Python-{history['build_id']}.building").exists())
        self.assertFalse((self.output / "Staging" / f"WinDev-Python-{history['build_id']}").exists())

    def test_failed_build_records_failure_and_removes_candidate(self):
        with self.assertRaisesRegex(RuntimeError, "injected package installation failure"):
            self._run_mocked_build(fail_at="pip")
        history_files = list((self.output / "Build-Status").glob("WinDev-Python-*.json"))
        self.assertEqual(len(history_files), 1)
        history = json.loads(history_files[0].read_text(encoding="utf-8"))
        self.assertEqual(history["status"], "failed")
        self.assertIn("injected package installation failure", history["error"])
        self.assertFalse((self.output / "Staging" / f".WinDev-Python-{history['build_id']}.building").exists())
        self.assertFalse((self.output / "Staging" / f"WinDev-Python-{history['build_id']}").exists())

    def test_cancelled_build_records_cancelled_status_and_cleans_candidate(self):
        with self.assertRaises(KeyboardInterrupt):
            self._run_mocked_build(fail_at="cancel")
        history_files = list((self.output / "Build-Status").glob("WinDev-Python-*.json"))
        self.assertEqual(len(history_files), 1)
        history = json.loads(history_files[0].read_text(encoding="utf-8"))
        self.assertEqual(history["status"], "cancelled")
        self.assertFalse((self.output / "Staging" / f".WinDev-Python-{history['build_id']}.building").exists())

    def test_lock_rejects_second_owner(self):
        first = BuildLock(self.output).acquire()
        try:
            with self.assertRaises(BuildLockError):
                BuildLock(self.output).acquire()
        finally:
            first.release()

    def test_clean_marks_orphaned_build_abandoned_and_removes_candidate(self):
        build_id = "20261202-120000"
        stage = self.output / "Staging" / f".WinDev-Python-{build_id}.building"
        stage.mkdir(parents=True)
        write_build_status(self.output, build_id, "building", started_at_utc="2026-12-02T12:00:00Z")
        args = argparse.Namespace(action="clean", repo_root=self.repo, output_root=self.output, keep_work=False)
        with patch.object(cli, "_load_config", return_value=(self.runtime, self.packages)):
            self.assertEqual(cli.run(args), 0)
        status = json.loads((self.output / "Build-Status" / f"WinDev-Python-{build_id}.json").read_text(encoding="utf-8"))
        self.assertEqual(status["status"], "abandoned")
        self.assertFalse(stage.exists())

    def test_clean_removes_orphaned_published_stage_but_preserves_completed_and_kept_work(self):
        orphan_id = "20261202-120000-000001"
        orphan_stage = self.output / "Staging" / f"WinDev-Python-{orphan_id}"
        orphan_stage.mkdir(parents=True)
        (orphan_stage / "Build-Status.json").write_text("{}", encoding="utf-8")
        write_build_status(
            self.output, orphan_id, "building", started_at_utc="2026-12-02T12:00:00Z",
            staging_path=f"Staging/WinDev-Python-{orphan_id}", keep_work=True,
        )
        work = self.output / "Work" / "WinPython" / orphan_id
        work.mkdir(parents=True)

        completed_id = "20261202-120001-000001"
        completed_stage = self.output / "Staging" / f"WinDev-Python-{completed_id}"
        completed_stage.mkdir(parents=True)
        write_build_status(
            self.output, completed_id, "completed", started_at_utc="2026-12-02T12:00:01Z",
            staging_path=f"Staging/WinDev-Python-{completed_id}",
        )

        args = argparse.Namespace(action="clean", repo_root=self.repo, output_root=self.output, keep_work=False)
        with patch.object(cli, "_load_config", return_value=(self.runtime, self.packages)):
            self.assertEqual(cli.run(args), 0)
        status = json.loads((self.output / "Build-Status" / f"WinDev-Python-{orphan_id}.json").read_text(encoding="utf-8"))
        self.assertEqual(status["status"], "abandoned")
        self.assertFalse(orphan_stage.exists())
        self.assertTrue(completed_stage.is_dir())
        self.assertTrue(work.is_dir(), "--keep-work artifacts must survive cleanup of an interrupted build")


    def test_clean_preserves_work_for_non_object_and_mismatched_history(self):
        cases = {
            "20261202-120010-000001": "[]",
            "20261202-120011-000001": json.dumps({"module": "WinDev-Python", "build_id": "other"}),
        }
        work_dirs = []
        status_root = self.output / "Build-Status"
        status_root.mkdir(parents=True, exist_ok=True)
        work_root = self.output / "Work" / "WinPython"
        for build_id, raw in cases.items():
            (status_root / f"WinDev-Python-{build_id}.json").write_text(raw, encoding="utf-8")
            work = work_root / build_id
            work.mkdir(parents=True)
            work_dirs.append(work)

        removed = clean_incomplete_builds(self.output)

        self.assertEqual(removed, [])
        for work in work_dirs:
            self.assertTrue(work.is_dir(), "ambiguous history must preserve diagnostic work")

    def _write_completed_fixture(self, build_id):
        stage = self.output / "Staging" / f"WinDev-Python-{build_id}"
        module = stage / "WinDev-Python"
        module.mkdir(parents=True)
        (module / "Build-Manifest.json").write_text(json.dumps({
            "schema_version": 1, "module": "WinDev-Python", "build_mode": "minimal",
            "runtime": {"python_version": "3.14.10"},
            "build_id": build_id, "build_status": "completed",
        }), encoding="utf-8")
        write_build_status(
            self.output, build_id, "completed",
            started_at_utc="2026-12-02T12:00:00Z",
            staging_path=stage,
        )
        history = json.loads((self.output / "Build-Status" / f"WinDev-Python-{build_id}.json").read_text(encoding="utf-8"))
        (stage / "Build-Status.json").write_text(json.dumps(history), encoding="utf-8")
        return module

    def test_validate_uses_latest_completed_staged_runtime_not_source(self):
        module = self._write_completed_fixture("20261202-120000-000001")
        args = argparse.Namespace(action="validate", repo_root=self.repo, output_root=self.output, keep_work=False, full=False)
        with patch.object(cli, "_load_config", return_value=(self.runtime, self.packages)), \
             patch.object(cli, "validate", return_value={"python_version": "3.14.10"}) as validator:
            self.assertEqual(cli.run(args), 0)
        self.assertEqual(Path(validator.call_args.args[0]), module)
        self.assertNotEqual(Path(validator.call_args.args[0]), self.source)

    def test_validate_skips_newest_failed_build_and_falls_back(self):
        older_module = self._write_completed_fixture("20261202-120000-000001")
        newer_id = "20261202-120001-000001"
        write_build_status(
            self.output, newer_id, "failed",
            started_at_utc="2026-12-02T12:00:01Z",
        )
        args = argparse.Namespace(action="validate", repo_root=self.repo, output_root=self.output, keep_work=False, full=False)
        with patch.object(cli, "_load_config", return_value=(self.runtime, self.packages)), \
             patch.object(cli, "validate", return_value={"python_version": "3.14.10"}) as validator:
            self.assertEqual(cli.run(args), 0)
        self.assertEqual(Path(validator.call_args.args[0]), older_module)

    def test_validate_fails_clearly_when_no_completed_runtime_exists(self):
        args = argparse.Namespace(action="validate", repo_root=self.repo, output_root=self.output, keep_work=False, full=False)
        with patch.object(cli, "_load_config", return_value=(self.runtime, self.packages)):
            with self.assertRaisesRegex(RuntimeError, "Run Build.cmd build first"):
                cli.run(args)


if __name__ == "__main__":
    unittest.main()
