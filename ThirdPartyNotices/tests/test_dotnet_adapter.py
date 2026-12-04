from pathlib import Path
import json
import tempfile
import unittest
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from adapters.dotnet import discover  # noqa: E402


class DotNetAdapterTests(unittest.TestCase):
    def _fixture(self, root: Path, *, mode="minimal", packages=None, packs=None):
        payload = root / "WinDev-DotNet"
        (payload / "sdk" / "11.0.100").mkdir(parents=True)
        (payload / "host" / "fxr" / "11.0.0").mkdir(parents=True)
        (payload / "shared" / "Microsoft.NETCore.App" / "11.0.0").mkdir(parents=True)
        (payload / "packs" / "Microsoft.NETCore.App.Ref" / "11.0.0").mkdir(parents=True)
        (payload / "dotnet.exe").write_bytes(b"dotnet")
        (payload / "LICENSE.txt").write_bytes(b"SDK license\r\n")
        (payload / "ThirdPartyNotices.txt").write_bytes(b"SDK notices\r\n")
        sdk_legal = payload / "sdk" / "11.0.100" / "LICENSE.txt"
        sdk_legal.write_bytes(b"sdk subcomponent license")
        framework_legal = payload / "shared" / "Microsoft.NETCore.App" / "11.0.0" / "LICENSE.txt"
        framework_legal.write_bytes(b"runtime license")

        packages = list(packages or [])
        packs = list(packs or [])
        for item in packs:
            pack_dir = payload / "packs" / item["id"] / item["version"]
            pack_dir.mkdir(parents=True, exist_ok=True)
            (pack_dir / "LICENSE.txt").write_bytes(b"pack license")

        for item in packages:
            package_dir = payload / "NuGet" / "Packages" / item["id"].lower() / item["version"].lower()
            package_dir.mkdir(parents=True)
            (package_dir / f"{item['id']}.nuspec").write_text(
                f'''<?xml version="1.0"?><package><metadata><id>{item['id']}</id><version>{item['version']}</version>{item.get('license_xml', '')}</metadata></package>''',
                encoding="utf-8",
            )
            (package_dir / f"{item['id']}.{item['version']}.nupkg").write_bytes(b"nupkg")
            if item.get("license_file"):
                license_path = package_dir / item["license_file"]
                license_path.parent.mkdir(parents=True, exist_ok=True)
                license_path.write_bytes(b"package license file")

        inventory = {
            "schema_version": 1,
            "build_mode": mode,
            "sdk_version": "11.0.100",
            "packages": packages,
            "package_count": len(packages),
            "sdk_provided_packs": packs,
        }
        (payload / "NuGet").mkdir(exist_ok=True)
        (payload / "NuGet" / "PackageInventory.json").write_text(json.dumps(inventory), encoding="utf-8")
        manifest = {
            "module": "WinDev-DotNet",
            "build_id": "20261204-120000-123456",
            "build_status": "completed",
            "sdk": {
                "channel": "11.0", "version": "11.0.100",
                "archive_url": "https://example.test/dotnet-sdk.zip",
            },
            "project": {"repository": "https://github.com/example/project"},
            "nuget": {"build_mode": mode, "source": "https://api.nuget.org/v3/index.json"},
            "validation": {"status": "passed"},
        }
        manifest_path = payload / "Build-Manifest.json"
        manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
        return payload, manifest_path

    def test_minimal_discovers_sdk_and_shared_framework_but_no_nuget(self):
        with tempfile.TemporaryDirectory() as temp:
            payload, manifest = self._fixture(Path(temp), mode="minimal")
            records = discover(payload, manifest)
            types = [record.component_type for record in records]
            self.assertIn("dotnet-sdk", types)
            self.assertIn("dotnet-shared-framework", types)
            self.assertNotIn("nuget-package", types)

    def test_discovers_sdk_provided_packs_from_inventory_and_payload(self):
        with tempfile.TemporaryDirectory() as temp:
            payload, manifest = self._fixture(
                Path(temp), packs=[{"id": "Microsoft.NETCore.App.Ref", "version": "11.0.0"}]
            )
            records = discover(payload, manifest)
            pack = next(r for r in records if r.component_type == "dotnet-sdk-pack")
            self.assertEqual(pack.name, "Microsoft.NETCore.App.Ref (SDK-provided pack)")
            self.assertEqual(pack.version, "11.0.0")
            self.assertEqual(pack.license.files, ("packs/Microsoft.NETCore.App.Ref/11.0.0/LICENSE.txt",))

    def test_full_discovers_nuget_package_and_license_expression(self):
        with tempfile.TemporaryDirectory() as temp:
            payload, manifest = self._fixture(
                Path(temp), mode="full",
                packages=[{"id": "Example.Package", "version": "1.2.3", "license_xml": '<license type="expression">MIT</license>'}],
            )
            records = discover(payload, manifest)
            package = next(r for r in records if r.name == "Example.Package")
            self.assertEqual(package.license.expression, "MIT")
            self.assertEqual(package.license.status, "needs-review")
            self.assertEqual(package.source.type, "nuget-feed")

    def test_nuget_license_file_is_verified_against_package_root(self):
        with tempfile.TemporaryDirectory() as temp:
            payload, manifest = self._fixture(
                Path(temp), mode="full",
                packages=[{"id": "Example.Package", "version": "1.2.3", "license_xml": '<license type="file">LICENSE.txt</license>', "license_file": "LICENSE.txt"}],
            )
            records = discover(payload, manifest)
            package = next(r for r in records if r.name == "Example.Package")
            self.assertEqual(package.license.files, ("NuGet/Packages/example.package/1.2.3/LICENSE.txt",))

    def test_root_level_sdk_license_is_not_attributed_to_nuget_package(self):
        with tempfile.TemporaryDirectory() as temp:
            payload, manifest = self._fixture(
                Path(temp), mode="full",
                packages=[{"id": "Example.Package", "version": "1.2.3"}],
            )
            records = discover(payload, manifest)
            package = next(r for r in records if r.name == "Example.Package")
            self.assertNotIn("LICENSE.txt", package.license.files)

    def test_rejects_package_inventory_mode_mismatch(self):
        with tempfile.TemporaryDirectory() as temp:
            payload, manifest = self._fixture(Path(temp), mode="minimal")
            inv_path = payload / "NuGet" / "PackageInventory.json"
            inv = json.loads(inv_path.read_text(encoding="utf-8"))
            inv["build_mode"] = "full"
            inv_path.write_text(json.dumps(inv), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "build_mode does not match"):
                discover(payload, manifest)

    def test_rejects_sdk_version_mismatch(self):
        with tempfile.TemporaryDirectory() as temp:
            payload, manifest = self._fixture(Path(temp))
            inv_path = payload / "NuGet" / "PackageInventory.json"
            inv = json.loads(inv_path.read_text(encoding="utf-8"))
            inv["sdk_version"] = "10.0.100"
            inv_path.write_text(json.dumps(inv), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "sdk_version does not match"):
                discover(payload, manifest)

    def test_rejects_nuspec_identity_mismatch(self):
        with tempfile.TemporaryDirectory() as temp:
            payload, manifest = self._fixture(
                Path(temp), mode="full", packages=[{"id": "Example.Package", "version": "1.2.3"}]
            )
            nuspec = next((payload / "NuGet" / "Packages").rglob("*.nuspec"))
            nuspec.write_text('<package><metadata><id>Other.Package</id><version>1.2.3</version></metadata></package>', encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "nuspec id does not match"):
                discover(payload, manifest)

    def test_rejects_unsafe_declared_license_file_path(self):
        with tempfile.TemporaryDirectory() as temp:
            payload, manifest = self._fixture(
                Path(temp), mode="full",
                packages=[{"id": "Example.Package", "version": "1.2.3", "license_xml": '<license type="file">../LICENSE.txt</license>'}],
            )
            with self.assertRaisesRegex(ValueError, "unsafe NuGet license file path"):
                discover(payload, manifest)

    def test_rejects_missing_nuget_package_folder(self):
        with tempfile.TemporaryDirectory() as temp:
            payload, manifest = self._fixture(
                Path(temp), mode="full", packages=[{"id": "Missing.Package", "version": "1.0.0"}]
            )
            package_root = payload / "NuGet" / "Packages" / "missing.package" / "1.0.0"
            import shutil
            shutil.rmtree(package_root)
            with self.assertRaisesRegex(FileNotFoundError, "NuGet package folder is missing"):
                discover(payload, manifest)

    def test_rejects_manifest_for_another_module(self):
        with tempfile.TemporaryDirectory() as temp:
            payload, manifest = self._fixture(Path(temp))
            data = json.loads(manifest.read_text(encoding="utf-8"))
            data["module"] = "WinDev-Base"
            manifest.write_text(json.dumps(data), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "expected WinDev-DotNet"):
                discover(payload, manifest)

    def test_sdk_pack_and_same_identity_nuget_package_have_distinct_component_ids(self):
        with tempfile.TemporaryDirectory() as temp:
            payload, manifest = self._fixture(
                Path(temp), mode="full",
                packages=[{"id": "Microsoft.NETCore.App.Ref", "version": "11.0.0"}],
                packs=[{"id": "Microsoft.NETCore.App.Ref", "version": "11.0.0"}],
            )
            records = discover(payload, manifest)
            matching = [r for r in records if "Microsoft.NETCore.App.Ref" in r.name]
            self.assertEqual(len(matching), 2)
            self.assertEqual(len({r.component_id for r in matching}), 2)

    def test_rejects_nuget_folder_without_package_archive(self):
        with tempfile.TemporaryDirectory() as temp:
            payload, manifest = self._fixture(
                Path(temp), mode="full", packages=[{"id": "Example.Package", "version": "1.2.3"}]
            )
            package_archive = next((payload / "NuGet" / "Packages").rglob("*.nupkg"))
            package_archive.unlink()
            with self.assertRaisesRegex(ValueError, "expected exactly one .nupkg"):
                discover(payload, manifest)


if __name__ == "__main__":
    unittest.main()
