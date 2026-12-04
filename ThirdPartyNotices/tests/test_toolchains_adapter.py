from pathlib import Path
import json
import tempfile
import unittest
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from adapters.toolchains import discover  # noqa: E402


class ToolChainsAdapterTests(unittest.TestCase):
    def _fixture(self, root: Path, *, mode="minimal"):
        payload = root / "WinDev-ToolChains"
        mingw = payload / "mingw64"
        msvc = payload / "msvc"
        (mingw / "bin").mkdir(parents=True)
        (mingw / "bin" / "gcc.exe").write_bytes(b"gcc")
        (mingw / "bin" / "g++.exe").write_bytes(b"g++")
        (mingw / "version_info.txt").write_text("mingw", encoding="utf-8")
        (msvc / "VC" / "Tools" / "MSVC" / "14.52" / "bin" / "Hostx64" / "x64").mkdir(parents=True)
        (msvc / "VC" / "Tools" / "MSVC" / "14.52" / "bin" / "Hostx64" / "x64" / "cl.exe").write_bytes(b"cl")
        (msvc / "setup_x64.bat").write_text("@echo off", encoding="utf-8")
        (msvc / "Windows Kits" / "10" / "Include" / "28000").mkdir(parents=True)
        (payload / "accept_license_for_msvc.txt").write_text("Informational notice only", encoding="utf-8")
        (mingw / "LICENSE.txt").write_bytes(b"mingw license\r\n")
        sources = {
            "mingw": {"version": "GCC 15.2.0 / MinGW-w64 13.0.0 (r2)", "release_url": "https://example.test/mingw", "asset_url": "https://example.test/mingw.7z"},
            "msvc": {"script_url": "https://example.test/portable-msvc.py", "script_sha256": "0"*64, "msvc_toolset_versions": "14.52", "windows_sdk_versions": "28000"},
        }
        if mode == "full":
            clang = payload / "clang"
            (clang / "bin").mkdir(parents=True)
            (clang / "bin" / "clang.exe").write_bytes(b"clang")
            (clang / "bin" / "clang-cl.exe").write_bytes(b"clang-cl")
            sources["llvm"] = {"version": "23.1.5", "release_url": "https://example.test/llvm", "asset_url": "https://example.test/llvm.tar.zst"}
        manifest = payload / "Build-Manifest.json"
        manifest.write_text(json.dumps({
            "module": "WinDev-ToolChains",
            "build_status": "completed",
            "build_mode": mode,
            "sources": sources,
            "validation": {"msvc_toolset_versions": ["14.52"], "windows_sdk_versions": ["28000"]},
            "license_notice": {"file": "accept_license_for_msvc.txt", "interpreted_as_acceptance": False},
        }), encoding="utf-8")
        return payload, manifest

    def test_minimal_discovers_mingw_and_msvc_only(self):
        with tempfile.TemporaryDirectory() as temp:
            payload, manifest = self._fixture(Path(temp), mode="minimal")
            records = discover(payload, manifest)
            self.assertEqual({r.name for r in records}, {"MinGW", "Microsoft Visual C++ Build Tools"})

    def test_full_discovers_llvm_in_addition_to_minimal_components(self):
        with tempfile.TemporaryDirectory() as temp:
            payload, manifest = self._fixture(Path(temp), mode="full")
            records = discover(payload, manifest)
            self.assertEqual({r.name for r in records}, {"MinGW", "Microsoft Visual C++ Build Tools", "LLVM/Clang"})

    def test_requires_llvm_manifest_entry_in_full_mode(self):
        with tempfile.TemporaryDirectory() as temp:
            payload, manifest = self._fixture(Path(temp), mode="full")
            data = json.loads(manifest.read_text(encoding="utf-8"))
            del data["sources"]["llvm"]
            manifest.write_text(json.dumps(data), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "sources.llvm"):
                discover(payload, manifest)

    def test_rejects_minimal_manifest_with_llvm_source(self):
        with tempfile.TemporaryDirectory() as temp:
            payload, manifest = self._fixture(Path(temp), mode="minimal")
            data = json.loads(manifest.read_text(encoding="utf-8"))
            data["sources"]["llvm"] = {"version": "23.1.5"}
            manifest.write_text(json.dumps(data), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "unexpectedly contains"):
                discover(payload, manifest)

    def test_rejects_manifest_for_another_module(self):
        with tempfile.TemporaryDirectory() as temp:
            payload, manifest = self._fixture(Path(temp))
            data = json.loads(manifest.read_text(encoding="utf-8"))
            data["module"] = "WinDev-Base"
            manifest.write_text(json.dumps(data), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "expected WinDev-ToolChains"):
                discover(payload, manifest)

    def test_rejects_incomplete_manifest(self):
        with tempfile.TemporaryDirectory() as temp:
            payload, manifest = self._fixture(Path(temp))
            data = json.loads(manifest.read_text(encoding="utf-8"))
            data["build_status"] = "failed"
            manifest.write_text(json.dumps(data), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "build_status"):
                discover(payload, manifest)

    def test_requires_payload_roots_and_anchor_files(self):
        with tempfile.TemporaryDirectory() as temp:
            payload, manifest = self._fixture(Path(temp))
            (payload / "mingw64" / "bin" / "gcc.exe").unlink()
            (payload / "mingw64" / "bin" / "g++.exe").unlink()
            (payload / "mingw64" / "version_info.txt").unlink()
            with self.assertRaisesRegex(FileNotFoundError, "no expected component files"):
                discover(payload, manifest)

    def test_msvc_notice_is_notice_not_acceptance_or_license_file(self):
        with tempfile.TemporaryDirectory() as temp:
            payload, manifest = self._fixture(Path(temp))
            records = discover(payload, manifest)
            msvc = next(r for r in records if r.name == "Microsoft Visual C++ Build Tools")
            self.assertIn("accept_license_for_msvc.txt", msvc.notices)
            self.assertNotIn("accept_license_for_msvc.txt", msvc.license.files)
            self.assertIsNone(msvc.license.expression)

    def test_attributes_license_only_under_own_component_root(self):
        with tempfile.TemporaryDirectory() as temp:
            payload, manifest = self._fixture(Path(temp))
            (payload / "LICENSE").write_text("root-level ambiguous", encoding="utf-8")
            records = discover(payload, manifest)
            mingw = next(r for r in records if r.name == "MinGW")
            self.assertEqual(mingw.license.files, ("mingw64/LICENSE.txt",))
            self.assertEqual(mingw.license.status, "needs-review")

    def test_manifest_license_notice_metadata_does_not_assert_acceptance(self):
        with tempfile.TemporaryDirectory() as temp:
            payload, manifest = self._fixture(Path(temp))
            records = discover(payload, manifest)
            msvc = next(r for r in records if r.name == "Microsoft Visual C++ Build Tools")
            self.assertTrue(msvc.review_required)
            self.assertEqual(msvc.license.status, "unknown")


if __name__ == "__main__":
    unittest.main()
