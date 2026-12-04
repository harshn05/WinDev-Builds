from pathlib import Path
import json
import tempfile
import unittest
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from adapters.python import discover  # noqa: E402


class PythonAdapterTests(unittest.TestCase):
    def _fixture(self, root: Path, *, mode="minimal", installed=None):
        payload = root / "WinDev-Python"
        python = payload / "python"
        dist = python / "Lib" / "site-packages" / "Example_Package-1.2.3.dist-info"
        dist.mkdir(parents=True)
        (python / "python.exe").write_bytes(b"python runtime")
        (dist / "METADATA").write_text(
            "Metadata-Version: 2.4\nName: Example_Package\nVersion: 1.2.3\nLicense-Expression: MIT\nLicense-File: licenses/LICENSE.txt\n\n",
            encoding="utf-8",
        )
        (dist / "licenses").mkdir()
        (dist / "licenses" / "LICENSE.txt").write_bytes(b"exact license bytes\r\n")
        (dist / "direct_url.json").write_text(json.dumps({"url":"https://example.test/example"}), encoding="utf-8")
        (python / "Lib" / "site-packages" / "dep-4.5.6.dist-info").mkdir()
        dep = python / "Lib" / "site-packages" / "dep-4.5.6.dist-info"
        (dep / "METADATA").write_text("Metadata-Version: 2.1\nName: dep\nVersion: 4.5.6\n\n", encoding="utf-8")
        manifest = payload / "Build-Manifest.json"
        manifest.write_text(json.dumps({
            "module": "WinDev-Python",
            "build_status": "completed",
            "build_mode": mode,
            "installed_packages": installed if installed is not None else ([] if mode == "minimal" else ["example-package"]),
            "runtime": {
                "distribution": "WinPython",
                "winpython_version": "3.14.10.0",
                "python_version": "3.14.10",
                "release_url": "https://example.test/winpython",
            },
        }), encoding="utf-8")
        return payload, manifest

    def test_discovers_runtime_even_when_minimal_manifest_package_list_is_empty(self):
        with tempfile.TemporaryDirectory() as temp:
            payload, manifest = self._fixture(Path(temp), mode="minimal", installed=[])
            records = discover(payload, manifest)
            runtime = next(r for r in records if r.component_type == "python-runtime-distribution")
            self.assertEqual(runtime.name, "WinPython")
            self.assertEqual(runtime.version, "3.14.10.0")
            self.assertIn("python/python.exe", runtime.discovery.evidence)

    def test_discovers_staged_distributions_not_only_manifest_roots(self):
        with tempfile.TemporaryDirectory() as temp:
            payload, manifest = self._fixture(Path(temp), mode="full", installed=["example-package"])
            records = discover(payload, manifest)
            names = {r.name for r in records}
            self.assertEqual(names, {"WinPython", "Example_Package", "dep"})

    def test_uses_metadata_version_and_direct_url(self):
        with tempfile.TemporaryDirectory() as temp:
            payload, manifest = self._fixture(Path(temp))
            records = discover(payload, manifest)
            package = next(r for r in records if r.name == "Example_Package")
            self.assertEqual(package.version, "1.2.3")
            self.assertEqual(package.source.url, "https://example.test/example")

    def test_associates_only_distribution_owned_declared_license_files(self):
        with tempfile.TemporaryDirectory() as temp:
            payload, manifest = self._fixture(Path(temp))
            records = discover(payload, manifest)
            package = next(r for r in records if r.name == "Example_Package")
            self.assertEqual(package.license.files, ("python/Lib/site-packages/Example_Package-1.2.3.dist-info/licenses/LICENSE.txt",))
            self.assertEqual(package.license.expression, "MIT")
            self.assertEqual(package.license.status, "needs-review")

    def test_free_form_license_field_is_not_treated_as_expression(self):
        with tempfile.TemporaryDirectory() as temp:
            payload, manifest = self._fixture(Path(temp))
            metadata = next(payload.rglob("METADATA"))
            metadata.write_text("Metadata-Version: 2.1\nName: Example_Package\nVersion: 1.2.3\nLicense: BSD-like, see upstream\n\n", encoding="utf-8")
            records = discover(payload, manifest)
            package = next(r for r in records if r.name == "Example_Package")
            self.assertIsNone(package.license.expression)
            self.assertEqual(package.license.status, "needs-review")

    def test_rejects_manifest_for_another_module(self):
        with tempfile.TemporaryDirectory() as temp:
            payload, manifest = self._fixture(Path(temp))
            data = json.loads(manifest.read_text(encoding="utf-8"))
            data["module"] = "WinDev-Base"
            manifest.write_text(json.dumps(data), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "expected WinDev-Python"):
                discover(payload, manifest)

    def test_rejects_missing_runtime_metadata(self):
        with tempfile.TemporaryDirectory() as temp:
            payload, manifest = self._fixture(Path(temp))
            data = json.loads(manifest.read_text(encoding="utf-8"))
            del data["runtime"]
            manifest.write_text(json.dumps(data), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "runtime metadata"):
                discover(payload, manifest)

    def test_supports_legacy_single_file_egg_info_without_claiming_neighbor_license(self):
        with tempfile.TemporaryDirectory() as temp:
            payload, manifest = self._fixture(Path(temp))
            # Remove the fixture dist-info and replace it with a legacy egg-info file.
            dist = next((payload / "python").rglob("Example_Package-1.2.3.dist-info"))
            import shutil
            shutil.rmtree(dist)
            egg = payload / "python" / "Lib" / "site-packages" / "Example_Package.egg-info"
            egg.parent.mkdir(parents=True, exist_ok=True)
            egg.write_text("Metadata-Version: 1.2\nName: Example_Package\nVersion: 1.2.3\n\n", encoding="utf-8")
            (egg.parent / "LICENSE").write_text("shared, not uniquely owned", encoding="utf-8")
            records = discover(payload, manifest)
            package = next(r for r in records if r.name == "Example_Package")
            self.assertEqual(package.license.files, ())

    def test_rejects_incomplete_build_manifest(self):
        with tempfile.TemporaryDirectory() as temp:
            payload, manifest = self._fixture(Path(temp))
            data = json.loads(manifest.read_text(encoding="utf-8"))
            data["build_status"] = "failed"
            manifest.write_text(json.dumps(data), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "build_status must be completed"):
                discover(payload, manifest)

    def test_rejects_payload_without_python_interpreter(self):
        with tempfile.TemporaryDirectory() as temp:
            payload, manifest = self._fixture(Path(temp))
            (payload / "python" / "python.exe").unlink()
            with self.assertRaisesRegex(FileNotFoundError, "staged WinPython interpreter"):
                discover(payload, manifest)


if __name__ == "__main__":
    unittest.main()
