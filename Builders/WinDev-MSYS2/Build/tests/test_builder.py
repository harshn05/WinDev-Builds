from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

# unittest discovery adds the tests directory to sys.path, not the builder
# directory. Add the Build directory so the windev_msys2 package is importable.
BUILD = Path(__file__).resolve().parents[1]
if str(BUILD) not in sys.path:
    sys.path.insert(0, str(BUILD))

from windev_msys2.build_state import (
    BuildLock, BuildLockError, cleanup_build_artifacts, clean_incomplete_builds,
    write_build_status, write_staging_status,
)
from windev_msys2.config import load_config
from windev_msys2.integration import install_profile_loader


class BuilderTests(unittest.TestCase):
    def test_full_package_inventory_is_configured(self):
        config = load_config(BUILD / "config" / "packages.toml")
        packages = config["packages"]
        package_set = set(packages)

        self.assertEqual(len(packages), 96)
        self.assertEqual(len(packages), len(package_set))
        self.assertTrue({
            "axel", "make", "tree", "bc", "bison", "diffutils",
            "dos2unix", "flex", "m4", "patch", "sharutils", "zip", "unrar",
        }.issubset(package_set))
        self.assertIn("mingw-w64-ucrt-x86_64-vtk", package_set)
        self.assertIn("mingw-w64-ucrt-x86_64-itk", package_set)
        self.assertIn("mingw-w64-ucrt-x86_64-gcc-fortran", package_set)
        self.assertIn("mingw-w64-ucrt-x86_64-ninja", package_set)
        self.assertIn("mingw-w64-ucrt-x86_64-wxwidgets3.2-msw", package_set)
        self.assertIn("mingw-w64-ucrt-x86_64-qt6-base", package_set)
        self.assertIn("mingw-w64-ucrt-x86_64-qt6-webview", package_set)

        # Use concrete package names instead of groups/virtual targets so
        # cli.py's exact pacman -Q verification remains valid.
        self.assertNotIn("mingw-w64-ucrt-x86_64-toolchain", package_set)
        self.assertNotIn("mingw-w64-ucrt-x86_64-qt6", package_set)
        self.assertNotIn("mingw-w64-ucrt-x86_64-wxwidgets3.2", package_set)

        # Avoid the large documentation package from the Qt6 group.
        self.assertNotIn("mingw-w64-ucrt-x86_64-qt6-doc", package_set)

    def test_profile_loader_is_idempotent(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "etc").mkdir()
            profile = root / "etc" / "profile"
            profile.write_text("# stock profile\n", encoding="utf-8")
            self.assertTrue(install_profile_loader(root))
            self.assertFalse(install_profile_loader(root))
            content = profile.read_text(encoding="utf-8")
            self.assertEqual(content.count("WinDev - Load MSYS2 Custom Profile"), 1)
            self.assertIn("_Toolchains/msys2-profile.sh", content)

    def test_build_status_is_atomically_updated(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            status = write_build_status(root, "id1", "building", started_at_utc="now")
            self.assertEqual(json.loads(status.read_text())['status'], "building")
            write_build_status(root, "id1", "completed", started_at_utc="now")
            self.assertEqual(json.loads(status.read_text())['status'], "completed")
            self.assertFalse(status.with_name(status.name + ".tmp").exists())

    def test_lock_rejects_concurrent_operation(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            with BuildLock(root):
                with self.assertRaises(BuildLockError):
                    BuildLock(root).acquire()

    def test_failed_build_cleanup_removes_only_unpublished_staging_and_work(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            temp_stage, final_stage, work = (root / n for n in ("temp", "final", "work"))
            for path in (temp_stage, final_stage, work):
                path.mkdir()
            cleanup_build_artifacts(temp_stage, final_stage, work, keep_work=False)
            self.assertFalse(temp_stage.exists())
            self.assertFalse(final_stage.exists())
            self.assertFalse(work.exists())

    def test_published_build_survives_later_status_failure_cleanup(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            temp_stage, final_stage, work = (root / n for n in ("temp", "final", "work"))
            final_stage.mkdir()
            cleanup_build_artifacts(temp_stage, final_stage, work, keep_work=False, published=True)
            self.assertTrue(final_stage.exists())

    def test_keep_work_preserves_work_but_removes_partial_staging(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            temp_stage, final_stage, work = (root / n for n in ("temp", "final", "work"))
            temp_stage.mkdir()
            work.mkdir()
            cleanup_build_artifacts(temp_stage, final_stage, work, keep_work=True)
            self.assertFalse(temp_stage.exists())
            self.assertTrue(work.exists())

    def test_clean_preserves_completed_and_marks_building_as_abandoned(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            staging = root / "Staging"
            complete = staging / "WinDev-MSYS2-complete"
            incomplete = staging / ".WinDev-MSYS2-interrupted.building"
            complete.mkdir(parents=True)
            incomplete.mkdir()
            work = root / "Work" / "MSYS2" / "interrupted"
            work.mkdir(parents=True)
            status = write_build_status(root, "interrupted", "building", started_at_utc="now")
            with BuildLock(root):
                removed = clean_incomplete_builds(root)
            self.assertTrue(complete.exists())
            self.assertFalse(incomplete.exists())
            self.assertFalse(work.exists())
            self.assertEqual(json.loads(status.read_text())['status'], "abandoned")
            self.assertGreaterEqual(len(removed), 2)

    def test_clean_preserves_keep_work_and_unrelated_work(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            kept = root / "Work" / "MSYS2" / "debug-build"
            orphan = root / "Work" / "MSYS2" / "orphan"
            kept.mkdir(parents=True)
            orphan.mkdir()
            write_build_status(root, "debug-build", "failed", started_at_utc="now", keep_work=True)
            with BuildLock(root):
                clean_incomplete_builds(root)
            self.assertTrue(kept.exists())
            self.assertFalse(orphan.exists())

    def test_staging_completion_marker(self):
        with tempfile.TemporaryDirectory() as temporary:
            marker = write_staging_status(Path(temporary), "id2")
            payload = json.loads(marker.read_text(encoding="utf-8"))
            self.assertEqual(payload["status"], "completed")
            self.assertEqual(payload["build_id"], "id2")


if __name__ == "__main__":
    unittest.main()
