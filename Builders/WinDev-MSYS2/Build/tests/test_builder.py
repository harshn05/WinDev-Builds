from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

# unittest discovery adds the tests directory to sys.path, not the builder
# directory. Add the Build directory so the windev_msys2 package is importable.
BUILD = Path(__file__).resolve().parents[1]
if str(BUILD) not in sys.path:
    sys.path.insert(0, str(BUILD))

from windev_msys2.build_state import (
    BuildLock, BuildLockError, cleanup_build_artifacts, clean_incomplete_builds,
    write_build_status, write_staging_status,
)
from windev_msys2.config import load_config, resolve_package_cache_dir
from windev_msys2.integration import install_profile_loader
from windev_msys2.itk_patches import apply_itk_hdf5_patches
from windev_msys2.manifest import write_manifest
from windev_msys2.pacman_config import (
    PACMAN_CACHE_DIR, PACMAN_CACHE_LINK, render_pacman_config, temporary_pacman_config,
)


class BuilderTests(unittest.TestCase):
    def test_full_package_inventory_and_persistent_cache_settings(self):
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
        self.assertNotIn("mingw-w64-ucrt-x86_64-toolchain", package_set)
        self.assertNotIn("mingw-w64-ucrt-x86_64-qt6", package_set)
        self.assertNotIn("mingw-w64-ucrt-x86_64-wxwidgets3.2", package_set)
        self.assertNotIn("mingw-w64-ucrt-x86_64-qt6-doc", package_set)

        self.assertEqual(config["build"]["package_cache_dir"], "Cache/MSYS2/pkg")
        self.assertEqual(config["build"]["parallel_downloads"], 2)
        self.assertTrue(config["build"]["disable_download_timeout"])
        self.assertFalse(Path(config["build"]["package_cache_dir"]).is_absolute())
        self.assertEqual(PACMAN_CACHE_DIR, "/var/cache/windev-package-cache/pkg")
        self.assertEqual(PACMAN_CACHE_LINK.as_posix(), "var/cache/windev-package-cache/pkg")

    def test_cache_location_tracks_arbitrary_output_root_and_spaces(self):
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            for root in (base / "C Drive" / "WinDev Builds", base / "Portable SSD" / "WinDev"):
                cache = resolve_package_cache_dir(root, load_config(BUILD / "config" / "packages.toml"))
                self.assertEqual(cache, (root / "Cache" / "MSYS2" / "pkg").resolve())
                self.assertTrue(cache.is_relative_to(root.resolve()))

    def test_cache_dir_setting_rejects_absolute_and_parent_paths(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            config_path = BUILD / "config" / "packages.toml"
            original = config_path.read_text(encoding="utf-8")
            for invalid in ("../outside/pkg", "C:/outside/pkg", "/outside/pkg"):
                with self.subTest(invalid=invalid):
                    altered = original.replace('package_cache_dir = "Cache/MSYS2/pkg"',
                                               f'package_cache_dir = "{invalid}"')
                    candidate = root / "packages.toml"
                    candidate.write_text(altered, encoding="utf-8")
                    with self.assertRaises(ValueError):
                        load_config(candidate)

    def test_pacman_config_rewrites_options_and_preserves_other_sections(self):
        original = """# pacman config\n[options]\nHoldPkg = pacman\n#CacheDir = /var/cache/pacman/pkg/\nParallelDownloads = 5\n\n[ucrt64]\nInclude = /etc/pacman.d/mirrorlist.mingw\n"""
        result = render_pacman_config(
            original, parallel_downloads=2, disable_download_timeout=True,
        )
        self.assertIn(f"CacheDir = {PACMAN_CACHE_DIR}", result)
        self.assertIn("ParallelDownloads = 2", result)
        self.assertIn("DisableDownloadTimeout", result)
        self.assertIn("[ucrt64]\nInclude = /etc/pacman.d/mirrorlist.mingw", result)
        self.assertNotIn("ParallelDownloads = 5", result)
        self.assertEqual(sum(line.lstrip().startswith("CacheDir = ") for line in result.splitlines()), 1)
        self.assertNotIn("WinDev", result)

    def test_pacman_config_flag_can_be_removed(self):
        original = "[options]\nDisableDownloadTimeout\nParallelDownloads = 5\n"
        result = render_pacman_config(
            original, parallel_downloads=3, disable_download_timeout=False,
        )
        self.assertNotIn("DisableDownloadTimeout", result)
        self.assertIn("ParallelDownloads = 3", result)

    def test_pacman_config_restores_exact_original_bytes_and_removes_junction(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            conf = root / "etc" / "pacman.conf"
            conf.parent.mkdir()
            original = b"[options]\r\nHoldPkg = pacman\r\n"
            conf.write_bytes(original)
            cache = root / "C Drive" / "WinDev Builds" / "Build-Output" / "Cache" / "MSYS2" / "pkg"
            with mock.patch("windev_msys2.pacman_config._create_directory_junction") as create_link, \
                 mock.patch("windev_msys2.pacman_config._remove_directory_junction") as remove_link:
                with temporary_pacman_config(root, cache, parallel_downloads=2, disable_download_timeout=True):
                    active = conf.read_text(encoding="utf-8")
                    self.assertIn(f"CacheDir = {PACMAN_CACHE_DIR}", active)
                    self.assertNotIn("C Drive", active)
                    self.assertTrue(cache.is_dir())
                    create_link.assert_called_once_with(root / PACMAN_CACHE_LINK, cache)
                self.assertEqual(conf.read_bytes(), original)
                remove_link.assert_called_once_with(root / PACMAN_CACHE_LINK)

    def test_pacman_config_restores_after_exception(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            conf = root / "etc" / "pacman.conf"
            conf.parent.mkdir()
            original = b"[options]\nHoldPkg = pacman\n"
            conf.write_bytes(original)
            with mock.patch("windev_msys2.pacman_config._create_directory_junction"), \
                 mock.patch("windev_msys2.pacman_config._remove_directory_junction") as remove_link:
                with self.assertRaisesRegex(RuntimeError, "simulated failure"):
                    with temporary_pacman_config(root, root / "cache"):
                        self.assertIn(f"CacheDir = {PACMAN_CACHE_DIR}", conf.read_text(encoding="utf-8"))
                        raise RuntimeError("simulated failure")
                remove_link.assert_called_once_with(root / PACMAN_CACHE_LINK)
            self.assertEqual(conf.read_bytes(), original)

    @staticmethod
    def _create_itk_fixture(root: Path):
        itk = root / "ucrt64" / "lib" / "cmake" / "ITK"
        modules = itk / "Modules"
        modules.mkdir(parents=True)
        release_old = (
            b'IMPORTED_LINK_DEPENDENT_LIBRARIES_RELEASE '
            b'"hdf5_cpp-shared;hdf5-shared;hdf5_hl-shared"'
        )
        release_data = b"line 1\n" + release_old + b"\n" + release_old + b"\n"
        target_data = (
            b'  INTERFACE_LINK_LIBRARIES "hdf5_cpp-shared;hdf5-shared;hdf5_hl-shared;other"\n'
            b'  # unrelated note hdf5_cpp-shared;hdf5-shared;hdf5_hl-shared\n'
        )
        module_data = (
            b'set(ITKHDF5_LIBRARIES "hdf5_cpp-shared;hdf5-shared;hdf5_hl-shared")\n'
        )
        paths = {
            "release": itk / "ITKTargets-release.cmake",
            "target": itk / "ITKTargets.cmake",
            "module": modules / "ITKHDF5.cmake",
        }
        data = {"release": release_data, "target": target_data, "module": module_data}
        for name, path in paths.items():
            path.write_bytes(data[name])
        return paths, data

    @staticmethod
    def _quiet_logger():
        class Logger:
            def info(self, *args): pass
            def warning(self, *args): pass
        return Logger()

    def test_itk_5_4_8_1_hdf5_patches_apply_all_three_files_and_create_backups(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            paths, originals = self._create_itk_fixture(root)
            result = apply_itk_hdf5_patches(
                root, self._quiet_logger(), itk_package_version="5.4.8-1",
            )

            self.assertEqual(result["status"], "applied")
            self.assertEqual(result["itk_package_version"], "5.4.8-1")
            self.assertEqual([p["replacements"] for p in result["patches"]], [2, 1, 1])
            self.assertEqual(paths["release"].read_bytes().count(b'"hdf5_cpp;hdf5;hdf5_hl"'), 2)
            target_bytes = paths["target"].read_bytes()
            self.assertIn(b'INTERFACE_LINK_LIBRARIES "hdf5_cpp;hdf5;hdf5_hl;other"', target_bytes)
            self.assertIn(b'# unrelated note hdf5_cpp-shared;hdf5-shared;hdf5_hl-shared', target_bytes)
            self.assertIn(b'set(ITKHDF5_LIBRARIES "hdf5_cpp;hdf5;hdf5_hl")', paths["module"].read_bytes())
            for name, path in paths.items():
                self.assertEqual(Path(str(path) + ".bak").read_bytes(), originals[name])

    def test_itk_hdf5_patches_are_idempotent_and_do_not_overwrite_backups(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            paths, _ = self._create_itk_fixture(root)
            first = apply_itk_hdf5_patches(root, self._quiet_logger())
            backups = {name: Path(str(path) + ".bak").read_bytes() for name, path in paths.items()}
            patched = {name: path.read_bytes() for name, path in paths.items()}
            second = apply_itk_hdf5_patches(root, self._quiet_logger())
            self.assertEqual(first["status"], "applied")
            self.assertEqual(second["status"], "already_patched")
            for name, path in paths.items():
                self.assertEqual(path.read_bytes(), patched[name])
                self.assertEqual(Path(str(path) + ".bak").read_bytes(), backups[name])

    def test_itk_hdf5_patch_preflight_fails_without_partial_modification(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            paths, originals = self._create_itk_fixture(root)
            unexpected = b'set(ITKHDF5_LIBRARIES "new-upstream-format")\n'
            paths["module"].write_bytes(unexpected)
            with self.assertRaisesRegex(RuntimeError, "Unexpected ITK/HDF5 metadata"):
                apply_itk_hdf5_patches(root, self._quiet_logger(), itk_package_version="future")
            self.assertEqual(paths["release"].read_bytes(), originals["release"])
            self.assertEqual(paths["target"].read_bytes(), originals["target"])
            self.assertEqual(paths["module"].read_bytes(), unexpected)
            self.assertFalse(list(paths["release"].parent.rglob("*.bak")))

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

    def test_manifest_records_cache_settings_without_machine_absolute_path(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            path = write_manifest(
                root, "cache-test", {"version": "test"}, ["axel"], "pacman 1.0-1\n",
                build_settings={
                    "package_cache_dir": "Cache/MSYS2/pkg",
                    "parallel_downloads": 2,
                    "disable_download_timeout": True,
                },
            )
            payload = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(payload["build_settings"]["package_cache_dir"], "Cache/MSYS2/pkg")
            self.assertEqual(payload["build_settings"]["parallel_downloads"], 2)
            self.assertNotIn(str(root), path.read_text(encoding="utf-8"))

    def test_staging_completion_marker(self):
        with tempfile.TemporaryDirectory() as temporary:
            marker = write_staging_status(Path(temporary), "id2")
            payload = json.loads(marker.read_text(encoding="utf-8"))
            self.assertEqual(payload["status"], "completed")
            self.assertEqual(payload["build_id"], "id2")


if __name__ == "__main__":
    unittest.main()
