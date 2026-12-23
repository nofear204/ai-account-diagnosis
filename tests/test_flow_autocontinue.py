from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def snapshot(role: str, text: str) -> dict:
    return {
        "kind": "owner_authorized_visible_page_snapshot",
        "collected_at": "2026-12-23T14:40:00+08:00",
        "platform": "douyin",
        "url": "https://creator.douyin.com/creator-micro/data-center/operation",
        "challenge_marker_found": False,
        "visible_text": text,
        "tables": [],
        "charts": [],
        "handling": {"page_role": role},
    }


class FlowAutoContinueTests(unittest.TestCase):
    def test_missing_daily_export_does_not_pause_for_upload(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp) / "run"
            raw = output / "raw"
            raw.mkdir(parents=True)
            home = snapshot(
                "creator_home",
                "作品发布\n测试账号\n抖音号：test_handle\n简介\n关注\n10\n获赞\n20\n"
                "账号总览\n播放量\n0\n较前7日+0\n主页访问量\n0\n较前7日+0\n"
                "净增粉丝\n0\n较前7日+0",
            )
            overview = snapshot(
                "data_overview",
                "数据总览\n统计周期：2026-12-16 至 2026-12-22\n"
                "播放量 0\n低于100%同类作者\n互动率 0.0%\n低于100%同类作者\n"
                "完播率 0.0%\n低于100%同类作者\n作品数 0\n低于100%同类作者\n"
                "总粉丝量\n10\n粉丝净增\n0\n吸粉量\n0\n脱粉量\n0\n"
                "投稿量\n0\n总播放量\n0\n总点赞量\n0\n总分享量\n0\n总评论量\n0",
            )
            (raw / "home.json").write_text(
                json.dumps(home, ensure_ascii=False),
                encoding="utf-8",
            )
            (raw / "overview.json").write_text(
                json.dumps(overview, ensure_ascii=False),
                encoding="utf-8",
            )
            child_env = os.environ.copy()
            child_env["PYTHONUTF8"] = "1"
            child_env["PYTHONIOENCODING"] = "utf-8"
            completed = subprocess.run(
                [
                    sys.executable,
                    str(ROOT / "scripts" / "run_douyin_flow.py"),
                    "--reuse-raw",
                    "--output-dir",
                    str(output),
                    "--serve-after-complete",
                    "1",
                    "--no-setup-page",
                    "--no-auto-narrative",
                    "--port",
                    "0",
                ],
                check=False,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=30,
                env=child_env,
            )
            self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)
            status = json.loads((output / "status.json").read_text(encoding="utf-8"))
            self.assertEqual(status["state"], "complete")
            self.assertEqual(status["progress"], 100)
            self.assertTrue((output / "report" / "index.html").is_file())
            self.assertIn(
                "automatic 30-day export unavailable; continuing with captured data",
                completed.stdout,
            )
            self.assertNotIn("waiting for page upload", completed.stdout)


if __name__ == "__main__":
    unittest.main()
