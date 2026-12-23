from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


class ReportBundleTests(unittest.TestCase):
    def test_render_includes_particle_and_planet_pages(self) -> None:
        child_env = os.environ.copy()
        child_env["PYTHONUTF8"] = "1"
        child_env["PYTHONIOENCODING"] = "utf-8"
        with tempfile.TemporaryDirectory() as temp:
            diagnosis = Path(temp) / "diagnosis.json"
            report_dir = Path(temp) / "report"
            subprocess.run(
                [
                    sys.executable,
                    str(ROOT / "scripts" / "diagnose.py"),
                    str(ROOT / "assets" / "demo" / "account.json"),
                    "--output",
                    str(diagnosis),
                ],
                check=True,
                capture_output=True,
                text=True,
                encoding="utf-8",
                env=child_env,
            )
            subprocess.run(
                [
                    sys.executable,
                    str(ROOT / "scripts" / "render_report.py"),
                    str(diagnosis),
                    "--output",
                    str(report_dir),
                ],
                check=True,
                capture_output=True,
                text=True,
                encoding="utf-8",
                env=child_env,
            )

            self.assertTrue((report_dir / "index.html").is_file())
            self.assertTrue((report_dir / "particle-stage.html").is_file())
            self.assertTrue((report_dir / "galaxy-demo.html").is_file())
            self.assertTrue((report_dir / "report.json").is_file())
            self.assertTrue((report_dir / "report-data.js").is_file())
            report_html = (report_dir / "index.html").read_text(encoding="utf-8")
            galaxy_html = (report_dir / "galaxy-demo.html").read_text(encoding="utf-8")
            self.assertIn('id="backToGalaxyButton" href="galaxy-demo.html"', report_html)
            self.assertIn(
                'id="replayIntroButton" href="particle-stage.html?next=galaxy-demo.html"',
                report_html,
            )
            self.assertIn("重播开场", report_html)
            self.assertNotIn("重播扫描", report_html)
            self.assertIn('href="particle-stage.html"', galaxy_html)
            self.assertIn('href="index.html?reveal=1"', galaxy_html)
            self.assertRegex(report_html, r'app\.js\?v=[0-9a-f]{12}"')
            self.assertRegex(report_html, r'report-data\.js\?v=[0-9a-f]{12}"')
            particle_html = (report_dir / "particle-stage.html").read_text(encoding="utf-8")
            self.assertRegex(particle_html, r'report-data\.js\?v=[0-9a-f]{12}"')


if __name__ == "__main__":
    unittest.main()
