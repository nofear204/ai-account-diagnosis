from __future__ import annotations

import copy
import json
import sys
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from diagnose import action_copy, build_report  # noqa: E402


class ActionPlanTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.demo = json.loads((ROOT / "assets" / "demo" / "account.json").read_text(encoding="utf-8"))

    def test_complete_demo_keeps_consultation_plan(self) -> None:
        report = build_report(copy.deepcopy(self.demo))
        self.assertEqual(report["actions"]["headline"], "7 天把流量接成咨询")
        self.assertTrue(any("有效咨询" in day["task"] for day in report["actions"]["days"]))

    def test_missing_conversion_uses_evidence_experiment_plan(self) -> None:
        partial = copy.deepcopy(self.demo)
        partial["metrics"]["qualified_leads"] = {}
        partial["metrics"]["lead_conversion_rate"] = {}
        partial["actions"]["offer_keyword"] = "咨询"
        partial["actions"].pop("target_leads", None)
        report = build_report(partial)

        conversion = next(item for item in report["dimensions"] if item["id"] == "conversion")
        self.assertIsNotNone(conversion["score"])
        self.assertEqual(conversion["score_method"], "heuristic_proxy")
        self.assertIn("不代表真实转化率", conversion["summary"])
        self.assertEqual(report["actions"]["headline"], "7 天做一轮有证据的改进实验")
        self.assertNotIn("conversion", [move["dimension"] for move in report["actions"]["priority_moves"]])
        all_tasks = " ".join(day["task"] for day in report["actions"]["days"])
        self.assertNotIn("评论「咨询」作为入口", all_tasks)
        self.assertNotIn("看咨询不看热闹", " ".join(day["title"] for day in report["actions"]["days"]))
        self.assertIn("待验证假设", report["actions"]["days"][-1]["task"])

    def test_conversion_without_target_is_labeled_as_hypothesis(self) -> None:
        data = copy.deepcopy(self.demo)
        data["metrics"]["qualified_leads"] = {}
        data["actions"].pop("target_leads", None)
        dim = {
            "id": "conversion",
            "score": 58,
            "components": [
                {
                    "name": "咨询转化率",
                    "score": 56,
                    "display": "14.0%",
                    "reference": "参考 20.0%",
                }
            ],
        }
        move = action_copy("conversion", data, dim)
        self.assertIn("待验证假设", move["change"])
        self.assertNotIn("统一使用", move["change"])

    def test_high_growth_without_offer_does_not_invent_service(self) -> None:
        data = copy.deepcopy(self.demo)
        data["account"]["offer"] = ""
        data["metrics"]["qualified_leads"] = {}
        data["metrics"]["lead_conversion_rate"] = {}
        dim = {
            "id": "growth",
            "score": 98,
            "components": [
                {
                    "name": "粉丝增长率",
                    "score": 98,
                    "display": "34.4%",
                    "reference": "后台显示：高于 98% 同类作者",
                }
            ],
        }
        move = action_copy("growth", data, dim)
        self.assertNotIn("核心服务", move["change"])
        self.assertNotIn("有效咨询", move["check"])
        self.assertIn("真实要承接的服务", move["change"])


if __name__ == "__main__":
    unittest.main()
