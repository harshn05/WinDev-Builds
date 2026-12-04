from __future__ import annotations

import hashlib
import json
import logging
import sys
import tempfile
import unittest
from pathlib import Path

BUILD_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = Path(__file__).resolve().parents[4]
if str(BUILD_DIR) not in sys.path:
    sys.path.insert(0, str(BUILD_DIR))

from windev_dotnet.cli import _write_third_party_notices


class ThirdPartyNoticesIntegrationTests(unittest.TestCase):
    def _candidate(self, root: Path, *, mode: str):
        payload = root / "WinDev-DotNet"
        (payload / "sdk" / "11.0.100").mkdir(parents=True)
        (payload / "host" / "fxr" / "11.0.0").mkdir(parents=True)
        (payload / "shared" / "Microsoft.NETCore.App" / "11.0.0").mkdir(parents=True)
        (payload / "packs" / "Microsoft.NETCore.App.Ref" / "11.0.0").mkdir(parents=True)
        (payload / "dotnet.exe").write_bytes(b"dotnet executable")

        legal_sources: dict[str, bytes] = {
            "LICENSE.txt": b"SDK license\r\n\x00",
            "NOTICE.txt": b"SDK notice\r\n",
            "sdk/11.0.100/LICENSE.txt": b"SDK component license\n",
            "shared/Microsoft.NETCore.App/11.0.0/LICENSE.txt": b"Shared framework license\n",
            "packs/Microsoft.NETCore.App.Ref/11.0.0/LICENSE.txt": b"SDK pack license\n",
        }
        for relative, content in legal_sources.items():
            target = payload / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(content)
        (payload / "ThirdPartyNotices.txt").write_bytes(b"Official SDK third-party notices\r\n")

        packages = []
        if mode == "full":
            package_id, version = "Example.Package", "1.2.3"
            package_root = payload / "NuGet" / "Packages" / package_id.lower() / version
            package_root.mkdir(parents=True)
            (package_root / f"{package_id}.nuspec").write_text(
                f'<package><metadata><id>{package_id}</id><version>{version}</version>'
                '<license type="file">LICENSE.txt</license></metadata></package>',
                encoding="utf-8",
            )
            (package_root / f"{package_id}.{version}.nupkg").write_bytes(b"nupkg bytes")
            package_license = b"NuGet package license\r\n\x00"
            (package_root / "LICENSE.txt").write_bytes(package_license)
            legal_sources[f"NuGet/Packages/{package_id.lower()}/{version}/LICENSE.txt"] = package_license
            packages.append({"id": package_id, "version": version})

        inventory = {
            "schema_version": 1,
            "build_mode": mode,
            "sdk_version": "11.0.100",
            "packages": packages,
            "package_count": len(packages),
            "sdk_provided_packs": [{"id": "Microsoft.NETCore.App.Ref", "version": "11.0.0"}],
        }
        (payload / "NuGet").mkdir(exist_ok=True)
        (payload / "NuGet" / "PackageInventory.json").write_text(json.dumps(inventory), encoding="utf-8")

        manifest = {
            "schema_version": 1,
            "module": "WinDev-DotNet",
            "build_id": "test-build-20261205",
            "build_status": "completed",
            "sdk": {
                "channel": "11.0", "version": "11.0.100",
                "archive_url": "https://example.invalid/dotnet-sdk.zip",
            },
            "project": {"repository": "https://github.com/example/project"},
            "nuget": {"build_mode": mode, "source": "https://api.nuget.org/v3/index.json"},
            "validation": {"status": "passed"},
        }
        manifest_path = payload / "Build-Manifest.json"
        manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
        return payload, manifest_path, legal_sources

    def _generate(self, payload: Path, manifest_path: Path, *, repo_root: Path | None = None):
        messages = []
        _write_third_party_notices(
            repo_root=repo_root or REPO_ROOT,
            candidate_dotnet=payload,
            build_id="test-build-20261205",
            manifest_path=manifest_path,
            logger=messages.append,
        )
        return messages

    def test_minimal_and_full_generate_inventory_and_preserve_legal_bytes(self):
        for mode, expected_components in (("minimal", 3), ("full", 4)):
            with self.subTest(mode=mode), tempfile.TemporaryDirectory() as temporary:
                payload, manifest, legal_sources = self._candidate(Path(temporary), mode=mode)
                original_hashes = {
                    relative: hashlib.sha256(content).hexdigest()
                    for relative, content in legal_sources.items()
                }

                messages = self._generate(payload, manifest)

                output = payload / "ThirdPartyNotices"
                inventory = json.loads((output / "component-inventory.json").read_text(encoding="utf-8"))
                self.assertEqual(inventory["module"], "WinDev-DotNet")
                self.assertEqual(inventory["build_id"], "test-build-20261205")
                self.assertEqual(inventory["build_mode"], mode)
                self.assertEqual(len(inventory["components"]), expected_components)
                self.assertTrue((output / "THIRD-PARTY-NOTICES.md").is_file())
                self.assertTrue(any("component(s)" in message for message in messages))

                component_types = {item["component_type"] for item in inventory["components"]}
                self.assertIn("dotnet-sdk", component_types)
                self.assertIn("dotnet-shared-framework", component_types)
                self.assertIn("dotnet-sdk-pack", component_types)
                if mode == "full":
                    self.assertIn("nuget-package", component_types)

                collected = [
                    path for category in ("licenses", "notices", "copyrights", "attributions", "patents")
                    for path in (output / category).rglob("*") if path.is_file()
                ]
                collected_bytes = [path.read_bytes() for path in collected]
                for relative, original in legal_sources.items():
                    self.assertIn(original, collected_bytes, relative)
                    source = payload / relative
                    self.assertEqual(source.read_bytes(), original)
                    self.assertEqual(hashlib.sha256(source.read_bytes()).hexdigest(), original_hashes[relative])

    def test_missing_foundation_fails_before_creating_output(self):
        with tempfile.TemporaryDirectory() as temporary:
            payload, manifest, _legal = self._candidate(Path(temporary), mode="minimal")
            with self.assertRaisesRegex(FileNotFoundError, "ThirdPartyNotices foundation"):
                self._generate(payload, manifest, repo_root=Path(temporary) / "missing-repository")
            self.assertFalse((payload / "ThirdPartyNotices").exists())


if __name__ == "__main__":
    unittest.main()
