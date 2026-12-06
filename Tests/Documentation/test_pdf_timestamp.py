from __future__ import annotations

import importlib.util
import unittest
from datetime import datetime, timezone, timedelta
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[2] / "tools" / "docs" / "generate_pdf_timestamp.py"
SPEC = importlib.util.spec_from_file_location("generate_pdf_timestamp", SCRIPT)
module = importlib.util.module_from_spec(SPEC)
assert SPEC.loader is not None
SPEC.loader.exec_module(module)


class PdfTimestampTests(unittest.TestCase):
    def test_generates_timestamp_in_ist(self):
        utc = timezone.utc
        fixed = datetime(2026, 12, 6, 15, 15, tzinfo=utc)
        css = module.generate_timestamp_css(fixed)
        self.assertIn('content: "Build: 06 December 2026, 20:45 IST";', css)

    def test_naive_datetime_is_treated_as_ist(self):
        fixed = datetime(2026, 12, 6, 20, 45)
        css = module.generate_timestamp_css(fixed)
        self.assertIn('content: "Build: 06 December 2026, 20:45 IST";', css)


if __name__ == "__main__":
    unittest.main()
