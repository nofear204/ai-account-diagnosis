from __future__ import annotations

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from browser_collect import browser_path  # noqa: E402


class BrowserAndCliTests(unittest.TestCase):
    def test_browser_aliases_and_explicit_path(self) -> None:
        edge = Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe")
        alternate_edge = Path(r"C:\Program Files\Microsoft\Edge\Application\msedge.exe")
        if edge.exists() or alternate_edge.exists():
            resolved = browser_path("edge")
            self.assertEqual(resolved.name.lower(), "msedge.exe")
            self.assertTrue(resolved.is_file())

        with tempfile.TemporaryDirectory() as temp:
            executable = Path(temp) / "custom-browser.exe"
            executable.write_bytes(b"")
            self.assertEqual(browser_path(executable), executable.resolve())

        with self.assertRaises(FileNotFoundError):
            browser_path("definitely-not-a-browser")

    def test_cli_help_documents_retention_and_browser_alias(self) -> None:
        result = subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "run_douyin_flow.py"), "--help"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=True,
        )
        self.assertIn("default: 45", result.stdout)
        self.assertIn("alias: edge / chrome", result.stdout)


if __name__ == "__main__":
    unittest.main()
