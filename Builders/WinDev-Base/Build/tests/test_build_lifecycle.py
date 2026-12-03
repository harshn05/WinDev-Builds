from __future__ import annotations

import json
import logging
import tempfile
import unittest
from argparse import Namespace
from pathlib import Path
from unittest.mock import patch

from windev_build.cli import _run_build
from windev_build.models import Package, ResolvedPackage


class BuildLifecycleTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.source = self.root / "WinDev-Base"
        self.source.mkdir()
        (self.source / "keep.txt").write_text("source remains unchanged", encoding="utf-8")
        self.output = self.root / "Build-Output"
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
                build_dir=self.root / "Builder",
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
        self.assertTrue((published / "Build-Status.json").is_file())

        status = json.loads((published / "Build-Status.json").read_text(encoding="utf-8"))
        manifest = json.loads((published / "WinDev-Base" / "Build-Manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(status["status"], "completed")
        self.assertEqual(status["module"], "WinDev-Base")
        self.assertEqual(status["build_id"], manifest["build_id"])
        self.assertEqual(manifest["build_status"], "completed")
        self.assertEqual(manifest["schema_version"], 1)
        self.assertEqual(manifest["module"], "WinDev-Base")
        self.assertEqual((self.source / "keep.txt").read_text(encoding="utf-8"), "source remains unchanged")
        self.assertFalse(list(staging.glob(".WinDev-Base-*.building")))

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
