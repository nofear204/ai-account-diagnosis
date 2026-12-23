#!/usr/bin/env python3
"""Normalize the saved Douyin creator-home and data-overview snapshots."""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any


HOST = "creator.douyin.com"
MISSING_COUNT_MARKERS = {"-", "--", "—", "–", "−", "/", "N/A", "#N/A", "暂无数据"}
COUNT_TOKEN = r"(?:[+-]?[\d,.]+[万亿]?|--?|—|–|−|/|N/A|#N/A|暂无数据)"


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
        actual = re.sub(r"\s+", " ", text).strip()[:180]
        raise ValueError(
            f"required field not found: {label}; expected_pattern={pattern}; actual_text={actual}"
        )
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


def peer_metric(text: str, label: str) -> tuple[float | int | None, int | None, str]:
    percent_labels = {"互动率", "完播率"}
    pattern = (
        rf"{re.escape(label)}\s+([+-]?[\d,.]+[万亿]?)\s*(%)?"
        r"\s*(?:较好|优秀)?\s*(超过|低于)\s*(\d+)%同类作者"
    )
    match = re.search(pattern, text)
    if not match:
        return None, None, ""
    raw_value = match.group(1)
    value = (
        float(raw_value.replace(",", ""))
        if match.group(2) == "%" or label in percent_labels
        else parse_count(raw_value)
    )
    direction, comparison = match.group(3), int(match.group(4))
    percentile = comparison if direction == "超过" else 100 - comparison
    word = "高于" if direction == "超过" else "低于"
    return value, percentile, f"后台显示：{word} {comparison}% 同类作者"


def extract_audience_threshold(overview_text: str, supplemental_text: str = "") -> int | None:
    patterns = (
        r"粉丝数达到\s*(\d+)\s*(?:人)?可查看粉丝画像",
        r"粉丝量未达到\s*(\d+)\s*[，,]\s*暂无热词分析",
        r"粉丝数未达到\s*(\d+)",
        r"粉丝数首次达到\s*(\d+)",
    )
    for scope in (overview_text, supplemental_text):
        for pattern in patterns:
            match = re.search(pattern, scope)
            if match:
                return int(match.group(1))
    return None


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


def load_sections(paths: list[Path]) -> list[dict[str, Any]]:
    sections: list[dict[str, Any]] = []
    for path in paths:
        section = load_snapshot(path)
        section["_source_path"] = str(path)
        sections.append(section)
    return sections


def optional_count_after(text: str, label: str) -> int | None:
    match = re.search(
        rf"{re.escape(label)}\s*(?:(?:\r?\n[ \t]*)+|[ \t]+)({COUNT_TOKEN})",
        text,
        re.I,
    )
    if not match or match.group(1).strip().upper() in {
        marker.upper() for marker in MISSING_COUNT_MARKERS
    }:
        return None
    return parse_count(match.group(1).strip())


def optional_percent_after(text: str, label: str) -> float | None:
    match = re.search(
        rf"{re.escape(label)}\s*(?:(?:\r?\n[ \t]*)+|[ \t]+)([\d.]+)\s*"
        rf"(?:(?:\r?\n[ \t]*)+|[ \t]*)%",
        text,
    )
    return float(match.group(1)) / 100 if match else None


def optional_seconds_after(text: str, label: str) -> float | None:
    match = re.search(
        rf"{re.escape(label)}\s*(?:(?:\r?\n[ \t]*)+|[ \t]+)([\d.]+)\s*"
        rf"(?:(?:\r?\n[ \t]*)+|[ \t]*)秒",
        text,
    )
    return float(match.group(1)) if match else None


SOURCE_ALIASES = {
    "推荐页": "推荐流量",
    "推荐": "推荐流量",
    "推荐流量": "推荐流量",
    "个人主页": "主页访问",
    "主页": "主页访问",
    "主页访问": "主页访问",
    "搜索": "搜索流量",
    "搜索页": "搜索流量",
    "搜索流量": "搜索流量",
    "朋友页": "朋友页",
    "朋友": "朋友页",
    "消息页": "消息页",
    "消息": "消息页",
    "关注页": "关注页",
    "关注": "关注页",
    "同城页": "同城页",
    "同城": "同城页",
    "回访观众": "回访观众",
    "老观众": "回访观众",
    "复访观众": "回访观众",
    "精选App": "其他App",
    "其他App": "其他App",
    "其他来源": "其他",
    "其他": "其他",
}


def parse_traffic_sources(text: str) -> list[dict[str, Any]]:
    if "流量来源" not in text:
        return []
    block = text.split("流量来源", 1)[1]
    block = block.split("搜索关键词", 1)[0]
    aliases = "|".join(sorted((re.escape(item) for item in SOURCE_ALIASES), key=len, reverse=True))
    pattern = re.compile(
        rf"(?m)^[ \t]*({aliases})[ \t]*(?:(?:\r?\n[ \t]*)+|[ \t]+)"
        rf"([0-9]+(?:\.[0-9]+)?)[ \t]*%"
    )
    found: dict[str, float] = {}
    for match in pattern.finditer(block):
        label = SOURCE_ALIASES[match.group(1)]
        share = round(float(match.group(2)) / 100, 6)
        if label not in found:
            found[label] = share
    return [
        {"label": label, "share": share}
        for label, share in sorted(found.items(), key=lambda item: item[1], reverse=True)
    ]


