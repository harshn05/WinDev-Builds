from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from windev_msys2.config import load_config
from windev_msys2.integration import install_profile_loader


BUILD = Path(__file__).resolve().parents[1]


class BuilderTests(unittest.TestCase):
    def test_smoke_test_inventory_is_deliberately_small(self):
        config = load_config(BUILD / "config" / "packages.toml")
        self.assertEqual(
            config["packages"],
            ["axel", "mingw-w64-ucrt-x86_64-ntldd"],
        )

    def test_profile_loader_is_idempotent(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "etc").mkdir()
            profile = root / "etc" / "profile"
            profile.write_text("# stock profile\n", encoding="utf-8")
            self.assertTrue(install_profile_loader(root))
            self.assertFalse(install_profile_loader(root))
            content = profile.read_text(encoding="utf-8")
            self.assertEqual(content.count("WinDev - Load MSYS2 Custom Profile"), 1)
            self.assertIn("_Toolchains/msys2-profile.sh", content)


if __name__ == "__main__":
    unittest.main()
