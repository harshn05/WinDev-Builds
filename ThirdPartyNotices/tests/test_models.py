from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from engine.models import (  # noqa: E402
    ComponentInventory,
    ComponentRecord,
    Discovery,
    License,
    Source,
    make_component_id,
    normalize_relative_path,
)


class ComponentModelTests(unittest.TestCase):
    def make_component(self, **overrides):
        values = {
            "name": "Example Tool",
            "version": "1.2.3",
            "component_type": "application",
            "module": "WinDev-Base",
            "source": Source("github", "https://example.com/project"),
            "discovery": Discovery("staged-payload", "verified", ("Tools/Example/app.exe",)),
            "license": License("needs-review", None, ("ThirdPartyNotices/licenses/example/LICENSE",)),
            "notices": (),
            "review_required": True,
        }
        values.update(overrides)
        return ComponentRecord.create(**values)

    def test_component_id_is_stable_and_version_sensitive(self):
        first = make_component_id("WinDev-Base", "Example Tool", "1.2.3")
        same = make_component_id("windev-base", "example tool", "1.2.3")
        changed = make_component_id("WinDev-Base", "Example Tool", "1.2.4")
        self.assertEqual(first, same)
        self.assertNotEqual(first, changed)

    def test_relative_paths_are_normalized(self):
        self.assertEqual("Tools/Example/app.exe", normalize_relative_path(r"Tools\Example\app.exe"))
        for unsafe in ("/absolute/file", "C:/absolute/file", "../escape", "a/../b", "a//b", "a/./b"):
            with self.subTest(path=unsafe), self.assertRaises(ValueError):
                normalize_relative_path(unsafe)

    def test_inventory_serializes_expected_contract(self):
        component = self.make_component()
        inventory = ComponentInventory(
            module="WinDev-Base",
            build_id="20261203-205405-792824",
            build_mode="minimal",
            generated_at_utc="2026-12-03T20:55:00Z",
            components=(component,),
        )
        payload = json.loads(inventory.to_json())
        self.assertEqual(1, payload["schema_version"])
        self.assertEqual("WinDev-Base", payload["module"])
        self.assertEqual(component.component_id, payload["components"][0]["component_id"])
        self.assertEqual("needs-review", payload["components"][0]["license"]["status"])

    def test_inventory_rejects_duplicate_component_ids(self):
        component = self.make_component()
        with self.assertRaisesRegex(ValueError, "unique"):
            ComponentInventory(
                module="WinDev-Base", build_id="b1", build_mode="minimal",
                generated_at_utc="2026-12-03T20:55:00Z",
                components=(component, component),
            )

    def test_inventory_rejects_component_from_another_module(self):
        component = self.make_component()
        with self.assertRaisesRegex(ValueError, "match inventory.module"):
            ComponentInventory(
                module="WinDev-MSYS2", build_id="b1", build_mode="minimal",
                generated_at_utc="2026-12-03T20:55:00Z",
                components=(component,),
            )

    def test_unknown_license_is_not_inferred(self):
        component = self.make_component(license=License())
        self.assertEqual("unknown", component.license.status)
        self.assertIsNone(component.license.expression)

    def test_invalid_confidence_and_license_status_are_rejected(self):
        with self.assertRaises(ValueError):
            Discovery("staged-payload", "certain")
        with self.assertRaises(ValueError):
            License("assumed", "MIT", ())


if __name__ == "__main__":
    unittest.main()
