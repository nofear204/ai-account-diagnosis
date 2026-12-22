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


if __name__ == "__main__":
    unittest.main()
