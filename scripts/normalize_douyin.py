#!/usr/bin/env python3
"""Normalize the saved Douyin creator-home and data-overview snapshots."""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any


HOST = "creator.douyin.com"


def load_snapshot(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as handle:
        data = json.load(handle)
    if not isinstance(data, dict) or data.get("kind") != "owner_authorized_visible_page_snapshot":
        raise ValueError(f"{path} is not an owner-authorized visible-page snapshot")
    if data.get("challenge_marker_found"):
        raise ValueError(f"{path} contains a verification or access-warning marker")
    if not str(data.get("url", "")).startswith(f"https://{HOST}/"):
        raise ValueError(f"{path} is not a Douyin creator dashboard snapshot")
    if not isinstance(data.get("visible_text"), str):
        raise ValueError(f"{path} has no visible text")
    return data


def require(pattern: str, text: str, label: str, flags: int = re.S) -> re.Match[str]:
    match = re.search(pattern, text, flags)
    if not match:
        raise ValueError(f"required field not found: {label}")
    return match


def parse_count(raw: str) -> int:
    cleaned = raw.replace(",", "").strip()
    if cleaned.endswith("万"):
        return round(float(cleaned[:-1]) * 10000)
    if cleaned.endswith("亿"):
        return round(float(cleaned[:-1]) * 100000000)
    return int(float(cleaned))


def integer(pattern: str, text: str, label: str) -> int:
    return parse_count(require(pattern, text, label).group(1))


def decimal(pattern: str, text: str, label: str) -> float:
    return float(require(pattern, text, label).group(1))


def optional_decimal(pattern: str, text: str) -> float | None:
    match = re.search(pattern, text)
    return float(match.group(1)) if match else None


def home_period_metric(text: str, label: str) -> tuple[int | None, int | None, int | None]:
    pattern = (
        rf"{re.escape(label)}(?:\n{re.escape(label)})*"
        r"\n(-?[\d,.]+万?)\n较前7日([+-]?[\d,.]+万?)"
    )
    match = re.search(pattern, text)
    if not match:
        return None, None, None
    current = parse_count(match.group(1))
    change = parse_count(match.group(2))
    return current, current - change, change


def peer_metric(text: str, label: str) -> tuple[float, int, str]:
    pattern = (
        rf"{re.escape(label)}\s+([\d,.]+)%?"
        r"\s*(?:\n(?:较好|优秀))?\s*\n(超过|低于)(\d+)%同类作者"
    )
    match = re.search(pattern, text)
    if not match:
        raise ValueError(f"required peer comparison not found: {label}")
    value = float(match.group(1).replace(",", ""))
    direction, comparison = match.group(2), int(match.group(3))
    percentile = comparison if direction == "超过" else 100 - comparison
    word = "高于" if direction == "超过" else "低于"
    return value, percentile, f"后台显示：{word} {comparison}% 同类作者"


def content_highlights(text: str) -> list[dict[str, Any]]:
    pattern = re.compile(
        r"([^\n]+)\n发布于 (\d{4})年(\d{2})月(\d{2})日 \d{2}:\d{2}\n"
        r"([\d,.]+万?)\n([\d,.]+万?)\n([\d,.]+万?)\n7日新增播放量\s*\n?([\d,.]+万?)"
    )
    rows: list[dict[str, Any]] = []
    for index, match in enumerate(pattern.finditer(text), start=1):
        title, year, month, day, views, likes, comments, seven_day_views = match.groups()
        rows.append(
            {
                "id": f"C{index:02d}",
                "title": title.strip(),
                "topic": "未自动分类",
                "published_at": f"{year}-{month}-{day}",
                "format": "抖音作品",
                "views": parse_count(views),
                "likes": parse_count(likes),
                "comments": parse_count(comments),
                "seven_day_views": parse_count(seven_day_views),
                "completion_rate": None,
                "new_followers": None,
                "qualified_leads": None,
                "signal": f"7日新增 {parse_count(seven_day_views)}",
            }
        )
    return rows


def build_account(
    home: dict[str, Any],
    overview: dict[str, Any],
    report_id: str,
    industry: str,
    goal: str,
    keyword: str,
    offer: str,
) -> dict[str, Any]:
    home_text = home["visible_text"]
    overview_text = overview["visible_text"]

    identity = require(
        r"AI工坊\s*\n\s*\d+\s*\n([^\n]+)\n.*?抖音号：([A-Za-z0-9_.-]+)",
        home_text,
        "account name and Douyin ID",
    )
    name, handle = identity.group(1).strip(), identity.group(2).strip()
    total_likes = integer(r"获赞\s*\n?\s*(\d+)", home_text, "profile total likes")

    period = require(r"统计周期：(\d{4}-\d{2}-\d{2}) 至 (\d{4}-\d{2}-\d{2})", overview_text, "reporting period")
    period_start, period_end = period.groups()

    views_value, views_percentile, views_note = peer_metric(overview_text, "播放量")
    interaction_percent, interaction_percentile, interaction_note = peer_metric(overview_text, "互动率")
    completion_percent, completion_percentile, completion_note = peer_metric(overview_text, "完播率")
    posts_value, posts_percentile, posts_note = peer_metric(overview_text, "作品数")
    follower_value, follower_percentile, follower_note = peer_metric(overview_text, "粉丝净增")

    views_current, views_previous, _ = home_period_metric(home_text, "播放量")
    visits_current, visits_previous, _ = home_period_metric(home_text, "主页访问量")
    _, followers_previous, _ = home_period_metric(home_text, "净增粉丝")

    total_followers = integer(r"总粉丝量\s*\n\s*([\d,.]+万?)", overview_text, "total followers")
    net_followers = integer(r"粉丝净增\s*\n\s*([\d,.]+万?)", overview_text, "net followers")
    returning_followers = integer(r"回访粉丝量\s*\n\s*([\d,.]+万?)", overview_text, "returning followers")
    detailed_posts = integer(r"投稿量\s*\n\s*([\d,.]+万?)", overview_text, "published posts")
    detailed_views = integer(r"总播放量\s*\n\s*([\d,.]+万?)", overview_text, "total views")
    likes = integer(r"总点赞量\s*\n\s*([\d,.]+万?)", overview_text, "likes")
    shares = integer(r"总分享量\s*\n\s*([\d,.]+万?)", overview_text, "shares")
    comments = integer(r"总评论量\s*\n\s*([\d,.]+万?)", overview_text, "comments")
    five_second_completion = optional_decimal(r"5秒完播率\s*\n?\s*([\d.]+)%", overview_text)
    two_second_bounce = optional_decimal(r"2秒跳出率\s*\n?\s*([\d.]+)%", overview_text)
    cover_click = optional_decimal(r"封面点击率\s*\n?\s*([\d.]+)%", overview_text)
    average_watch_seconds = optional_decimal(r"平均播放时长\s*\n?\s*([\d.]+)s", overview_text)
    audience_threshold = integer(r"粉丝数达到\s*(\d+)\s*可查看粉丝画像", overview_text, "audience threshold")

    if views_current is None:
        views_current = detailed_views
    if visits_current is None:
        visits_current = 0
    home_follow_rate = round(net_followers / visits_current, 6) if visits_current else None
    period_slug = f"{period_start}/{period_end}"
    source_name = "抖音创作者中心·数据总览"

    sources = [
        {
            "name": "抖音创作者中心首页",
            "type": "owner_dashboard",
            "captured_at": home.get("collected_at"),
            "url": home.get("url"),
        },
        {
            "name": source_name,
            "type": "owner_dashboard",
            "captured_at": overview.get("collected_at"),
            "url": overview.get("url"),
        },
    ]

    trend = []
    if views_previous is not None:
        trend.append({"week": "前7日", "views": views_previous, "followers": followers_previous})
    trend.append({"week": "本期", "views": views_current, "followers": net_followers})

    return {
        "schema_version": 1,
        "account": {
            "name": name,
            "handle": handle,
            "avatar_mark": name[:1] if name else "账",
            "platform": "抖音",
            "platform_code": "douyin",
            "industry": industry,
            "offer": offer,
            "goal": goal,
            "period_start": period_start,
            "period_end": period_end,
            "report_id": report_id,
            "previous_score": None,
            "profile_total_likes": total_likes,
        },
        "data_quality": {
            "mode": "owner_dashboard",
            "label": "号主授权后台",
            "detail": (
                f"来自号主本人现场扫码登录后的抖音创作者中心可见页面。统计周期为 {period_start} 至 {period_end}；"
                f"后台提示粉丝数达到 {audience_threshold} 后才提供粉丝画像，当前总粉丝量为 {total_followers}。"
            ),
            "sources": sources,
        },
        "metrics": {
            "views": {
                "value": detailed_views,
                "previous": views_previous,
                "unit": "count",
                "peer_percentile": views_percentile,
                "peer_note": views_note,
                "source": source_name,
                "period": period_slug,
            },
            "followers": {
                "current": total_followers,
                "start": total_followers - net_followers,
                "unit": "count",
                "source": source_name,
            },
            "posts": {
                "published": detailed_posts,
                "unit": "count",
                "peer_percentile": posts_percentile,
                "peer_note": posts_note,
                "source": source_name,
                "period": period_slug,
            },
            "follower_growth_rate": {
                "unit": "ratio",
                "peer_percentile": follower_percentile,
                "peer_note": follower_note,
                "source": source_name,
                "period": period_slug,
            },
            "avg_completion_rate": {
                "value": round(completion_percent / 100, 4),
                "unit": "ratio",
                "peer_percentile": completion_percentile,
                "peer_note": completion_note,
                "source": source_name,
                "period": period_slug,
            },
            "engagement_rate": {
                "value": round(interaction_percent / 100, 4),
                "unit": "ratio",
                "peer_percentile": interaction_percentile,
                "peer_note": interaction_note,
                "source": source_name,
                "period": period_slug,
            },
            "profile_visits": {
                "value": visits_current,
                "previous": visits_previous,
                "unit": "count",
                "source": "抖音创作者中心首页",
            },
            "homepage_follow_rate": {
                "value": home_follow_rate,
                "unit": "ratio",
                "source": f"由主页访问 {visits_current} 与净增粉丝 {net_followers} 计算",
            },
            "likes": {"value": likes, "unit": "count", "source": source_name},
            "comments": {"value": comments, "unit": "count", "source": source_name},
            "shares": {"value": shares, "unit": "count", "source": source_name},
            "returning_followers": {"value": returning_followers, "unit": "count", "source": source_name},
            "five_second_completion_rate": {
                "value": None if five_second_completion is None else round(five_second_completion / 100, 4),
                "unit": "ratio",
                "source": source_name,
            },
            "two_second_bounce_rate": {
                "value": None if two_second_bounce is None else round(two_second_bounce / 100, 4),
                "unit": "ratio",
                "source": source_name,
            },
            "cover_click_rate": {
                "value": None if cover_click is None else round(cover_click / 100, 4),
                "unit": "ratio",
                "source": source_name,
            },
            "average_watch_seconds": {
                "value": average_watch_seconds,
                "unit": "seconds",
                "source": source_name,
            },
        },
        "positioning": {},
        "traffic": {
            "sources": [],
            "note": "本次采集的数据总览页面没有展开流量来源结构，因此不做猜测。",
        },
        "audience": {
            "note": (
                f"抖音后台提示：粉丝数达到 {audience_threshold} 可查看粉丝画像。"
                f"当前总粉丝量为 {total_followers}，平台尚未提供受众结构数据。"
            )
        },
        "trend": trend,
        "content_highlights": content_highlights(overview_text),
        "actions": {
            "offer_keyword": keyword,
            "success_metric": "有效反馈",
            "target_leads": None,
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--home-snapshot", type=Path, required=True)
    parser.add_argument("--overview-snapshot", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--report-id", default="REAL-DOUYIN-001")
    parser.add_argument("--industry", default="未填写")
    parser.add_argument("--goal", default="未填写")
    parser.add_argument("--keyword", default="复盘")
    parser.add_argument("--offer", default="")
    args = parser.parse_args()

    home = load_snapshot(args.home_snapshot)
    overview = load_snapshot(args.overview_snapshot)
    account = build_account(home, overview, args.report_id, args.industry, args.goal, args.keyword, args.offer)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("w", encoding="utf-8", newline="\n") as handle:
        json.dump(account, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
    print(f"Wrote {args.output} — {account['account']['name']} / {account['account']['handle']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
