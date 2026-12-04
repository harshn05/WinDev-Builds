from pathlib import Path
import json
import tempfile
import unittest
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from adapters.base import discover, load_package_specs  # noqa: E402


class BaseAdapterTests(unittest.TestCase):
    def _fixture(self, root: Path):
        payload = root / "WinDev-Base"
        (payload / "_Tools" / "cmake").mkdir(parents=True)
        (payload / "_Tools" / "cmake" / "LICENSE.txt").write_bytes(b"license\r\n")
        (payload / "_Tools" / "ninja.exe").write_bytes(b"binary")
        manifest = payload / "Build-Manifest.json"
        manifest.write_text(json.dumps({
            "module": "WinDev-Base",
            "packages": [
                {"name": "cmake", "status": "Installed", "version": "3.30.0", "url": "https://example.test/cmake"},
                {"name": "ninja", "status": "Installed", "version": "1.12.0", "url": "https://example.test/ninja"},
                {"name": "optional_missing", "status": "Failed", "version": "unknown", "url": ""},
                {"name": "not_in_payload", "status": "Installed", "version": "1.0", "url": "https://example.test/missing"},
            ],
        }), encoding="utf-8")
        specs = {
            "cmake": {"destination": "_Tools/cmake", "install_type": "program_folder"},
            "ninja": {"destination": "_Tools/ninja.exe", "install_type": "executable"},
            "optional_missing": {"destination": "_Tools/missing", "install_type": "program_folder"},
            "not_in_payload": {"destination": "_Tools/not-present", "install_type": "program_folder"},
        }
        return payload, manifest, specs

    def test_discovers_only_installed_packages_present_in_payload(self):
        with tempfile.TemporaryDirectory() as temp:
            payload, manifest, specs = self._fixture(Path(temp))
            records = discover(payload, manifest, {"package_specs": specs})
            self.assertEqual([record.name for record in records], ["cmake", "ninja"])

    def test_uses_manifest_version_and_source_url(self):
        with tempfile.TemporaryDirectory() as temp:
            payload, manifest, specs = self._fixture(Path(temp))
            records = discover(payload, manifest, {"package_specs": specs})
            cmake = records[0]
            self.assertEqual(cmake.version, "3.30.0")
            self.assertEqual(cmake.source.url, "https://example.test/cmake")
            self.assertEqual(cmake.discovery.confidence, "verified")

    def test_attributes_legal_file_only_under_unique_directory_destination(self):
        with tempfile.TemporaryDirectory() as temp:
            payload, manifest, specs = self._fixture(Path(temp))
            records = discover(payload, manifest, {"package_specs": specs})
            self.assertEqual(records[0].license.files, ("_Tools/cmake/LICENSE.txt",))
            self.assertEqual(records[0].license.status, "needs-review")
            self.assertEqual(records[1].license.files, ())
            self.assertEqual(records[1].license.status, "unknown")

    def test_rejects_manifest_for_another_module(self):
        with tempfile.TemporaryDirectory() as temp:
            payload, manifest, specs = self._fixture(Path(temp))
            data = json.loads(manifest.read_text(encoding="utf-8"))
            data["module"] = "WinDev-Python"
            manifest.write_text(json.dumps(data), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "expected WinDev-Base"):
                discover(payload, manifest, {"package_specs": specs})

    def test_omits_ambiguous_shared_destination_legal_attribution(self):
        with tempfile.TemporaryDirectory() as temp:
            payload, manifest, specs = self._fixture(Path(temp))
            data = json.loads(manifest.read_text(encoding="utf-8"))
            data["packages"].append({"name": "cmake_alias", "status": "Installed", "version": "3.30.0", "url": ""})
            manifest.write_text(json.dumps(data), encoding="utf-8")
            specs["cmake_alias"] = {"destination": "_Tools/cmake", "install_type": "program_folder"}
            records = discover(payload, manifest, {"package_specs": specs})
            cmake = next(record for record in records if record.name == "cmake")
            self.assertEqual(cmake.license.files, ())
            self.assertEqual(cmake.license.status, "unknown")

    def test_loads_real_toml_package_table(self):
        with tempfile.TemporaryDirectory() as temp:
            config = Path(temp) / "packages.toml"
            config.write_text('[packages.cmake]\ndestination = "_Tools/cmake"\ninstall_type = "program_folder"\n', encoding="utf-8")
            specs = load_package_specs(config)
            self.assertEqual(specs["cmake"]["destination"], "_Tools/cmake")


if __name__ == "__main__":
    unittest.main()
