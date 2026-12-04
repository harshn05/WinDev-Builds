from pathlib import Path
import json
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from engine.models import ComponentInventory, ComponentRecord, Discovery, License, Source
from engine.report import (
    render_inventory_markdown,
    validate_inventory_schema,
    write_inventory_reports,
)


class ReportGenerationTests(unittest.TestCase):
    def component(self, name="Example [Tool] | `x`", version="1.2", **kwargs):
        values = dict(
            name=name,
            version=version,
            component_type="package",
            module="WinDev-Base",
            source=Source("url", "https://example.com/project"),
            discovery=Discovery("staged-manifest", "verified", ("Packages/Example",)),
            license=License("needs-review", "MIT OR Apache-2.0", ("Packages/Example/LICENSE",)),
            notices=("Packages/Example/NOTICE",),
            review_required=True,
        )
        values.update(kwargs)
        return ComponentRecord.create(**values)

    def inventory(self, components=()):
        return ComponentInventory(
            module="WinDev-Base",
            build_id="build-001",
            build_mode="minimal",
            generated_at_utc="2026-12-04T12:00:00Z",
            components=tuple(components),
        )

    def test_schema_validation_accepts_inventory(self):
        validate_inventory_schema(self.inventory((self.component(),)))

    def test_schema_validation_has_standard_library_fallback(self):
        with patch.dict(sys.modules, {"jsonschema": None}):
            validate_inventory_schema(self.inventory((self.component(),)))

    def test_empty_inventory_is_rendered(self):
        report = render_inventory_markdown(self.inventory())
        self.assertIn("Component count:** 0", report)
        self.assertIn("No components were recorded", report)

    def test_unknown_license_and_review_state_are_explicit(self):
        component = self.component(
            license=License(),
            discovery=Discovery("payload-scan", "probable", ()),
        )
        report = render_inventory_markdown(self.inventory((component,)))
        self.assertIn("License status:** unknown", report)
        self.assertIn("Components with unknown license status:** 1", report)
        self.assertIn("Unknown license information", report)
        self.assertIn("Discovery confidence:** probable", report)

    def test_markdown_sensitive_metadata_is_escaped(self):
        report = render_inventory_markdown(self.inventory((self.component(),)))
        self.assertIn(r"Example \[Tool\] \| \`x\`", report)
        self.assertNotIn("Example [Tool] | `x`", report)

    def test_collected_legal_file_paths_are_reported(self):
        record = {
            "source_path": "Packages/Example/LICENSE",
            "kind": "license",
            "sha256": "a" * 64,
            "collected_path": "licenses/" + "a" * 64 + "/LICENSE",
        }
        report = render_inventory_markdown(self.inventory((self.component(),)), [record])
        self.assertIn("Packages/Example/LICENSE", report)
        self.assertIn("licenses/" + "a" * 64 + "/LICENSE", report)

    def test_reports_are_written_and_json_order_is_canonical(self):
        later = self.component(name="Zulu")
        earlier = self.component(name="Alpha")
        with tempfile.TemporaryDirectory() as temp:
            json_path, md_path = write_inventory_reports(
                self.inventory((later, earlier)), Path(temp)
            )
            data = json.loads(json_path.read_text(encoding="utf-8"))
            self.assertEqual([item["name"] for item in data["components"]], ["Alpha", "Zulu"])
            self.assertTrue(md_path.is_file())
            first = (json_path.read_bytes(), md_path.read_bytes())
            write_inventory_reports(self.inventory((later, earlier)), Path(temp))
            self.assertEqual(first, (json_path.read_bytes(), md_path.read_bytes()))

    def test_invalid_inventory_is_not_written(self):
        bad = self.inventory()
        object.__setattr__(bad, "build_mode", "")
        with tempfile.TemporaryDirectory() as temp:
            with self.assertRaises(Exception):
                write_inventory_reports(bad, Path(temp))
            self.assertFalse((Path(temp) / "component-inventory.json").exists())


if __name__ == "__main__":
    unittest.main()
