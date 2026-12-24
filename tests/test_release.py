import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from release_check import compare, scan


class Publication(unittest.TestCase):
    def test_merge_decisions(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "README.md").write_bytes(Path("README.md").read_bytes())
            (root / "CHANGELOG.md").write_bytes(b"old\r\n")
            (root / "verify.py").write_bytes(b"local")
            answers = [
                b"README.md\0CHANGELOG.md\0verify.py\0missing\0new\0",
                b"README.md\nCHANGELOG.md\nverify.py\nmissing",
                b"old\n",
                b"base",
            ]
            with patch("release_check.git", side_effect=answers):
                result = compare(root)
            self.assertEqual(
                result, {"same": 1, "base matches": 1, "manual merge": 1, "missing": 1, "new": 1}
            )

    def test_flags(self):
        self.assertTrue(scan("demo.step", b""))
        self.assertTrue(scan(".env.local", b""))
        self.assertTrue(scan("fixture.py", b"ghp_" + b"X" * 35))
        self.assertFalse(scan(".env.example", b"API_KEY="))
        self.assertFalse(scan("fixture.py", b"value_mm=88.33"))
