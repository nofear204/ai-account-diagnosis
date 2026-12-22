from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from run_douyin_flow import run  # noqa: E402


class FlowErrorStatusTests(unittest.TestCase):
    def test_parser_failure_preserves_stage_progress_and_real_error(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            status_file = root / "status.json"
            status_file.write_text(
                json.dumps(
                    {
                        "state": "scanning",
                        "progress": 71,
                        "phase": "正在建立统一数据口径",
                        "step": 1,
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            script = root / "normalize_douyin.py"
            script.write_text(
                "import sys\n"
                "print('ValueError: required field not found: 播放量', file=sys.stderr)\n"
                "sys.exit(7)\n",
                encoding="utf-8",
            )
            with self.assertRaises(SystemExit) as caught:
                run([sys.executable, str(script)], status_file, error_grace_seconds=0)
            self.assertEqual(caught.exception.code, 7)
            status = json.loads(status_file.read_text(encoding="utf-8"))
            self.assertEqual(status["state"], "error")
            self.assertEqual(status["progress"], 71)
            self.assertEqual(status["phase"], "数据标准化失败")
            self.assertIn("ValueError: required field not found: 播放量", status["detail"])
            self.assertEqual(status["error_stage"], "数据标准化")
            self.assertEqual(status["exit_code"], 7)
            self.assertEqual(Path(status["run_dir"]), root.resolve())


if __name__ == "__main__":
    unittest.main()
