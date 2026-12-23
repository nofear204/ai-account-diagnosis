from __future__ import annotations

import sys
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from diagnose import build_report  # noqa: E402
from collect_douyin_pair import (  # noqa: E402
    _home_ready,
    _overview_ready,
    _select_work_indexes,
    is_logged_in,
)
from normalize_douyin import (  # noqa: E402
    build_account,
    extract_audience_threshold,
    optional_count_after,
    peer_metric,
)


def snapshot(role: str, text: str, **extra) -> dict:
    handling = {"page_role": role}
    handling.update({key: value for key, value in extra.items() if key in {"scope"}})
    return {
        "kind": "owner_authorized_visible_page_snapshot",
        "collected_at": "2026-12-19T19:00:00+08:00",
        "platform": "douyin",
        "url": "https://creator.douyin.com/creator-micro/data-center/operation",
        "challenge_marker_found": False,
        "visible_text": text,
        "tables": [],
        "charts": [],
        "handling": handling,
        **extra,
    }


class FullVisibilityTests(unittest.TestCase):
    def test_peer_metrics_accept_wan_and_optional_audience_threshold(self) -> None:
        value, percentile, note = peer_metric(
            "播放量 1.97万\n优秀\n超过94%同类作者",
            "播放量",
        )
        self.assertEqual(value, 19700)
        self.assertEqual(percentile, 94)
        self.assertIn("94%", note)
        self.assertEqual(
            peer_metric("播放量 2660\n较好\n超过60%同类作者", "播放量")[0],
            2660,
        )
        percent, percent_rank, _ = peer_metric(
            "互动率 0.8%\n低于66%同类作者",
            "互动率",
        )
        self.assertAlmostEqual(percent, 0.8)
        self.assertEqual(percent_rank, 34)
        self.assertEqual(
            extract_audience_threshold("", "粉丝量未达到1000，暂无热词分析"),
            1000,
        )
        self.assertIsNone(peer_metric("互动率未显示", "互动率")[0])

    def test_missing_follower_delta_uses_home_metric_or_stays_missing(self) -> None:
        self.assertIsNone(optional_count_after("粉丝净增\n--\n吸粉量\n0", "粉丝净增"))
        self.assertEqual(optional_count_after("粉丝净增\n-2\n吸粉量\n0", "粉丝净增"), -2)

        overview = dict(self.overview)
        overview["visible_text"] = (
            self.overview["visible_text"]
            .replace("粉丝净增 4\n超过60%同类作者\n", "")
            .replace("总粉丝量\n100\n粉丝净增\n4\n", "总粉丝量\n100\n粉丝净增\n--\n")
        )
        from_home = build_account(
            self.home,
            overview,
            "PARTIAL-HOME-001",
            "职场技能",
            "获得咨询",
            "咨询",
            "课程",
            sections=self.sections,
        )
        self.assertIn("start", from_home["metrics"]["followers"])
        self.assertEqual(from_home["metrics"]["followers"]["start"], 96)
        self.assertIn("创作者首页同期", from_home["data_quality"]["detail"])

        home = dict(self.home)
        home["visible_text"] = home["visible_text"].replace(
            "净增粉丝\n4\n较前7日+1",
            "净增粉丝\n--\n较前7日+1",
        )
        without_growth = build_account(
            home,
            overview,
            "PARTIAL-NONE-001",
            "职场技能",
            "获得咨询",
            "咨询",
            "课程",
            sections=self.sections,
        )
        self.assertNotIn("start", without_growth["metrics"]["followers"])
        self.assertIsNone(without_growth["metrics"]["homepage_follow_rate"]["value"])
        self.assertIn("保留为缺失", without_growth["data_quality"]["detail"])
        report = build_report(without_growth)
        growth = next(item for item in report["dimensions"] if item["id"] == "growth")
        content = next(item for item in report["dimensions"] if item["id"] == "content")
        self.assertIsNone(growth["score"])
        self.assertIsNotNone(content["score"])

    def test_new_dashboard_wording_normalizes_without_failing(self) -> None:
        overview = dict(self.overview)
        overview["visible_text"] = (
            self.overview["visible_text"]
            .replace("播放量 100\n超过80%同类作者", "播放量 1.97万\n优秀\n超过94%同类作者")
            .replace("互动率 2.0%\n超过60%同类作者", "互动率 0.8%\n低于66%同类作者")
            .replace("粉丝数达到300可查看粉丝画像", "粉丝量未达到1000，暂无热词分析")
        )
        account = build_account(
            self.home,
            overview,
            "COMPAT-001",
            "职场技能",
            "获得咨询",
            "咨询",
            "课程",
            sections=[],
        )
        self.assertEqual(account["metrics"]["views"]["peer_percentile"], 94)
        self.assertAlmostEqual(account["metrics"]["engagement_rate"]["value"], 0.008)
        self.assertTrue(account["capture_summary"]["fan_portrait_gated"])
        self.assertIn("1000", account["data_quality"]["detail"])

    def test_login_and_empty_dashboard_readiness_do_not_depend_on_sidebar_wording(self) -> None:
        home = {
            "visible_text": "账号总览\n统计周期\n近7日暂无作品\n播放量 0",
            "controls": [],
            "charts": [],
        }
        self.assertTrue(is_logged_in("https://creator.douyin.com/creator-micro/home", home))
        self.assertTrue(_home_ready("https://creator.douyin.com/creator-micro/home", home))
        overview = {
            "visible_text": "数据总览\n统计周期：2026-12-01 至 2026-12-07\n总粉丝量\n0\n平均播放时长\n0s",
            "controls": [],
            "charts": [],
        }
        self.assertTrue(
            _overview_ready(
                "https://creator.douyin.com/creator-micro/data-center/operation",
                overview,
            )
        )

    def test_top_six_work_selection_prefers_most_played(self) -> None:
        cards = [
            {"index": 0, "views": 100},
            {"index": 1, "views": None},
            {"index": 2, "views": 500},
            {"index": 3, "views": 200},
            {"index": 4, "views": 50},
            {"index": 5, "views": 300},
            {"index": 6, "views": 400},
            {"index": 7, "views": 700},
        ]
        self.assertEqual(_select_work_indexes(cards, 6, "top"), [7, 2, 6, 5, 3, 0])
        self.assertEqual(_select_work_indexes(cards, 6, "recent"), [0, 1, 2, 3, 4, 5])

    def setUp(self) -> None:
        self.home = snapshot(
            "creator_home",
            "作品发布\nAI工坊\n0\n测试账号\n抖音号：test_handle\n这是账号简介\n关注\n1\n"
            "获赞\n123\n账号总览\n播放量\n50\n较前7日+10\n主页访问量\n20\n较前7日+5\n"
            "净增粉丝\n4\n较前7日+1",
        )
        self.overview = snapshot(
            "data_overview",
            "数据总览\n统计周期：2026-12-01 至 2026-12-07\n播放量 100\n超过80%同类作者\n"
            "互动率 2.0%\n超过60%同类作者\n完播率 10.0%\n低于90%同类作者\n作品数 3\n超过70%同类作者\n"
            "粉丝净增 4\n超过60%同类作者\n总粉丝量\n100\n粉丝净增\n4\n吸粉量\n5\n脱粉量\n1\n"
            "回访粉丝量\n8\n投稿量\n3\n总播放量\n100\n总点赞量\n5\n总分享量\n2\n总评论量\n3\n"
            "5秒完播率\n25%\n2秒跳出率\n50%\n封面点击率\n10%\n平均播放时长\n8.5s\n"
            "粉丝画像\n粉丝数达到300可查看粉丝画像\n作品数据\n5秒完播率\n25%\n平均播放时长\n8.5s",
        )
        self.sections = [
            snapshot(
                "account_30d",
                "总粉丝量\n100\n粉丝净增\n4\n吸粉量\n12\n脱粉量\n3\n回访粉丝量\n20\n"
                "投稿量\n12\n总播放量\n800\n总点赞量\n30\n总分享量\n8\n总评论量\n12",
                scope="account",
                trigger="近30天",
            ),
            snapshot(
                "work_detail_overview",
                "内容管理\n2026年12月04日 23:09\n总览\n流量\n播放量\n200\n点赞量\n10\n评论量\n2\n"
                "分享量\n1\n收藏量\n0\n弹幕量\n0\n封面点击率\n20.00\n%\n平均播放占比\n15.00\n%\n"
                "粉丝\n涨粉量\n2\n脱粉量\n0\n粉丝播放占比\n12.00\n%",
                scope="work",
                work_id="work-a",
                work_title="作品甲",
                trigger="总览",
            ),
            snapshot(
                "work_detail_traffic",
                "内容吸引力\n封面点击率\n20.00\n%\n平均播放时长\n9.5\n秒\n完播率\n12.00\n%\n"
                "2s跳出率\n45.00\n%\n平均播放占比\n15.00\n%\n5s完播率\n35.00\n%\n"
                "观众参与度\n点赞率\n5.00\n%\n评论率\n1.00\n%\n分享率\n0.50\n%\n收藏率\n0.00\n%\n"
                "流量来源\n抖音 App\t来源占比\t对比7日\n\n推荐页\n\t\n60%\n\t+1%\n\n"
                "个人主页\n\t\n10%\n\t+0%\n\n搜索\n\t\n20%\n\t+2%\n\n朋友页\n\t\n10%\n\t+0%\n\n"
                "搜索关键词\n用户通过这些词看到作品\n1\n测试词\n100%",
                scope="work",
                work_id="work-a",
                work_title="作品甲",
                trigger="流量分析",
            ),
            snapshot(
                "work_detail_audience",
                "观众数据\n涨粉量\n2\n涨粉率\n1.00\n%\n脱粉量\n0\n脱粉率\n0.00\n%\n"
                "地域分布\n地区\n占比\n重庆\n50.00%\n四川\n50.00%",
                scope="work",
                work_id="work-a",
                work_title="作品甲",
                trigger="观众分析",
                charts=[
                    {"title": "性别分布", "data": {"ratio_list": [{"key": "male", "value": 0.6}, {"key": "female", "value": 0.4}]}},
                    {"title": "年龄分布", "data": {"ratio_list": [{"key": "18-23", "value": 0.7}, {"key": "24-30", "value": 0.3}]}},
                    {"title": "地域分布", "data": [{"key": "重庆", "value": 0.5}, {"key": "四川", "value": 0.5}]},
                    {"title": "受众兴趣分布", "data": [{"key": "数据分析", "value": 0.6}, {"key": "职场成长", "value": 0.4}]},
                ],
            ),
        ]

    def test_expanded_sections_fill_traffic_audience_and_work_details(self) -> None:
        account = build_account(
            self.home,
            self.overview,
            "TEST-001",
            "职场技能",
            "获得咨询",
            "咨询",
            "课程",
            sections=self.sections,
        )
        self.assertEqual(account["account"]["name"], "测试账号")
        self.assertEqual(account["account"]["bio"], "这是账号简介")
        self.assertEqual(account["account"]["period_metrics"]["30d"]["views"], 800)
        self.assertEqual(account["metrics"]["followers_gained"]["value"], 5)
        self.assertAlmostEqual(account["metrics"]["search_traffic_share"]["value"], 0.2)
        self.assertAlmostEqual(account["metrics"]["recommendation_share"]["value"], 0.6)
        self.assertEqual(len(account["traffic"]["sources"]), 4)
        self.assertEqual(account["audience"]["ages"][0], {"label": "18–23", "share": 0.7})
        self.assertEqual(account["audience"]["interests"][0]["label"], "数据分析")
        self.assertEqual(account["audience"]["genders"][0]["label"], "男性")
        self.assertEqual(len(account["work_analyses"]), 1)
        self.assertTrue(account["capture_summary"]["has_traffic_sources"])
        self.assertTrue(account["capture_summary"]["fan_portrait_gated"])

        report = build_report(account)
        self.assertEqual(len(report["work_analyses"]), 1)
        self.assertTrue(all(item["score"] is not None for item in report["dimensions"]))
        self.assertTrue(report["score"]["includes_heuristic"])
        self.assertGreaterEqual(report["score"]["total"], 0)
        self.assertIn("启发式", report["meta"]["scoring_note"])
        conversion = next(item for item in report["dimensions"] if item["id"] == "conversion")
        self.assertEqual(conversion["score_method"], "heuristic_proxy")
        self.assertIn("不代表真实转化率", conversion["summary"])
        traffic = next(item for item in report["dimensions"] if item["id"] == "traffic")
        search = next(item for item in traffic["components"] if item["name"] == "搜索流量占比")
        self.assertEqual(search["display"], "20.0%")
        content = next(item for item in report["dimensions"] if item["id"] == "content")
        self.assertTrue(any(item["name"] == "5秒完播率" and item["display"] == "25.0%" for item in content["components"]))


if __name__ == "__main__":
    unittest.main()
