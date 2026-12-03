from __future__ import annotations

import json
import re
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

BUILD_DIR = Path(__file__).resolve().parents[1]
import sys
if str(BUILD_DIR) not in sys.path:
    sys.path.insert(0, str(BUILD_DIR))

from windev_dotnet import lifecycle
from windev_dotnet.manifest import new_build_id


class LifecycleContractTests(unittest.TestCase):
    def test_build_id_uses_sortable_microsecond_format(self):
        self.assertIsNotNone(re.fullmatch(r"\d{8}-\d{6}-\d{6}", new_build_id()))

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.stage = self.root / "Staging" / "WinDev-DotNet-test"
        self.module = self.stage / "WinDev-DotNet"
        self.module.mkdir(parents=True)
        (self.root / "Build-Status").mkdir()
        self.build_id = "test"
        self.history = self.root / "Build-Status" / "WinDev-DotNet-test.json"

    def tearDown(self):
        self.temp.cleanup()

    def _completed(self):
        payload = lifecycle._canonical_status(
            self.root, self.build_id, "completed", "2026-12-02T00:00:00Z",
            staging_dir=self.stage,
        )
        self.history.write_text(json.dumps(payload), encoding="utf-8")
        (self.stage / "Build-Status.json").write_text(json.dumps(payload), encoding="utf-8")
        manifest = {
            "schema_version": 1, "module": "WinDev-DotNet", "product": "WinDev-DotNet",
            "build_id": self.build_id, "build_status": "completed",
            "validation": {"status": "passed"},
        }
        (self.module / "Build-Manifest.json").write_text(json.dumps(manifest), encoding="utf-8")

    def test_canonical_status_contains_relative_paths_and_validation(self):
        payload = lifecycle._canonical_status(
            self.root, self.build_id, "completed", "2026-12-02T00:00:00Z",
            staging_dir=self.stage,
        )
        self.assertEqual(payload["schema_version"], 1)
        self.assertEqual(payload["module_path"], "Staging/WinDev-DotNet-test/WinDev-DotNet")
        self.assertEqual(payload["validation"], {"status": "passed"})

    def test_legacy_status_is_adapted_to_canonical_schema(self):
        legacy = {
            "module": "WinDev-DotNet", "build_id": self.build_id,
            "status": "building", "started_at": "2026-12-02T00:00:00Z",
            "staging_candidate": str(self.root / "Staging" / ".candidate"),
            "published_path": None, "error": None,
        }
        result = lifecycle._adapt_legacy_status(self.root, self.history, legacy)
        self.assertEqual(result["schema_version"], 1)
        self.assertEqual(result["status"], "building")
        self.assertEqual(result["staging_path"], "Staging/WinDev-DotNet-test")

    def test_latest_validation_rejects_missing_history(self):
        with self.assertRaisesRegex(RuntimeError, "No valid completed"):
            lifecycle.validate_latest(self.root)

    def test_latest_validation_rejects_mismatched_manifest_id(self):
        self._completed()
        manifest_path = self.module / "Build-Manifest.json"
        manifest = json.loads(manifest_path.read_text())
        manifest["build_id"] = "other"
        manifest_path.write_text(json.dumps(manifest))
        with self.assertRaisesRegex(RuntimeError, "No valid completed"):
            lifecycle.validate_latest(self.root)

    def test_latest_validation_uses_newest_valid_and_falls_back(self):
        self._completed()
        newer = self.root / "Build-Status" / "WinDev-DotNet-newer.json"
        newer.write_text(json.dumps({
            "module": "WinDev-DotNet", "build_id": "newer", "status": "failed"
        }))
        with patch.object(lifecycle, "_validate_history_candidate", side_effect=[
            ValueError("newer failed"), (self.build_id, self.module)
        ]), patch.object(lifecycle, "validate_module", return_value={
            "module_dir": str(self.module), "sdk_version": "11.0.100",
            "package_count": 1, "validated": True
        }) as validator:
            result = lifecycle.validate_latest(self.root)
        self.assertEqual(result["build_id"], self.build_id)
        self.assertEqual(validator.call_count, 1)

    def test_clean_removes_only_orphaned_published_stage(self):
        payload = lifecycle._canonical_status(
            self.root, self.build_id, "building", "2026-12-02T00:00:00Z",
            staging_dir=self.stage,
        )
        self.history.write_text(json.dumps(payload))
        completed_stage = self.root / "Staging" / "WinDev-DotNet-completed"
        completed_stage.mkdir(parents=True)
        completed_history = self.root / "Build-Status" / "WinDev-DotNet-completed.json"
        completed_payload = lifecycle._canonical_status(
            self.root, "completed", "completed", "2026-12-02T00:00:01Z",
            staging_dir=completed_stage,
        )
        completed_history.write_text(json.dumps(completed_payload))

        lifecycle._mark_orphaned_builds_abandoned(self.root)
        updated = json.loads(self.history.read_text())
        self.assertEqual(updated["status"], "abandoned")
        self.assertFalse(self.stage.exists())
        self.assertTrue(completed_stage.is_dir(), "completed staging builds must never be removed")

    def test_dotnet_clean_preserves_keep_work_directories(self):
        from windev_dotnet import cli

        work_root = self.root / "Work"
        kept_id = "kept-build"
        removed_id = "ordinary-build"
        kept = work_root / f"WinDev-DotNet-{kept_id}"
        removed = work_root / f"WinDev-DotNet-{removed_id}"
        kept.mkdir(parents=True)
        removed.mkdir(parents=True)
        (self.root / "Build-Status" / f"WinDev-DotNet-{kept_id}.json").write_text(json.dumps({
            "module": "WinDev-DotNet", "build_id": kept_id, "status": "building", "keep_work": True,
        }))
        (self.root / "Build-Status" / f"WinDev-DotNet-{removed_id}.json").write_text(json.dumps({
            "module": "WinDev-DotNet", "build_id": removed_id, "status": "building", "keep_work": False,
        }))

        with patch.object(cli, "build_lock", lambda _path: __import__("contextlib").nullcontext()):
            self.assertEqual(cli.clean(self.root), 0)
        self.assertTrue(kept.is_dir())
        self.assertFalse(removed.exists())

    def test_non_object_history_is_rejected_without_crashing_cleanup(self):
        from windev_dotnet import cli

        self.history.write_text("[]", encoding="utf-8")
        work = self.root / "Work" / f"WinDev-DotNet-{self.build_id}"
        work.mkdir(parents=True)

        self.assertIsNone(lifecycle._read_history(self.history))
        with patch.object(cli, "build_lock", lambda _path: __import__("contextlib").nullcontext()):
            self.assertEqual(cli.clean(self.root), 0)
        lifecycle._mark_orphaned_builds_abandoned(self.root)

        self.assertTrue(work.is_dir(), "invalid history must not discard potentially retained diagnostics")
        self.assertEqual(self.history.read_text(encoding="utf-8"), "[]")

    def test_clean_marks_building_history_abandoned(self):
        payload = lifecycle._canonical_status(
            self.root, self.build_id, "building", "2026-12-02T00:00:00Z",
            staging_dir=self.stage,
        )
        self.history.write_text(json.dumps(payload))
        lifecycle._mark_orphaned_builds_abandoned(self.root)
        updated = json.loads(self.history.read_text())
        self.assertEqual(updated["status"], "abandoned")
        self.assertEqual(updated["validation"], {"status": "not_run"})


if __name__ == "__main__":
    unittest.main()
