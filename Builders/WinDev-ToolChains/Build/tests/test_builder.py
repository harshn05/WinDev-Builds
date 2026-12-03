from __future__ import annotations

import json
import logging
import io
import tempfile
import unittest
import sys
from pathlib import Path
from unittest.mock import patch

BUILD_DIR = Path(__file__).resolve().parents[1]
if str(BUILD_DIR) not in sys.path:
    sys.path.insert(0, str(BUILD_DIR))

from windev_toolchains.archive import extract_tar_zst, find_single_directory
from windev_toolchains.downloader import download_script
from windev_toolchains.manifest import write_manifest
from windev_toolchains.msvc import build_portable_msvc
from windev_toolchains.validator import validate


class ArchiveLayoutTests(unittest.TestCase):
    def test_finds_unique_mingw_root(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            expected = root / "package" / "mingw64"
            expected.mkdir(parents=True)
            self.assertEqual(find_single_directory(root, "mingw64"), expected)

    def test_rejects_ambiguous_mingw_roots(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "one" / "mingw64").mkdir(parents=True)
            (root / "two" / "mingw64").mkdir(parents=True)
            with self.assertRaisesRegex(RuntimeError, "Expected exactly one"):
                find_single_directory(root, "mingw64")


class ZstdExtractionTests(unittest.TestCase):
    def test_llvm_decompression_allows_one_gibibyte_window(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            archive = root / "llvm.tar.zst"
            archive.write_bytes(b"test")
            destination = root / "out"
            observed = {}

            class FakeProcess:
                def __init__(self, command, **kwargs):
                    observed["zstd_command"] = command
                    self.stdout = io.BytesIO(b"tar-stream")
                    self.stderr = io.BytesIO(b"")
                    self.returncode = 0

                def poll(self):
                    return self.returncode

                def wait(self):
                    return self.returncode

                def kill(self):
                    self.returncode = -9

            class FakeTarResult:
                returncode = 0
                stdout = ""

            logger = logging.getLogger("test-zstd-extraction")
            with (
                patch("windev_toolchains.archive.find_zstd", return_value=root / "zstd.exe"),
                patch("windev_toolchains.archive.find_tar", return_value="tar.exe"),
                patch("windev_toolchains.archive.subprocess.Popen", side_effect=FakeProcess),
                patch("windev_toolchains.archive.subprocess.run", return_value=FakeTarResult()) as run_tar,
            ):
                extract_tar_zst(archive, destination, root, logger)

            self.assertIn("--long=30", observed["zstd_command"])
            self.assertEqual(observed["zstd_command"][-2:], ["-c", str(archive)])
            self.assertEqual(run_tar.call_args.args[0], ["tar.exe", "-xf", "-", "-C", str(destination)])



class ManifestTests(unittest.TestCase):
    def test_default_mode_records_interactive_prompt_and_notice_is_not_consent(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            module = Path(temporary)
            manifest_path = write_manifest(module, "test-build", {}, {"validated": True})
            data = json.loads(manifest_path.read_text(encoding="utf-8"))
            notice = data["license_notice"]
            self.assertFalse(notice["interpreted_as_acceptance"])
            self.assertEqual(notice["acceptance_mode"], "interactive_upstream_prompt")
            self.assertFalse(notice["explicit_cli_opt_in_used"])
            self.assertFalse(notice["upstream_accept_license_flag_passed"])
            self.assertFalse(notice["builder_auto_accepts_by_default"])

    def test_explicit_opt_in_is_recorded_without_reinterpreting_notice(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            module = Path(temporary)
            manifest_path = write_manifest(
                module, "test-build", {}, {"validated": True}, accept_msvc_license=True
            )
            data = json.loads(manifest_path.read_text(encoding="utf-8"))
            notice = data["license_notice"]
            self.assertFalse(notice["interpreted_as_acceptance"])
            self.assertEqual(notice["acceptance_mode"], "explicit_cli_opt_in")
            self.assertTrue(notice["explicit_cli_opt_in_used"])
            self.assertTrue(notice["upstream_accept_license_flag_passed"])
            self.assertFalse(notice["builder_auto_accepts_by_default"])


class ValidationTests(unittest.TestCase):
    def _touch(self, path: Path) -> Path:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("", encoding="utf-8")
        return path

    def test_missing_component_is_reported(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            module = Path(temporary)
            with self.assertRaisesRegex(RuntimeError, "MinGW GCC compiler"):
                validate(module, full=True)

    def test_expected_layout_and_version_probes(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            module = Path(temporary)
            for relative in (
                "clang/include",
                "clang/libexec",
                "clang/share",
                "mingw64/include",
                "mingw64/lib",
                "mingw64/libexec",
                "mingw64/share",
                "mingw64/x86_64-w64-mingw32",
                "clang/bin/clang.exe",
                "clang/bin/clang-cl.exe",
                "clang/lib/libomp.lib",
                "mingw64/bin/gcc.exe",
                "mingw64/bin/g++.exe",
                "mingw64/mingwvars.bat",
                "mingw64/version_info.txt",
                "msvc/setup_x64.bat",
                "msvc/VC/Tools/MSVC/14.52/bin/Hostx64/x64/cl.exe",
                "msvc/VC/Tools/MSVC/14.52/bin/Hostx64/x64/link.exe",
                "msvc/Windows Kits/10/Include/28000/ucrt/stdio.h",
                "msvc/Windows Kits/10/Lib/28000/ucrt/x64/ucrt.lib",
                "msvc/Windows Kits/10/bin/28000/x64/rc.exe",
            ):
                target = module / relative
                if relative.endswith(("include", "libexec", "share", "x86_64-w64-mingw32")):
                    target.mkdir(parents=True, exist_ok=True)
                else:
                    self._touch(target)

            class Completed:
                returncode = 0
                stdout = "test compiler version"

            with patch("windev_toolchains.validator.subprocess.run", return_value=Completed()):
                result = validate(module, full=True)
            self.assertTrue(result["validated"])
            self.assertEqual(result["msvc_toolset_versions"], ["14.52"])
            self.assertEqual(result["windows_sdk_versions"], ["28000"])


class UpstreamScriptSafetyTests(unittest.TestCase):
    def test_script_without_interactive_license_prompt_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            target = Path(temporary) / "portable-msvc.py"
            response = io.BytesIO(b"print('upstream script changed')\n")
            with patch("windev_toolchains.downloader.urllib.request.urlopen", return_value=response):
                with self.assertRaisesRegex(RuntimeError, "interactive license prompt"):
                    download_script("https://example.invalid/portable-msvc.py", target, logging.getLogger("test"))
            self.assertFalse(target.exists())

    def test_expected_interactive_prompt_is_accepted_and_hashed(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            target = Path(temporary) / "portable-msvc.py"
            content = (
                b"--accept-license\n"
                b"if not args.accept_license:\n"
                b"    accept = input('Do you accept Visual Studio license at URL [Y/N] ? ')\n"
            )
            response = io.BytesIO(content)
            with patch("windev_toolchains.downloader.urllib.request.urlopen", return_value=response):
                actual_path, digest = download_script(
                    "https://example.invalid/portable-msvc.py", target, logging.getLogger("test")
                )
            self.assertEqual(actual_path, target)
            self.assertEqual(len(digest), 64)
            self.assertEqual(target.read_bytes(), content)


class MsvcConsentTests(unittest.TestCase):
    def _run_msvc(self, accept_license: bool) -> list[str]:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            script = root / "portable-msvc.py"
            script.write_text(
                '--accept-license\n'
                'if not args.accept_license:\n'
                '    accept = input("Do you accept Visual Studio license at URL [Y/N] ? ")\n',
                encoding="utf-8",
            )
            runner = root / "runner"
            destination = root / "staged" / "msvc"
            seen = {}

            class Completed:
                returncode = 0

            def fake_run(command, cwd, check):
                seen["command"] = command
                seen["cwd"] = cwd
                output = Path(cwd) / "msvc"
                (output / "VC" / "Tools" / "MSVC" / "14.52").mkdir(parents=True)
                (output / "Windows Kits" / "10" / "Include").mkdir(parents=True)
                (output / "Windows Kits" / "10" / "bin" / "28000").mkdir(parents=True)
                (output / "setup_x64.bat").write_text("@echo off\n", encoding="utf-8")
                return Completed()

            with patch("windev_toolchains.msvc.subprocess.run", side_effect=fake_run):
                build_portable_msvc(
                    script, runner, destination,
                    host="x64", target="x64", vs="latest",
                    msvc_version="", sdk_version="", accept_license=accept_license,
                    logger=logging.getLogger("test"),
                )

            self.assertEqual(seen["cwd"], runner)
            self.assertTrue((destination / "setup_x64.bat").is_file())
            return seen["command"]

    def test_default_mode_does_not_pass_acceptance_flag(self) -> None:
        command = self._run_msvc(accept_license=False)
        self.assertNotIn("--accept-license", command)

    def test_explicit_cli_opt_in_passes_acceptance_flag(self) -> None:
        command = self._run_msvc(accept_license=True)
        self.assertIn("--accept-license", command)
        self.assertEqual(command.count("--accept-license"), 1)

    def test_declined_or_incomplete_install_is_not_published(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            script = root / "portable-msvc.py"
            script.write_text(
                'if not args.accept_license:\n'
                '    accept = input("Do you accept Visual Studio license at URL [Y/N] ? ")\n',
                encoding="utf-8",
            )

            class Completed:
                returncode = 0

            with patch("windev_toolchains.msvc.subprocess.run", return_value=Completed()):
                with self.assertRaisesRegex(RuntimeError, "license may have been declined"):
                    build_portable_msvc(
                        script, root / "runner", root / "staged" / "msvc",
                        host="x64", target="x64", vs="latest",
                        msvc_version="", sdk_version="", logger=logging.getLogger("test"),
                    )
            self.assertFalse((root / "staged" / "msvc").exists())


if __name__ == "__main__":
    unittest.main()