def parse_search_keywords(text: str) -> list[dict[str, Any]]:
    if "搜索关键词" not in text:
        return []
    block = text.split("搜索关键词", 1)[1].split("用户看完作品后常搜的词", 1)[0]
    pattern = re.compile(
        r"(?m)^[ \t]*(\d+)[ \t]*(?:\r?\n[ \t]*)+([^\r\n]+)"
        r"[ \t]*(?:\r?\n[ \t]*)+([0-9]+(?:\.[0-9]+)?)[ \t]*%"
    )
    return [
        {"rank": int(match.group(1)), "keyword": match.group(2).strip(), "share": round(float(match.group(3)) / 100, 6)}
        for match in pattern.finditer(block)
    ][:20]


def chart_rows(value: Any) -> list[dict[str, Any]]:
    if isinstance(value, dict):
        for key in ("ratio_list", "ratio_data", "rows", "data", "list"):
            if key in value:
                return chart_rows(value[key])
        rows = []
        for label, item in value.items():
            if isinstance(item, (int, float)):
                rows.append({"label": str(label), "share": float(item)})
        return rows
    if not isinstance(value, list):
        return []
    rows: list[dict[str, Any]] = []
    for item in value:
        if not isinstance(item, dict):
            continue
        label = item.get("key") or item.get("name") or item.get("label") or item.get("cha_name")
        share = item.get("value") if item.get("value") is not None else item.get("share")
        if share is None:
            share = item.get("ratio")
        if label is None or not isinstance(share, (int, float)):
            continue
        rows.append({"label": str(label), "share": float(share)})
    return rows


def normalize_age_label(label: str) -> str:
    mapping = {
        "-18": "18岁以下",
        "18-23": "18–23",
        "24-30": "24–30",
        "31-40": "31–40",
        "41-50": "41–50",
        "50-": "50岁以上",
    }
    return mapping.get(label, label)


def normalize_gender_label(label: str) -> str:
    return {"male": "男性", "female": "女性"}.get(label, label)


