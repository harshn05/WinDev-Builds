from __future__ import annotations

import unittest
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

BUILD_DIR = Path(__file__).resolve().parents[1]
if str(BUILD_DIR) not in sys.path:
    sys.path.insert(0, str(BUILD_DIR))

from windev_python.cli import _discover


class DiscoveryModeTests(unittest.TestCase):
    def setUp(self):
        self.config = {
            "msys2": {
                "package_name": "mingw-w64-ucrt-x86_64-python",
                "package_url": "https://packages.msys2.org/packages/mingw-w64-ucrt-x86_64-python",
            },
            "discovery": {
                "api_url": "https://api.github.com/example",
                "checksum_inventory_url": "https://example.invalid/checksums",
            },
        }
        self.package = SimpleNamespace(
            name="mingw-w64-ucrt-x86_64-python",
            package_version="3.14.10-4",
            python_version=(3, 14, 10),
        )

    def test_minimal_selects_dot(self):
        with patch("windev_python.cli.discover_python_package", return_value=self.package), \
             patch("windev_python.cli.discover_latest", return_value="release") as discover:
            package, release = _discover(self.config, "minimal")
        self.assertIs(package, self.package)
        self.assertEqual(release, "release")
        self.assertEqual(discover.call_args.args[1:3], ((3, 14, 10), "dot"))

    def test_full_selects_slim(self):
        with patch("windev_python.cli.discover_python_package", return_value=self.package), \
             patch("windev_python.cli.discover_latest", return_value="release") as discover:
            _discover(self.config, "full")
        self.assertEqual(discover.call_args.args[1:3], ((3, 14, 10), "slim"))


if __name__ == "__main__":
    unittest.main()
