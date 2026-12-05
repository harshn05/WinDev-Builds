from __future__ import annotations

import json
import logging
import shutil
import tempfile
import unittest
from argparse import Namespace
from pathlib import Path
from unittest.mock import patch

import sys

BUILD = Path(__file__).resolve().parents[1]
if str(BUILD) not in sys.path:
    sys.path.insert(0, str(BUILD))

from windev_build.cli import _run_build, _write_third_party_notices
from windev_build.models import Package, ResolvedPackage


class BuildLifecycleTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.source = self.root / "WinDev-Base"
        self.source.mkdir()
        (self.source / "keep.txt").write_text("source remains unchanged", encoding="utf-8")
        self.output = self.root / "Build-Output"
        self.build_dir = Path(__file__).resolve().parents[1]
        repository_root = self.build_dir.parents[2]
        shutil.copytree(repository_root / "ThirdPartyNotices", self.root / "ThirdPartyNotices")
        self.logger = logging.getLogger(f"test-build-{id(self)}")
        self.logger.addHandler(logging.NullHandler())
        self.args = Namespace(jobs=1, include_optional=False)

    def tearDown(self):
        self.temp.cleanup()

    def run_build(self, packages):
        with (
            patch("windev_build.cli.find_seven_zip", return_value=None),
            patch("windev_build.cli.validate_base"),
            patch("windev_build.cli.audit_tools_inventory", return_value={}),
            patch("windev_build.cli.cleanup_vscode_build_artifacts"),
        ):
            return _run_build(
                self.args,
                build_dir=self.build_dir,
                repo_root=self.root,
                output_root=self.output,
                source_base=self.source,
                packages=packages,
                required_directories=[],
                logger=self.logger,
                log_path=self.output / "Logs" / "Build.log",
            )

    def test_success_publishes_completed_candidate(self):
        self.assertEqual(self.run_build([]), 0)
        staging = self.output / "Staging"
        candidates = list(staging.glob("WinDev-Base-*"))
        self.assertEqual(len(candidates), 1)
        published = candidates[0]
        self.assertTrue((published / "WinDev-Base" / "Build-Manifest.json").is_file())
        manifest = json.loads((published / "WinDev-Base" / "Build-Manifest.json").read_text(encoding="utf-8"))
        notices = published / "WinDev-Base" / "ThirdPartyNotices"
        self.assertTrue((notices / "component-inventory.json").is_file())
        self.assertTrue((notices / "THIRD-PARTY-NOTICES.md").is_file())
        notice_inventory = json.loads((notices / "component-inventory.json").read_text(encoding="utf-8"))
        self.assertEqual(notice_inventory["build_id"], manifest["build_id"])
        self.assertEqual(notice_inventory["build_mode"], "minimal")
        self.assertTrue((published / "Build-Status.json").is_file())

        status = json.loads((published / "Build-Status.json").read_text(encoding="utf-8"))
        self.assertEqual(status["status"], "completed")
        self.assertEqual(status["module"], "WinDev-Base")
        self.assertEqual(status["build_id"], manifest["build_id"])
        self.assertEqual(manifest["build_status"], "completed")
        self.assertEqual(manifest["schema_version"], 1)
        self.assertEqual(manifest["module"], "WinDev-Base")
        self.assertEqual((self.source / "keep.txt").read_text(encoding="utf-8"), "source remains unchanged")
        self.assertFalse(list(staging.glob(".WinDev-Base-*.building")))

    def test_installed_package_is_inventoried_from_candidate_payload(self):
        candidate = self.root / "candidate"
        package_root = candidate / "_Tools" / "cmake"
        package_root.mkdir(parents=True)
        license_bytes = b"cmake package license\n"
        (package_root / "LICENSE.txt").write_bytes(license_bytes)
        manifest_path = candidate / "Build-Manifest.json"
        manifest_path.write_text(json.dumps({
            "module": "WinDev-Base",
            "packages": [{"name": "cmake", "status": "Installed", "version": "4.2.0", "url": "https://example.com/cmake.zip"}],
        }), encoding="utf-8")

        _write_third_party_notices(
            repo_root=self.root, candidate_base=candidate, build_id="test-build",
            full_mode=False, manifest_path=manifest_path, build_dir=self.build_dir,
            logger=self.logger,
        )
        output = candidate / "ThirdPartyNotices"
        inventory = json.loads((output / "component-inventory.json").read_text(encoding="utf-8"))
        self.assertEqual(len(inventory["components"]), 1)
        component = inventory["components"][0]
        self.assertEqual(component["name"], "cmake")
        self.assertEqual(component["version"], "4.2.0")
        self.assertEqual(component["license"]["files"], ["_Tools/cmake/LICENSE.txt"])
        collected = list((output / "licenses").rglob("LICENSE.txt"))
        self.assertEqual(len(collected), 1)
        self.assertEqual(collected[0].read_bytes(), license_bytes)

    def test_full_mode_is_recorded_in_notice_inventory(self):
        self.args.full = True
        self.assertEqual(self.run_build([]), 0)
        published = next((self.output / "Staging").glob("WinDev-Base-*"))
        inventory = json.loads((published / "WinDev-Base" / "ThirdPartyNotices" / "component-inventory.json").read_text(encoding="utf-8"))
        self.assertEqual(inventory["build_mode"], "full")

    def test_legal_files_are_collected_byte_for_byte(self):
        payload = b"Original license bytes\x00\xff\n"
        (self.source / "LICENSE.txt").write_bytes(payload)
        self.assertEqual(self.run_build([]), 0)
        published = next((self.output / "Staging").glob("WinDev-Base-*"))
        collected = list((published / "WinDev-Base" / "ThirdPartyNotices" / "licenses").rglob("LICENSE.txt"))
        self.assertEqual(len(collected), 1)
        self.assertEqual(collected[0].read_bytes(), payload)
        self.assertEqual((self.source / "LICENSE.txt").read_bytes(), payload)

    def test_notice_generation_failure_prevents_publication(self):
        with patch("windev_build.cli._write_third_party_notices", side_effect=RuntimeError("notice failure")):
            with self.assertRaisesRegex(RuntimeError, "notice failure"):
                self.run_build([])
        self.assertFalse(list((self.output / "Staging").glob("WinDev-Base-*")))
        self.assertFalse(list((self.output / "Staging").glob(".WinDev-Base-*.building")))
        history = list((self.output / "Build-Status").glob("WinDev-Base-*.json"))
        self.assertEqual(len(history), 1)
        status = json.loads(history[0].read_text(encoding="utf-8"))
        self.assertEqual(status["status"], "failed")
        self.assertIn("notice failure", status["error"])

    def test_required_package_failure_is_not_published(self):
        package = Package(
            name="required-tool", enabled=True, required=True,
            source_type="direct", source="https://example.invalid/tool.zip",
            asset_pattern="", install_type="zip", destination="_Tools/required-tool",
        )

        def failed_download(pkg, _downloads_root):
            return ResolvedPackage(
                package=pkg, version="unknown", url="", asset_name="",
                status="Failed", error="synthetic test failure",
            )

        with patch("windev_build.cli.download_one", side_effect=failed_download):
            self.assertEqual(self.run_build([package]), 10)

        staging = self.output / "Staging"
        self.assertFalse(list(staging.glob("WinDev-Base-*")))
        self.assertFalse(list(staging.glob(".WinDev-Base-*.building")))
        history = list((self.output / "Build-Status").glob("WinDev-Base-*.json"))
        self.assertEqual(len(history), 1)
        status = json.loads(history[0].read_text(encoding="utf-8"))
        self.assertEqual(status["status"], "failed")
        self.assertIn("required-tool", status["error"])

    def test_keyboard_interrupt_records_cancelled_and_cleans_candidate(self):
        package = Package(
            name="interruptible-tool", enabled=True, required=True,
            source_type="direct", source="https://example.invalid/tool.zip",
            asset_pattern="", install_type="zip", destination="_Tools/interruptible-tool",
        )
        with patch("windev_build.cli.download_one", side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):
                self.run_build([package])

        staging = self.output / "Staging"
        self.assertFalse(list(staging.glob("WinDev-Base-*")))
        self.assertFalse(list(staging.glob(".WinDev-Base-*.building")))
        history = list((self.output / "Build-Status").glob("WinDev-Base-*.json"))
        self.assertEqual(len(history), 1)
        status = json.loads(history[0].read_text(encoding="utf-8"))
        self.assertEqual(status["status"], "cancelled")


if __name__ == "__main__":
    unittest.main()