def extract_chart_map(charts: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    result: dict[str, list[dict[str, Any]]] = {}
    for chart in charts:
        if not isinstance(chart, dict):
            continue
        title = str(chart.get("title") or "").strip()
        if not title:
            continue
        rows = chart_rows(chart.get("data"))
        if rows:
            result[title] = rows
    return result


def _section_role(section: dict[str, Any]) -> str:
    return str((section.get("handling") or {}).get("page_role") or section.get("page_role") or "")


def _section_scope(section: dict[str, Any]) -> str:
    return str(section.get("scope") or (section.get("handling") or {}).get("scope") or "")


def extract_work_analyses(sections: list[dict[str, Any]]) -> list[dict[str, Any]]:
    grouped: dict[str, dict[str, Any]] = {}
    for section in sections:
        if _section_scope(section) != "work":
            continue
        role = _section_role(section)
        if not role.startswith("work_detail_"):
            continue
        work_id = str(section.get("work_id") or "").strip()
        if not work_id:
            match = re.search(r"/work-detail/([A-Za-z0-9_-]+)", str(section.get("url") or ""))
            work_id = match.group(1) if match else f"work-{len(grouped) + 1:02d}"
        item = grouped.setdefault(
            work_id,
            {
                "id": work_id,
                "title": str(section.get("work_title") or "").strip(),
                "url": str(section.get("url") or ""),
                "captured_at": section.get("collected_at"),
                "metrics": {},
                "traffic_sources": [],
                "search_keywords": [],
                "audience": {},
            },
        )
        if section.get("work_title") and not item["title"]:
            item["title"] = str(section["work_title"]).strip()
        text = str(section.get("visible_text") or "")
        charts = extract_chart_map(section.get("charts") or [])

        if role == "work_detail_overview":
            published = re.search(r"(\d{4})年(\d{2})月(\d{2})日", text)
            if published:
                item["published_at"] = f"{published.group(1)}-{published.group(2)}-{published.group(3)}"
            metrics = item["metrics"]
            for field, label, kind in (
                ("views", "播放量", "count"),
                ("likes", "点赞量", "count"),
                ("comments", "评论量", "count"),
                ("shares", "分享量", "count"),
                ("favorites", "收藏量", "count"),
                ("danmaku", "弹幕量", "count"),
                ("subscribe_count", "涨粉量", "count"),
                ("unsubscribe_count", "脱粉量", "count"),
                ("cover_click_rate", "封面点击率", "percent"),
                ("avg_view_proportion", "平均播放占比", "percent"),
                ("fan_view_proportion", "粉丝播放占比", "percent"),
            ):
                value = optional_percent_after(text, label) if kind == "percent" else optional_count_after(text, label)
                if value is not None:
                    metrics[field] = value
            if not item["title"]:
                title_match = re.search(r"内容管理\s*\n(?:[^\n]*\n){0,5}([^\n]{4,120})", text)
                if title_match:
                    item["title"] = title_match.group(1).strip()

        elif role == "work_detail_traffic":
            metrics = item["metrics"]
            for field, label in (
                ("cover_click_rate", "封面点击率"),
                ("avg_view_proportion", "平均播放占比"),
                ("completion_rate", "完播率"),
                ("bounce_rate_2s", "2s跳出率"),
                ("bounce_rate_2s", "2秒跳出率"),
                ("completion_rate_5s", "5s完播率"),
                ("completion_rate_5s", "5秒完播率"),
                ("like_rate", "点赞率"),
                ("comment_rate", "评论率"),
                ("share_rate", "分享率"),
                ("favorite_rate", "收藏率"),
                ("dislike_rate", "不感兴趣率"),
            ):
                value = optional_percent_after(text, label)
                if value is not None:
                    metrics[field] = value
            watch = optional_seconds_after(text, "平均播放时长")
            if watch is not None:
                metrics["average_watch_seconds"] = watch
            item["traffic_sources"] = parse_traffic_sources(text)
            item["search_keywords"] = parse_search_keywords(text)

        elif role == "work_detail_audience":
            metrics = item["metrics"]
            for field, label in (
                ("subscribe_rate", "涨粉率"),
                ("unsubscribe_rate", "脱粉率"),
                ("dislike_rate", "不感兴趣率"),
            ):
                value = optional_percent_after(text, label)
                if value is not None:
                    metrics[field] = value
            for field, label in (
                ("subscribe_count", "涨粉量"),
                ("unsubscribe_count", "脱粉量"),
                ("dislike_count", "不感兴趣量"),
            ):
                value = optional_count_after(text, label)
                if value is not None:
                    metrics[field] = value
            audience = item["audience"]
            for chart_title, rows in charts.items():
                if chart_title == "性别分布":
                    audience["genders"] = [
                        {"label": normalize_gender_label(row["label"]), "share": row["share"]} for row in rows
                    ]
                elif chart_title == "年龄分布":
                    audience["ages"] = [
                        {"label": normalize_age_label(row["label"]), "share": row["share"]} for row in rows
                    ]
                elif chart_title == "地域分布":
                    audience["regions"] = rows[:12]
                elif chart_title == "受众兴趣分布":
                    audience["interests"] = rows[:12]
                elif chart_title == "活跃分布":
                    audience["activity"] = rows
            if "regions" not in audience:
                regions = parse_province_rows(text)
                if regions:
                    audience["regions"] = regions[:12]

        elif role == "work_detail_comments" and text:
            marker = text.find("评论热词")
            if marker >= 0:
                item["comment_hotwords_text"] = text[marker : marker + 2000]

    works = list(grouped.values())
    for work in works:
        if not work["title"]:
            work["title"] = "未命名作品"
        work["url"] = str(work.get("url") or "").split("?", 1)[0]
    works.sort(key=lambda item: str(item.get("published_at") or ""), reverse=True)
    return works


def parse_province_rows(text: str) -> list[dict[str, Any]]:
    provinces = [
        "重庆", "四川", "广东", "江苏", "河南", "陕西", "河北", "湖北", "山东", "浙江",
        "福建", "湖南", "贵州", "安徽", "云南", "山西", "广西", "江西", "天津", "黑龙江",
        "辽宁", "内蒙古", "海南", "新疆", "上海", "吉林", "甘肃", "香港", "宁夏", "青海",
        "北京", "澳门", "台湾", "西藏",
    ]
    pattern = re.compile(
        rf"(?m)^[ \t]*({'|'.join(provinces)})[ \t]*(?:(?:\r?\n[ \t]*)+|[ \t]+)"
        rf"([0-9]+(?:\.[0-9]+)?)[ \t]*%"
    )
    return [
        {"label": match.group(1), "share": round(float(match.group(2)) / 100, 6)}
        for match in pattern.finditer(text)
    ]


def weighted_distribution(
    works: list[dict[str, Any]],
    getter,
    weight_getter,
    transform=None,
    limit: int | None = None,
) -> list[dict[str, Any]]:
    totals: dict[str, float] = {}
    weight_total = 0.0
    for work in works:
        weight = weight_getter(work)
        rows = getter(work) or []
        rows = [(row.get("label"), row.get("share")) for row in rows]
        rows = [(label, share) for label, share in rows if label and isinstance(share, (int, float))]
        if weight is None or weight <= 0 or not rows:
            continue
        weight_total += float(weight)
        for label, share in rows:
            shown = transform(label) if transform else label
            totals[str(shown)] = totals.get(str(shown), 0.0) + float(share) * float(weight)
    if not weight_total:
        return []
    rows = [
        {"label": label, "share": round(total / weight_total, 6)}
        for label, total in totals.items()
    ]
    rows.sort(key=lambda item: item["share"], reverse=True)
    return rows[:limit] if limit else rows


def work_weight(work: dict[str, Any]) -> float:
    views = (work.get("metrics") or {}).get("views")
    return float(views) if isinstance(views, (int, float)) and views > 0 else 0.0


def parse_period_metrics(text: str) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, label in (
        ("total_followers", "总粉丝量"),
        ("followers_net", "粉丝净增"),
        ("followers_gained", "吸粉量"),
        ("followers_lost", "脱粉量"),
        ("returning_followers", "回访粉丝量"),
        ("posts", "投稿量"),
        ("views", "总播放量"),
        ("likes", "总点赞量"),
        ("shares", "总分享量"),
        ("comments", "总评论量"),
    ):
        value = optional_count_after(text, label)
        if value is not None:
            result[key] = value
    for key, label in (
        ("five_second_completion_rate", "5秒完播率"),
        ("two_second_bounce_rate", "2秒跳出率"),
        ("cover_click_rate", "封面点击率"),
    ):
        value = optional_percent_after(text, label)
        if value is not None:
            result[key] = value
    watch = optional_seconds_after(text, "平均播放时长")
    if watch is not None:
        result["average_watch_seconds"] = watch
    return result


def merge_content_highlights(
    overview_highlights: list[dict[str, Any]],
    works: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    by_title = {str(work.get("title") or "").strip(): work for work in works if work.get("title")}
    merged: list[dict[str, Any]] = []
    seen_titles: set[str] = set()
    for highlight in overview_highlights:
        title = str(highlight.get("title") or "").strip()
        seen_titles.add(title)
        work = by_title.get(title)
        if work:
            metrics = work.get("metrics") or {}
            top_source = (work.get("traffic_sources") or [{}])[0]
            highlight = {
                **highlight,
                "views": metrics.get("views", highlight.get("views")),
                "likes": metrics.get("likes", highlight.get("likes")),
                "comments": metrics.get("comments", highlight.get("comments")),
                "shares": metrics.get("shares"),
                "completion_rate": metrics.get("completion_rate"),
                "engagement_rate": (
                    sum(
                        value or 0
                        for value in (
                            metrics.get("like_rate"),
                            metrics.get("comment_rate"),
                            metrics.get("share_rate"),
                            metrics.get("favorite_rate"),
                        )
                    )
                    if any(
                        metrics.get(key) is not None
                        for key in ("like_rate", "comment_rate", "share_rate", "favorite_rate")
                    )
                    else None
                ),
                "new_followers": metrics.get("subscribe_count"),
                "signal": (
                    f"{top_source.get('label')} {top_source.get('share', 0):.0%}"
                    if top_source.get("label")
                    else highlight.get("signal")
                ),
            }
        merged.append(highlight)
    for work in works:
        title = str(work.get("title") or "").strip()
        if not title or title in seen_titles:
            continue
        metrics = work.get("metrics") or {}
        merged.append(
            {
                "id": f"W{len(merged) + 1:02d}",
                "title": title,
                "topic": "未自动分类",
                "published_at": work.get("published_at"),
                "format": "抖音作品",
                "views": metrics.get("views"),
                "likes": metrics.get("likes"),
                "comments": metrics.get("comments"),
                "shares": metrics.get("shares"),
                "completion_rate": metrics.get("completion_rate"),
                "engagement_rate": (
                    sum(
                        value or 0
                        for value in (
                            metrics.get("like_rate"),
                            metrics.get("comment_rate"),
                            metrics.get("share_rate"),
                            metrics.get("favorite_rate"),
                        )
                    )
                    if any(
                        metrics.get(key) is not None
                        for key in ("like_rate", "comment_rate", "share_rate", "favorite_rate")
                    )
                    else None
                ),
                "new_followers": metrics.get("subscribe_count"),
                "qualified_leads": None,
                "signal": (
                    f"{work['traffic_sources'][0]['label']} {work['traffic_sources'][0]['share']:.0%}"
                    if work.get("traffic_sources")
                    else "已读取作品明细"
                ),
            }
        )
    return merged[:24]


def extract_identity(home_text: str) -> tuple[str, str]:
    handle_match = re.search(r"抖音号：([A-Za-z0-9_.-]+)", home_text)
    if not handle_match:
        raise ValueError("required field not found: account name and Douyin ID")
    handle = handle_match.group(1).strip()
    before = home_text[: handle_match.start()].splitlines()[-14:]
    boilerplate = re.compile(
        r"^(?:首页|作品发布|内容管理|数据中心|收入变现|创作服务|AI分身|随变|世界书|造世界|AI工坊|0|"
        r"通知中心.*|覆盖更多.*|知道了|商家认证账号.*|企业认证账号.*|个人认证.*|.*认证账号.*)$"
    )
    candidates = []
    for raw_line in before:
        line = raw_line.strip()
        if not line or boilerplate.match(line):
            continue
        if any(marker in line for marker in ("通知", "消息", "小铃铛", "随时点击", "查看更多")):
            continue
        candidates.append(line)
    if not candidates:
        raise ValueError("required field not found: account name")
    return candidates[0], handle


def title_bigrams(title: str) -> set[str]:
    cleaned = re.sub(r"[^\u4e00-\u9fffA-Za-z0-9]+", "", title.lower())
    return {cleaned[index : index + 2] for index in range(max(0, len(cleaned) - 1))}


def content_focus_ratio(works: list[dict[str, Any]]) -> float | None:
    sets = [title_bigrams(str(work.get("title") or "")) for work in works]
    sets = [item for item in sets if len(item) >= 2]
    if len(sets) < 2:
        return None
    best_similarities = []
    for index, current in enumerate(sets):
        best = 0.0
        for other_index, other in enumerate(sets):
            if index == other_index:
                continue
            union = current | other
            if not union:
                continue
            best = max(best, len(current & other) / len(union))
        best_similarities.append(best)
    return round(sum(best_similarities) / len(best_similarities), 4) if best_similarities else None


def action_path_signal(text: str) -> bool:
    return bool(
        re.search(
            r"(私信|咨询|报名|联系|主页|评论|扫码|领取|添加|微信|电话|预约|体验|购买|课程|训练营|开课|合作)",
            text,
        )
    )


def bio_clarity_ratio(bio: str, industry: str, offer: str, goal: str, keyword: str) -> float:
    bio = bio.strip()
    if not bio or "这个人很懒" in bio:
        return 0.0
    score = 0.20
    if len(bio) >= 18:
        score += 0.20
    context = " ".join(
        value
        for value in (industry, offer, goal, keyword)
        if value and value not in {"未填写", "未指定行业"}
    ).lower()
    terms = {
        token.lower()
        for token in re.findall(r"[A-Za-z0-9]{2,}|[\u4e00-\u9fff]{2,}", context)
    }
    if any(term and term in bio.lower() for term in terms):
        score += 0.20
    if action_path_signal(bio):
        score += 0.20
    if re.search(r"(\d|官方|认证|导师|老师|团队|机构|案例|经验|企业|个人|课程|训练营)", bio):
        score += 0.20
    return round(min(1.0, score), 4)


def offer_path_ratio(
    bio: str,
    titles: list[str],
    offer: str,
    goal: str,
    keyword: str,
) -> float:
    bio = bio.strip()
    title_text = " ".join(titles)
    if not bio and not title_text:
        return 0.0
    score = 0.0
    if action_path_signal(bio):
        score += 0.35
    if action_path_signal(title_text):
        score += 0.25
    signal_pattern = re.compile(
        r"(私信|咨询|报名|联系|主页|评论|扫码|领取|添加|微信|预约|训练营|开课|课程)",
        re.I,
    )
    signaled_titles = sum(1 for title in titles if signal_pattern.search(str(title)))
    if signaled_titles >= 2:
        score += 0.20
    if offer.strip() and offer.strip() not in {"未填写"}:
        score += 0.20
    elif goal.strip() and goal.strip() not in {"未填写"} and keyword and keyword in (bio + title_text):
        score += 0.20
    return round(min(1.0, score), 4)


def build_account(
    home: dict[str, Any],
    overview: dict[str, Any],
    report_id: str,
    industry: str,
    goal: str,
    keyword: str,
    offer: str,
    sections: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    sections = sections or []
    home_text = home["visible_text"]
    overview_text = overview["visible_text"]
    account_sections = [section for section in sections if _section_scope(section) == "account"]
    work_sections = [section for section in sections if _section_scope(section) == "work"]
    works = extract_work_analyses(sections)
    supplemental_text = "\n".join(str(section.get("visible_text") or "") for section in sections)

    name, handle = extract_identity(home_text)
    bio_match = re.search(r"抖音号：[^\n]+\n(.+?)\n关注\n", home_text, re.S)
    bio = bio_match.group(1).strip() if bio_match else ""
    total_likes = integer(r"获赞\s*\n?\s*([\d,.]+万?)", home_text, "profile total likes")

    period = require(r"统计周期：(\d{4}-\d{2}-\d{2}) 至 (\d{4}-\d{2}-\d{2})", overview_text, "reporting period")
    period_start, period_end = period.groups()
    source_name = "抖音创作者中心·数据总览"

    views_value, views_percentile, views_note = peer_metric(overview_text, "播放量")
    interaction_percent, interaction_percentile, interaction_note = peer_metric(overview_text, "互动率")
    completion_percent, completion_percentile, completion_note = peer_metric(overview_text, "完播率")
    posts_value, posts_percentile, posts_note = peer_metric(overview_text, "作品数")
    follower_value, follower_percentile, follower_note = peer_metric(overview_text, "粉丝净增")

    views_current, views_previous, _ = home_period_metric(home_text, "播放量")
    visits_current, visits_previous, _ = home_period_metric(home_text, "主页访问量")
    home_net_followers, followers_previous, _ = home_period_metric(home_text, "净增粉丝")

    total_followers = integer(r"总粉丝量\s*\n\s*([\d,.]+万?)", overview_text, "total followers")
    net_followers = optional_count_after(overview_text, "粉丝净增")
    if net_followers is None:
        net_followers = optional_count_after(overview_text, "净增粉丝")
    net_followers_source = source_name if net_followers is not None else ""
    if net_followers is None and isinstance(follower_value, (int, float)):
        net_followers = int(follower_value)
        net_followers_source = source_name
    if net_followers is None and home_net_followers is not None:
        net_followers = home_net_followers
        net_followers_source = "抖音创作者中心首页"
    returning_followers = optional_count_after(overview_text, "回访粉丝量")
    followers_gained = optional_count_after(overview_text, "吸粉量")
    followers_lost = optional_count_after(overview_text, "脱粉量")
    detailed_posts = optional_count_after(overview_text, "投稿量")
    if detailed_posts is None and isinstance(posts_value, (int, float)):
        detailed_posts = int(posts_value)
    detailed_views = optional_count_after(overview_text, "总播放量")
    if detailed_views is None and isinstance(views_value, (int, float)):
        detailed_views = int(views_value)
    likes = optional_count_after(overview_text, "总点赞量")
    shares = optional_count_after(overview_text, "总分享量")
    comments = optional_count_after(overview_text, "总评论量")
    five_second_completion = optional_decimal(r"5秒完播率\s*\n?\s*([\d.]+)%", overview_text)
    two_second_bounce = optional_decimal(r"2秒跳出率\s*\n?\s*([\d.]+)%", overview_text)
    cover_click = optional_decimal(r"封面点击率\s*\n?\s*([\d.]+)%", overview_text)
    average_watch_seconds = optional_decimal(r"平均播放时长\s*\n?\s*([\d.]+)s", overview_text)
    audience_threshold = extract_audience_threshold(overview_text, supplemental_text)

    account_charts: dict[str, list[dict[str, Any]]] = {}
    for chart_source in [overview, *account_sections]:
        account_charts.update(extract_chart_map(chart_source.get("charts") or []))
    direct_traffic_sources: list[dict[str, Any]] = []
    for section in account_sections:
        parsed_sources = parse_traffic_sources(str(section.get("visible_text") or ""))
        if len(parsed_sources) >= 2:
            direct_traffic_sources = parsed_sources
            break
    aggregated_traffic_sources = weighted_distribution(
        works,
        lambda work: work.get("traffic_sources"),
        work_weight,
    )
    traffic_sources = direct_traffic_sources or aggregated_traffic_sources
    traffic_is_aggregated = not direct_traffic_sources and bool(aggregated_traffic_sources)
    traffic_source_name = (
        "抖音创作者中心·近期作品流量分析（按播放量加权）"
        if traffic_is_aggregated
        else "抖音创作者中心·流量来源"
    )
    traffic_by_label = {item["label"]: item["share"] for item in traffic_sources}

    work_genders = weighted_distribution(
        works,
        lambda work: (work.get("audience") or {}).get("genders"),
        work_weight,
    )
    work_ages = weighted_distribution(
        works,
        lambda work: (work.get("audience") or {}).get("ages"),
        work_weight,
    )
    work_regions = weighted_distribution(
        works,
        lambda work: (work.get("audience") or {}).get("regions"),
        work_weight,
        limit=12,
    )
    work_interests = weighted_distribution(
        works,
        lambda work: (work.get("audience") or {}).get("interests"),
        work_weight,
        limit=12,
    )
    fan_portrait_gated = (
        (audience_threshold is not None and total_followers < audience_threshold)
        or "可查看粉丝画像" in overview_text
        or "可查看粉丝画像" in supplemental_text
    )
    if not fan_portrait_gated and account_charts:
        audience_source = "抖音创作者中心·账号粉丝画像"
        genders = [
            {"label": normalize_gender_label(row["label"]), "share": row["share"]}
            for row in account_charts.get("性别分布", [])
        ]
        ages = [
            {"label": normalize_age_label(row["label"]), "share": row["share"]}
            for row in account_charts.get("年龄分布", [])
        ]
        regions = account_charts.get("地域分布", [])[:12]
        interests = account_charts.get("受众兴趣分布", [])[:12]
        audience_is_aggregated = False
    else:
        genders, ages, regions, interests = work_genders, work_ages, work_regions, work_interests
        audience_source = "抖音创作者中心·近期作品观众分析（按播放量加权）"
        audience_is_aggregated = bool(ages or interests or genders or regions)

    period_metrics: dict[str, Any] = {}
    for section, label in (
        ("account_yesterday", "yesterday"),
        ("account_7d", "7d"),
        ("account_30d", "30d"),
        ("account_live", "live"),
    ):
        for candidate in account_sections:
            if _section_role(candidate) == section:
                parsed = parse_period_metrics(str(candidate.get("visible_text") or ""))
                if parsed:
                    period_metrics[label] = parsed
                break

    overview_highlights = content_highlights(overview_text)
    focus_inputs = (
        works
        if len(works) >= 2
        else [{"title": item.get("title")} for item in overview_highlights]
    )
    focus_value = content_focus_ratio(focus_inputs)
    bio_clarity = bio_clarity_ratio(bio, industry, offer, goal, keyword)
    action_titles = [str(work.get("title") or "") for work in works]
    if not action_titles:
        action_titles = [str(item.get("title") or "") for item in overview_highlights]
    offer_path = offer_path_ratio(bio, action_titles, offer, goal, keyword)
    positioning = {
        "bio_clarity_score": {
            "value": bio_clarity,
            "unit": "ratio",
            "source": "由账号简介结构、内容定位与行动词计算（观势台启发式）",
            "method": "heuristic",
        },
        "offer_path_score": {
            "value": offer_path,
            "unit": "ratio",
            "source": "由主页简介与近期作品行动入口计算（观势台启发式）",
            "method": "heuristic",
        },
        "core_topics": [
            item.get("topic")
            for item in overview_highlights
            if item.get("topic") and item.get("topic") != "未自动分类"
        ],
    }
    if focus_value is not None:
        positioning["core_topic_share"] = {
            "value": focus_value,
            "unit": "ratio",
            "source": "由近期作品标题字符重合度计算（观势台启发式）",
            "method": "heuristic",
        }
    audience_intent_match = None
    if interests:
        context_text = " ".join(
            [bio, industry, offer, goal, keyword, *action_titles]
        ).lower()
        audience_intent_match = round(
            min(
                1.0,
                sum(
                    item["share"]
                    for item in interests
                    if item["label"].lower() in context_text
                ),
            ),
            4,
        )

    if views_current is None:
        views_current = detailed_views
    home_follow_rate = (
        round(net_followers / visits_current, 6)
        if net_followers is not None and visits_current
        else None
    )
    period_slug = f"{period_start}/{period_end}"

    traffic_note = (
        f"已展开号主授权后台的近期 {len(works)} 条作品流量分析，并按作品播放量加权汇总；"
        "各来源为后台官方口径的计算汇总。"
        if traffic_is_aggregated
        else (
            "来自号主授权后台自动展开后的可见流量来源。"
            if traffic_sources
            else "已自动展开账号总览及近期作品分析页；当前后台没有提供可见的流量来源结构。"
        )
    )
    core_age = max(ages, key=lambda item: item["share"]) if ages else None
    core_interest = max(interests, key=lambda item: item["share"]) if interests else None
    fan_view_weighted = 0.0
    fan_view_weight = 0.0
    for work in works:
        value = (work.get("metrics") or {}).get("fan_view_proportion")
        weight = work_weight(work)
        if isinstance(value, (int, float)) and weight > 0:
            fan_view_weighted += value * weight
            fan_view_weight += weight
    fan_view_share = round(fan_view_weighted / fan_view_weight, 6) if fan_view_weight else None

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
    if works:
        sources.append(
            {
                "name": f"抖音创作者中心·近期作品明细（{len(works)} 条）",
                "type": "owner_dashboard",
                "captured_at": works[0].get("captured_at"),
                "url": "https://creator.douyin.com/creator-micro/content/manage",
            }
        )

    trend = []
    if views_previous is not None:
        trend.append({"week": "前7日", "views": views_previous, "followers": followers_previous})
    trend.append({"week": "本期", "views": views_current, "followers": net_followers})
    threshold_detail = (
        f"后台提示粉丝数达到 {audience_threshold} 后才提供账号级粉丝画像，当前总粉丝量为 {total_followers}。"
        if audience_threshold is not None
        else f"本次页面未出现粉丝画像门槛文案，当前总粉丝量为 {total_followers}。"
    )
    missing_growth_detail = (
        "数据总览没有提供可用的粉丝净增数值，本期粉丝变化保留为缺失；"
        if net_followers is None
        else (
            "数据总览没有提供可用的粉丝净增数值，已改用创作者首页同期的净增粉丝；"
            if net_followers_source == "抖音创作者中心首页"
            else ""
        )
    )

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
            "bio": bio,
            "period_metrics": period_metrics,
        },
        "data_quality": {
            "mode": "owner_dashboard",
            "label": "号主授权后台",
            "detail": (
                f"来自号主本人现场扫码登录后的抖音创作者中心可见页面。统计周期为 {period_start} 至 {period_end}；"
                f"{threshold_detail}"
                f"{missing_growth_detail}"
                f"已自动展开近期 {len(works)} 条作品的总览、流量分析、观众分析和评论热词页，"
                "作品级观众分析不等同于账号粉丝画像。"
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
                **(
                    {"start": total_followers - net_followers}
                    if net_followers is not None
                    else {}
                ),
                "unit": "count",
                "source": (
                    source_name
                    if net_followers_source in {"", source_name}
                    else f"{source_name}；净增来自{net_followers_source}"
                ),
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
                "source": net_followers_source or source_name,
                "period": period_slug,
            },
            "avg_completion_rate": {
                "value": None if completion_percent is None else round(completion_percent / 100, 4),
                "unit": "ratio",
                "peer_percentile": completion_percentile,
                "peer_note": completion_note,
                "source": source_name,
                "period": period_slug,
            },
            "engagement_rate": {
                "value": None if interaction_percent is None else round(interaction_percent / 100, 4),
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
                "source": (
                    f"由主页访问 {visits_current} 与净增粉丝 {net_followers} 计算"
                    if net_followers is not None
                    else "净增粉丝未提供，无法计算主页关注转化"
                ),
            },
            "likes": {"value": likes, "unit": "count", "source": source_name},
            "comments": {"value": comments, "unit": "count", "source": source_name},
            "shares": {"value": shares, "unit": "count", "source": source_name},
            "followers_gained": {
                "value": followers_gained,
                "unit": "count",
                "source": source_name,
            },
            "followers_lost": {
                "value": followers_lost,
                "unit": "count",
                "source": source_name,
            },
            "returning_followers": {"value": returning_followers, "unit": "count", "source": source_name},
            "fan_view_share": {
                "value": fan_view_share,
                "unit": "ratio",
                "source": "近期作品总览·粉丝播放占比（按播放量加权）",
            },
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
            "search_traffic_share": {
                "value": traffic_by_label.get("搜索流量"),
                "unit": "ratio",
                "source": traffic_source_name,
            },
            "returning_viewer_share": {
                "value": traffic_by_label.get("回访观众"),
                "unit": "ratio",
                "source": traffic_source_name,
            },
            "recommendation_share": {
                "value": traffic_by_label.get("推荐流量"),
                "unit": "ratio",
                "source": traffic_source_name,
            },
        },
        "positioning": positioning,
        "traffic": {
            "sources": [
                {
                    "label": item["label"],
                    "share": item["share"],
                    "tone": (
                        "primary"
                        if index == 0
                        else "signal"
                        if item["label"] == "搜索流量"
                        else "muted"
                    ),
                }
                for index, item in enumerate(traffic_sources)
            ],
            "note": traffic_note,
            "aggregated_from_works": traffic_is_aggregated,
            "sampled_works": len(works),
        },
        "audience": {
            **(
                {
                    "core_interest_share": {
                        "value": core_interest["share"],
                        "unit": "ratio",
                        "source": audience_source,
                        "method": "占比最高兴趣标签",
                    }
                }
                if core_interest
                else {}
            ),
            **(
                {
                    "age_core_share": {
                        "value": core_age["share"],
                        "unit": "ratio",
                        "source": audience_source,
                        "method": "占比最高年龄段",
                    }
                }
                if core_age
                else {}
            ),
            **(
                {
                    "intent_fit_score": {
                        "value": audience_intent_match,
                        "unit": "ratio",
                        "source": "由核心兴趣与账号简介/服务/近期标题关键词重合度计算（观势台启发式）",
                        "method": "heuristic",
                    }
                }
                if audience_intent_match is not None
                else {}
            ),
            "ages": ages,
            "interests": interests,
            "genders": genders,
            "regions": regions,
            "note": (
                (
                    (
                        f"账号级粉丝画像仍需粉丝数达到 {audience_threshold}（当前 {total_followers}）；"
                        if audience_threshold is not None
                        else "账号级粉丝画像未在本次页面出现；"
                    )
                    + f"本页受众结构由近期 {len(works)} 条作品的官方观众分析按播放量加权汇总，不等同于账号粉丝画像。"
                )
                if audience_is_aggregated and fan_portrait_gated
                else (
                    "来自号主授权后台的账号级粉丝画像。"
                    if not audience_is_aggregated and (ages or interests or genders or regions)
                    else (
                        (
                            f"抖音后台提示：粉丝数达到 {audience_threshold} 可查看粉丝画像。"
                            if audience_threshold is not None
                            else "本次页面未出现粉丝画像门槛文案。"
                        )
                        + f"当前总粉丝量为 {total_followers}，且未读取到可汇总的作品观众分析。"
                    )
                )
            ),
            "aggregated_from_works": audience_is_aggregated,
            "sampled_works": len(works),
        },
        "trend": trend,
        "content_highlights": merge_content_highlights(overview_highlights, works),
        "work_analyses": works,
        "capture_summary": {
            "account_sections": len(account_sections),
            "work_details": len(works),
            "traffic_source_rows": len(traffic_sources),
            "has_traffic_sources": bool(traffic_sources),
            "has_work_audience": bool(work_genders or work_ages or work_regions or work_interests),
            "fan_portrait_gated": fan_portrait_gated,
        },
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
    parser.add_argument(
        "--section-snapshot",
        action="append",
        type=Path,
        default=[],
        help="additional owner-authorized visible-page snapshots captured from expanded dashboard tabs",
    )
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--report-id", default="REAL-DOUYIN-001")
    parser.add_argument("--industry", default="未填写")
    parser.add_argument("--goal", default="未填写")
    parser.add_argument("--keyword", default="复盘")
    parser.add_argument("--offer", default="")
    args = parser.parse_args()

    home = load_snapshot(args.home_snapshot)
    overview = load_snapshot(args.overview_snapshot)
    sections = load_sections(args.section_snapshot)
    account = build_account(
        home,
        overview,
        args.report_id,
        args.industry,
        args.goal,
        args.keyword,
        args.offer,
        sections=sections,
    )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("w", encoding="utf-8", newline="\n") as handle:
        json.dump(account, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
    print(f"Wrote {args.output} — {account['account']['name']} / {account['account']['handle']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
