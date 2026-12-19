#!/usr/bin/env python3
"""Turn one normalized account JSON file into a deterministic diagnosis report."""

from __future__ import annotations

import argparse
import json
from copy import deepcopy
from pathlib import Path
from typing import Any


DIMENSIONS = [
    ("content", "内容表现", 0.25),
    ("growth", "增长效率", 0.20),
    ("traffic", "流量结构", 0.15),
    ("audience", "受众匹配", 0.15),
    ("positioning", "定位清晰", 0.10),
    ("conversion", "转化效率", 0.15),
]


def load_json(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as handle:
        value = json.load(handle)
    if not isinstance(value, dict):
        raise ValueError(f"{path} must contain a JSON object")
    return value


def number(value: Any) -> float | None:
    return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else None


def ratio_score(value: float | None, block: dict[str, Any] | None) -> float | None:
    if value is None or not block:
        return None
    peer_percentile = number(block.get("peer_percentile"))
    if peer_percentile is not None:
        return max(0.0, min(100.0, peer_percentile))
    benchmark = number(block.get("benchmark"))
    top = number(block.get("top_quartile"))
    if benchmark is None or benchmark <= 0:
        return None
    if top is None or top <= benchmark:
        top = benchmark * 1.35
    if value >= benchmark:
        return min(100.0, 80.0 + 20.0 * min(1.0, (value - benchmark) / (top - benchmark)))
    return max(0.0, 80.0 * value / benchmark)


def target_score(value: float | None, target: float | None) -> float | None:
    if value is None or target is None or target <= 0:
        return None
    return min(100.0, 80.0 * value / target)


def linear_target_score(value: float | None, target: float) -> float | None:
    """Heuristic score: reaching the documented rule-of-thumb target earns 100."""
    if value is None or target <= 0:
        return None
    return max(0.0, min(100.0, value / target * 100.0))


def recommendation_balance_score(value: float | None) -> float | None:
    """Heuristic: reward recommendation reach while penalising excessive channel dependence."""
    if value is None:
        return None
    if value <= 0.55:
        return max(0.0, min(90.0, value / 0.55 * 90.0))
    if value <= 0.72:
        return 90.0 + (value - 0.55) / 0.17 * 10.0
    return max(35.0, 100.0 - (value - 0.72) / 0.28 * 55.0)


def heuristic_block(rubric: str, method: str = "heuristic") -> dict[str, Any]:
    return {"score_method": method, "rubric": rubric}


def scored_ratio(
    value: float | None,
    block: dict[str, Any] | None,
    heuristic: Any | None = None,
) -> float | None:
    """Prefer an official peer/benchmark score; only fall back to a labelled heuristic."""
    score = ratio_score(value, block)
    if score is not None or value is None or heuristic is None:
        return score
    return heuristic(value)


def weighted_average(parts: list[tuple[float | None, float]]) -> float | None:
    available = [(score, weight) for score, weight in parts if score is not None]
    if not available:
        return None
    total_weight = sum(weight for _, weight in available)
    return sum(score * weight for score, weight in available) / total_weight


def compact_count(value: float) -> str:
    if value >= 100_000_000:
        return f"{value / 100_000_000:.2f}亿".replace(".00", "")
    if value >= 10_000:
        text = f"{value / 10_000:.2f}".rstrip("0").rstrip(".")
        return f"{text}万"
    return f"{value:,.0f}"


def display_value(value: float | None, unit: str) -> str:
    if value is None:
        return "未提供"
    if unit == "ratio":
        return f"{value:.1%}"
    if unit == "count":
        return compact_count(value)
    return f"{value:,.1f}"


def reference_text(block: dict[str, Any] | None) -> str:
    if not block:
        return "未提供参考"
    benchmark = number(block.get("benchmark"))
    top = number(block.get("top_quartile"))
    unit = str(block.get("unit", "ratio"))
    if benchmark is None:
        return "未提供参考"
    text = f"参考 {display_value(benchmark, unit)}"
    if top is not None:
        text += f" · 头部 {display_value(top, unit)}"
    return text


def component(
    name: str,
    score: float | None,
    weight: float,
    value: float | None,
    unit: str,
    block: dict[str, Any] | None,
    source: str,
) -> dict[str, Any]:
    display = display_value(value, unit)
    peer_note = str(block.get("peer_note") or "") if block else ""
    rubric = str(block.get("rubric") or "") if block else ""
    reference = peer_note or rubric or reference_text(block)
    score_method = str(block.get("score_method") or "") if block else ""
    if score is None:
        score_method = "missing"
    elif not score_method:
        if number((block or {}).get("peer_percentile")) is not None:
            score_method = "platform_peer_percentile"
        elif number((block or {}).get("benchmark")) is not None:
            score_method = "reference_benchmark"
        else:
            score_method = "rule"
    if score is None:
        tone = "missing"
    elif score < 60:
        tone = "risk"
    elif score < 70:
        tone = "watch"
    elif score < 80:
        tone = "near"
    else:
        tone = "good"
    return {
        "name": name,
        "weight": weight,
        "score": None if score is None else round(score, 1),
        "value": value,
        "unit": unit,
        "display": display,
        "reference": reference,
        "peer_note": peer_note,
        "score_method": score_method,
        "tone": tone,
        "source": source,
    }


def ratio_component(
    name: str,
    value: float | None,
    weight: float,
    unit: str,
    block: dict[str, Any] | None,
    source: str,
    heuristic: Any | None = None,
    rubric: str = "",
) -> dict[str, Any]:
    official = ratio_score(value, block)
    if official is not None:
        return component(name, official, weight, value, unit, block, source)
    if value is not None and heuristic is not None:
        return component(
            name,
            heuristic(value),
            weight,
            value,
            unit,
            heuristic_block(rubric),
            source,
        )
    return component(name, None, weight, value, unit, block, source)


def status_for(score: float | None) -> tuple[str, str]:
    if score is None:
        return "missing", "数据缺失"
    if score >= 80:
        return "leader", "领先"
    if score >= 70:
        return "healthy", "健康"
    if score >= 60:
        return "watch", "待优化"
    return "critical", "风险"


def dim_summary(dim_id: str, score: float | None, components: list[dict[str, Any]] | None = None) -> str:
    if score is None:
        return "所需数据未完整提供，本维度暂不评分。"
    critical = {
        "content": "完播、互动与投稿都落在同类作者后段，先解决停留与持续更新。",
        "growth": "本期没有形成粉丝净增，主页访问与增长承接都处于低位。",
        "traffic": "当前流量结构缺少稳定优势，需要先识别可重复的入口。",
        "audience": "核心兴趣与高意向行为尚未形成清晰匹配。",
        "positioning": "内容主题与行动路径没有聚焦到同一个理由。",
        "conversion": "已有触达没有顺畅进入咨询或下一层行动。",
    }
    if score < 60:
        if dim_id == "content" and components:
            scores = {item["name"]: item["score"] for item in components if item["score"] is not None}
            if scores.get("平均完播率", 100) < 60 and scores.get("互动率", 0) >= 70 and scores.get("更新完成度", 0) >= 70:
                return "更新和互动都处在同类前段，真正拉低内容表现的是平均完播率。"
        return critical[dim_id]
    if dim_id == "growth" and score >= 80:
        return "粉丝增长处在同类作者前段，适合把增长势头接到更清楚的下一步。"
    summaries = {
        "content": "内容有起量能力，但稳定停留与持续交付仍低于参考。",
        "growth": "关注规模继续扩大，主页关注承接仍有提升空间。",
        "traffic": "搜索与回访形成了第二条流量通道，结构比单纯依赖推荐更健康。",
        "audience": "核心兴趣与账号定位基本一致，高意向行为还需要更清楚地识别。",
        "positioning": "专业标签清晰，购买理由与下一步行动没有形成同一个焦点。",
        "conversion": "增长已经发生，但高意向观众没有顺畅进入咨询环节。",
    }
    return summaries[dim_id]


def make_dimensions(data: dict[str, Any]) -> list[dict[str, Any]]:
    m = data.get("metrics", {})
    p = data.get("positioning", {})
    a = data.get("audience", {})

    followers = m.get("followers") or {}
    current = number(followers.get("current"))
    start = number(followers.get("start"))
    follower_rate = (current - start) / start if current is not None and start else None

    profile_visits = number((m.get("profile_visits") or {}).get("value"))
    follows = (current - start) if current is not None and start is not None else None
    computed_follow_rate = follows / profile_visits if follows is not None and profile_visits else None
    follow_block = m.get("homepage_follow_rate")
    follow_rate = number((follow_block or {}).get("value"))
    if follow_rate is None:
        follow_rate = computed_follow_rate

    posts = m.get("posts") or {}
    posts_value = number(posts.get("published"))
    posts_target = number(posts.get("target"))

    conversion_block = m.get("lead_conversion_rate")
    conversion_value = number((conversion_block or {}).get("value"))
    lead_block = m.get("qualified_leads")
    lead_value = number((lead_block or {}).get("value"))
    lead_target = number((lead_block or {}).get("target"))
    posts_reference = (
        {"unit": "count", "benchmark": posts_target, "top_quartile": posts_target * 1.18}
        if posts_target is not None
        else None
    )
    if number(posts.get("peer_percentile")) is not None:
        posts_component_block = posts
        posts_effective_score = number(posts.get("peer_percentile"))
    elif posts_reference is not None:
        posts_component_block = posts_reference
        posts_effective_score = target_score(posts_value, posts_target)
    elif posts_value is not None:
        posts_component_block = heuristic_block("观势台启发式：7天投稿 ≥12 条为100分")
        posts_effective_score = linear_target_score(posts_value, 12)
    else:
        posts_component_block = None
        posts_effective_score = None
    leads_reference = (
        {"unit": "count", "benchmark": lead_target, "top_quartile": lead_target * 1.18}
        if lead_target is not None
        else None
    )

    growth_block = m.get("follower_growth_rate")
    returning_value = number((m.get("returning_viewer_share") or {}).get("value"))
    returning_block = m.get("returning_viewer_share")
    returning_name = "回访观众占比"
    returning_is_proxy = False
    if returning_value is None:
        fan_view_value = number((m.get("fan_view_share") or {}).get("value"))
        if fan_view_value is not None:
            returning_value = fan_view_value
            returning_block = {"unit": "ratio"}
            returning_name = "粉丝播放占比（回访代理）"
            returning_is_proxy = True
    raw: dict[str, list[dict[str, Any]]] = {
        "content": [
            ratio_component(
                "平均完播率",
                number((m.get("avg_completion_rate") or {}).get("value")),
                0.45,
                "ratio",
                m.get("avg_completion_rate"),
                (m.get("avg_completion_rate") or {}).get("source", "账号数据"),
                heuristic=lambda value: linear_target_score(value, 0.35),
                rubric="观势台启发式：平均完播率 ≥35% 为100分",
            ),
            ratio_component(
                "互动率",
                number((m.get("engagement_rate") or {}).get("value")),
                0.35,
                "ratio",
                m.get("engagement_rate"),
                (m.get("engagement_rate") or {}).get("source", "账号数据"),
                heuristic=lambda value: linear_target_score(value, 0.05),
                rubric="观势台启发式：互动率 ≥5% 为100分",
            ),
            component(
                "更新完成度",
                posts_effective_score,
                0.20,
                posts_value,
                "count",
                posts_component_block,
                posts.get("source", "内容数据"),
            ),
        ],
        "growth": [
            ratio_component(
                "粉丝增长率",
                follower_rate,
                0.40,
                "ratio",
                growth_block,
                "由账号期初与期末关注数计算",
                heuristic=lambda value: linear_target_score(value, 0.05),
                rubric="观势台启发式：粉丝增长率 ≥5% 为100分",
            ),
            ratio_component(
                "主页关注转化",
                follow_rate,
                0.35,
                "ratio",
                follow_block,
                (follow_block or {}).get("source", "账号数据"),
                heuristic=lambda value: linear_target_score(value, 0.06),
                rubric="观势台启发式：主页关注转化 ≥6% 为100分",
            ),
            component(
                "活跃粉丝占比",
                ratio_score(number((m.get("active_fans_share") or {}).get("value")), m.get("active_fans_share")),
                0.25,
                number((m.get("active_fans_share") or {}).get("value")),
                "ratio",
                m.get("active_fans_share"),
                (m.get("active_fans_share") or {}).get("source", "账号数据"),
            ),
        ],
        "traffic": [
            ratio_component(
                "搜索流量占比",
                number((m.get("search_traffic_share") or {}).get("value")),
                0.40,
                "ratio",
                m.get("search_traffic_share"),
                (m.get("search_traffic_share") or {}).get("source", "流量数据"),
                heuristic=lambda value: linear_target_score(value, 0.15),
                rubric="观势台启发式：搜索流量 ≥15% 为100分",
            ),
            ratio_component(
                returning_name,
                returning_value,
                0.30,
                "ratio",
                returning_block,
                (m.get("returning_viewer_share") or {}).get("source", "流量数据"),
                heuristic=lambda value: linear_target_score(value, 0.25),
                rubric=(
                    "观势台代理规则：粉丝播放占比 ≥25% 为100分；不代表完整回访口径"
                    if returning_is_proxy
                    else "观势台启发式：回访观众 ≥25% 为100分"
                ),
            ),
            ratio_component(
                "推荐流量占比",
                number((m.get("recommendation_share") or {}).get("value")),
                0.30,
                "ratio",
                m.get("recommendation_share"),
                (m.get("recommendation_share") or {}).get("source", "流量数据"),
                heuristic=recommendation_balance_score,
                rubric="观势台启发式：推荐流量 45%–72% 为健康区间，过度依赖会扣分",
            ),
        ],
        "audience": [
            ratio_component(
                "核心兴趣占比",
                number((a.get("core_interest_share") or {}).get("value")),
                0.45,
                "ratio",
                a.get("core_interest_share"),
                (a.get("core_interest_share") or {}).get("source", "受众数据"),
                heuristic=lambda value: linear_target_score(value, 0.40),
                rubric="观势台启发式：最高兴趣占比 ≥40% 为100分",
            ),
            ratio_component(
                "意向匹配",
                number((a.get("intent_fit_score") or {}).get("value")),
                0.35,
                "ratio",
                a.get("intent_fit_score"),
                (a.get("intent_fit_score") or {}).get("source", "受众与定位匹配评估"),
                heuristic=lambda value: linear_target_score(value, 0.50),
                rubric="观势台启发式：核心兴趣与账号定位关键词重合 ≥50% 为100分",
            ),
            ratio_component(
                "核心年龄占比",
                number((a.get("age_core_share") or {}).get("value")),
                0.20,
                "ratio",
                a.get("age_core_share"),
                (a.get("age_core_share") or {}).get("source", "受众数据"),
                heuristic=lambda value: linear_target_score(value, 0.45),
                rubric="观势台启发式：核心年龄占比 ≥45% 为100分",
            ),
        ],
        "positioning": [
            ratio_component(
                "核心选题占比",
                number((p.get("core_topic_share") or {}).get("value")),
                0.35,
                "ratio",
                p.get("core_topic_share"),
                (p.get("core_topic_share") or {}).get("source", "内容标签"),
                heuristic=lambda value: linear_target_score(value, 0.50),
                rubric="观势台启发式：近期作品标题聚焦度 ≥50% 为100分",
            ),
            ratio_component(
                "简介清晰度",
                number((p.get("bio_clarity_score") or {}).get("value")),
                0.25,
                "ratio",
                p.get("bio_clarity_score"),
                (p.get("bio_clarity_score") or {}).get("source", "主页评估"),
                heuristic=lambda value: linear_target_score(value, 0.80),
                rubric="观势台启发式：简介结构评分 ≥80% 为100分",
            ),
            ratio_component(
                "行动路径清晰度",
                number((p.get("offer_path_score") or {}).get("value")),
                0.40,
                "ratio",
                p.get("offer_path_score"),
                (p.get("offer_path_score") or {}).get("source", "主页与内容评估"),
                heuristic=lambda value: linear_target_score(value, 0.80),
                rubric="观势台启发式：行动入口准备度 ≥80% 为100分",
            ),
        ],
        "conversion": [
            component(
                "咨询转化率",
                ratio_score(conversion_value, conversion_block),
                0.70,
                conversion_value,
                "ratio",
                conversion_block,
                (conversion_block or {}).get("source", "咨询数据"),
            ),
            component(
                "咨询目标完成",
                target_score(lead_value, lead_target),
                0.30,
                lead_value,
                "count",
                leads_reference,
                (lead_block or {}).get("source", "咨询数据"),
            ),
        ],
    }

    if returning_is_proxy and len(raw["traffic"]) > 1:
        raw["traffic"][1]["score_method"] = "heuristic_proxy"
        raw["traffic"][1]["is_proxy"] = True
        raw["traffic"][1]["reference"] = "观势台代理规则：粉丝播放占比 ≥25% 为100分；不是完整回访口径"

    if conversion_value is None and lead_value is None:
        proxy_parts: list[tuple[float, float]] = []
        offer_value = number((p.get("offer_path_score") or {}).get("value"))
        bio_value = number((p.get("bio_clarity_score") or {}).get("value"))
        if offer_value is not None:
            proxy_parts.append((offer_value, 0.60))
        if bio_value is not None:
            proxy_parts.append((bio_value, 0.40))
        if proxy_parts:
            total_proxy_weight = sum(weight for _, weight in proxy_parts)
            proxy_value = sum(value * weight for value, weight in proxy_parts) / total_proxy_weight
            proxy_score = linear_target_score(proxy_value, 0.80)
            raw["conversion"].append(
                {
                    **component(
                        "转化承接准备度（代理）",
                        proxy_score,
                        1.0,
                        round(proxy_value, 4),
                        "ratio",
                        heuristic_block(
                            "观势台代理规则：实际咨询/成交未提供，仅按简介与行动入口评估承接准备度",
                            method="heuristic_proxy",
                        ),
                        "由定位清晰度与行动路径计算的启发式代理",
                    ),
                    "is_proxy": True,
                }
            )

    def append_raw_metric(dimension: str, name: str, key: str, unit: str) -> None:
        block = m.get(key) or {}
        value = number(block.get("value"))
        if value is None:
            return
        raw[dimension].append(
            component(
                name,
                None,
                0.0,
                value,
                unit,
                None,
                block.get("source", "号主授权后台"),
            )
        )

    for name, key, unit in (
        ("5秒完播率", "five_second_completion_rate", "ratio"),
        ("2秒跳出率", "two_second_bounce_rate", "ratio"),
        ("封面点击率", "cover_click_rate", "ratio"),
        ("平均播放时长（秒）", "average_watch_seconds", "seconds"),
    ):
        append_raw_metric("content", name, key, unit)
    for name, key, unit in (
        ("吸粉量", "followers_gained", "count"),
        ("脱粉量", "followers_lost", "count"),
        ("回访粉丝量", "returning_followers", "count"),
        ("粉丝播放占比", "fan_view_share", "ratio"),
    ):
        append_raw_metric("growth", name, key, unit)

    scored_traffic_names = {"搜索流量占比", "回访观众占比", "推荐流量占比"}
    traffic_note_source = (data.get("traffic") or {}).get("note") or "号主授权后台流量来源"
    for item in (data.get("traffic") or {}).get("sources", []):
        label = str(item.get("label") or "").strip()
        share = number(item.get("share"))
        if not label or share is None:
            continue
        display_name = f"{label}占比"
        if display_name in scored_traffic_names:
            continue
        raw["traffic"].append(
            component(
                display_name,
                None,
                0.0,
                share,
                "ratio",
                None,
                traffic_note_source,
            )
        )

    dimensions: list[dict[str, Any]] = []
    for dim_id, name, weight in DIMENSIONS:
        components = raw[dim_id]
        score = weighted_average([(item["score"], item["weight"]) for item in components])
        status, status_label = status_for(score)
        scored_components = [item for item in components if item["score"] is not None]
        methods = {str(item.get("score_method") or "") for item in scored_components}
        heuristic_components = [
            item
            for item in scored_components
            if str(item.get("score_method") or "").startswith("heuristic")
        ]
        official_components = [item for item in scored_components if item not in heuristic_components]
        if score is None:
            score_method = "missing"
            score_method_label = "数据缺失"
        elif heuristic_components and official_components:
            score_method = "hybrid_heuristic"
            score_method_label = "平台指标＋启发式"
            status_label = f"{status_label}·混合"
        elif heuristic_components:
            score_method = (
                "heuristic_proxy"
                if methods == {"heuristic_proxy"}
                else "heuristic"
            )
            score_method_label = "代理评估" if score_method == "heuristic_proxy" else "启发式评分"
            status_label = f"{status_label}·{'代理' if score_method == 'heuristic_proxy' else '启发式'}"
        else:
            score_method = "official_or_reference"
            score_method_label = "平台／参考基准"
        summary = dim_summary(dim_id, score, components)
        if score is not None and heuristic_components:
            if dim_id == "conversion" and any(item.get("is_proxy") for item in heuristic_components):
                summary = "实际咨询/成交数据未提供；当前分数只衡量转化承接准备度，不代表真实转化率。"
            elif dim_id == "audience":
                summary = (
                    "受众结构较集中，且与账号定位关键词有一定重合；仍应结合真实粉丝画像验证。"
                    if score >= 70
                    else "受众结构与账号定位关键词重合不足，需要确认是否吸引到了目标人群。"
                )
            elif dim_id == "traffic":
                summary = (
                    "多渠道分流较健康，推荐依赖度处于可控区间。"
                    if score >= 70
                    else "流量渠道较集中或搜索占比偏低，需要补第二条稳定入口。"
                )
            elif dim_id == "positioning":
                summary = (
                    "简介、选题与行动入口的规则评估较清晰，建议继续用同一口径复查。"
                    if score >= 70
                    else "简介表达、选题聚焦或行动入口还有缺口，先把一个服务对象和下一步讲清楚。"
                )
            else:
                summary = f"{summary} 本维度使用观势台启发式规则评分。"
        dimensions.append(
            {
                "id": dim_id,
                "name": name,
                "weight": weight,
                "score": None if score is None else round(score),
                "raw_score": None if score is None else round(score, 1),
                "status": status,
                "status_label": status_label,
                "score_method": score_method,
                "score_method_label": score_method_label,
                "summary": summary,
                "components": components,
            }
        )
    return dimensions


def issue_copy(dim: dict[str, Any]) -> dict[str, str]:
    components = dim["components"]
    weakest = min(
        (item for item in components if item["score"] is not None),
        key=lambda item: item["score"],
        default=None,
    )
    score = dim["score"]
    priority = "P0" if score is not None and score < 60 else "P1" if score is not None and score < 70 else "P2"
    copies = {
        "conversion": {
            "title": "有增长，没接住",
            "decision": "先把“了解方法”接到“获得诊断”",
            "because": "高意向观众已经出现，但从内容到咨询的最后一步缺少统一理由。",
        },
        "positioning": {
            "title": "专业很清楚，购买理由不够清楚",
            "decision": "让简介、置顶与高意向内容说同一件事",
            "because": "观众知道账号懂方法，却不一定知道现在适合得到什么。",
        },
        "content": {
            "title": "能起量，稳定交付不足",
            "decision": "保留有效题型，补足能带来咨询的连续内容",
            "because": "播放有基础，但完播、互动和更新节奏都还没有形成稳定优势。",
        },
        "audience": {
            "title": "人群不小，意向分层不够",
            "decision": "把泛兴趣观众和高意向观众分开承接",
            "because": "核心兴趣已经形成，但意图识别仍偏粗。",
        },
        "growth": {
            "title": "关注在涨，主页承接还可加强",
            "decision": "让主页在十秒内给出关注理由",
            "because": "新增关注延续增长，主页转化仍略低于参考。",
        },
        "traffic": {
            "title": "流量结构仍有提升空间",
            "decision": "放大已经有效的搜索与回访入口",
            "because": "流量来源还有可以复制的第二条通道。",
        },
    }
    if dim["id"] == "growth" and score is not None:
        if score < 30:
            copies["growth"] = {
                "title": "增长停滞，新增关注没有发生",
                "decision": "先恢复有效更新，再设计清楚的关注理由",
                "because": "统计周期内没有新增粉丝，主页访问也明显减少，增长链条处于停滞状态。",
            }
        elif score >= 80:
            copies["growth"] = {
                "title": "增长正在放大，适合补齐下一步承接",
                "decision": "保持更新节奏，把主页关注理由接到明确服务",
                "because": "粉丝增长已经处在同类作者前段，现在应把新增流量转成更清楚的下一步行动。",
            }
    if dim["id"] == "content" and score is not None and score < 60:
        component_scores = {item["name"]: item["score"] for item in components if item["score"] is not None}
        if (
            weakest
            and weakest["name"] == "平均完播率"
            and component_scores.get("互动率", 0) >= 70
            and component_scores.get("更新完成度", 0) >= 70
        ):
            copies["content"] = {
                "title": "更新和互动有了，观众停留还不够",
                "decision": "优先重做前三秒与中段节奏",
                "because": "投稿和互动表现不差，真正拉低内容表现的是完播率。",
            }
        else:
            copies["content"] = {
                "title": "观众没有留下来，也没有参与互动",
                "decision": "先重做开场与叙事节奏，再谈放大流量",
                "because": "完播、互动和投稿三项偏弱，当前内容还没有形成有效留存。",
            }
    if dim.get("score_method") in {"heuristic", "heuristic_proxy", "hybrid_heuristic"}:
        if dim["id"] == "conversion":
            copies["conversion"] = {
                "title": "转化承接准备度需要补齐",
                "decision": "把主页简介、置顶内容和近期作品的下一步统一起来",
                "because": "当前未拿到实际咨询与成交数据，本项只评估承接准备度，不代表真实转化率。",
            }
        elif dim["id"] == "audience":
            copies["audience"] = {
                "title": "受众结构已有，仍需和账号定位核对",
                "decision": "对照核心年龄、兴趣与账号服务，确认是不是想服务的人",
                "because": "受众分布来自近期作品观众分析；它是可用的启发式依据，不是账号粉丝画像。",
            }
        elif dim["id"] == "positioning":
            copies["positioning"] = {
                "title": "定位表达可以更聚焦",
                "decision": "让简介、选题和行动入口围绕同一个服务对象与下一步",
                "because": "当前依据来自简介、作品标题和行动词规则，属于启发式评估。",
            }
    copy = copies[dim["id"]]
    evidence = "本维度数据不足"
    if weakest:
        evidence = f"{weakest['name']} {weakest['display']}"
        if weakest["reference"] and weakest["reference"] != "未提供参考":
            evidence += f"，{weakest['reference']}"
    return {
        "id": dim["id"],
        "title": copy["title"],
        "decision": copy["decision"],
        "because": copy["because"],
        "evidence": evidence,
        "score": dim["score"],
        "status": dim["status"],
        "priority": priority,
    }


def action_copy(dim_id: str, data: dict[str, Any], dim: dict[str, Any]) -> dict[str, str]:
    keyword = str((data.get("actions") or {}).get("offer_keyword") or "诊断")
    metrics = data.get("metrics", {})
    has_conversion_measurement = number((metrics.get("lead_conversion_rate") or {}).get("value")) is not None
    lead_target = number((metrics.get("qualified_leads") or {}).get("target"))
    if lead_target is None:
        lead_target = number((data.get("actions") or {}).get("target_leads"))
    weakest = min(
        (item for item in dim["components"] if item["score"] is not None),
        key=lambda item: item["score"],
        default=None,
    )
    evidence = "该维度数据尚未完整提供"
    if weakest:
        evidence = f"{weakest['name']} {weakest['display']}"
        if weakest["reference"].startswith("参考"):
            evidence += f"，{weakest['reference']}"

    if dim_id == "conversion":
        conversion = (metrics.get("lead_conversion_rate") or {})
        now = display_value(number(conversion.get("value")), "ratio")
        target_rate = number(conversion.get("benchmark"))
        if lead_target is None:
            return {
                "dimension": "conversion",
                "title": "测试一个更清楚的行动入口",
                "evidence": evidence,
                "change": (
                    f"把这当作待验证假设：先确认账号实际使用的行动入口，再选 3 条高意向内容，"
                    f"测试“适合谁 + 能得到什么 + 评论「{keyword}」”的结构，不把咨询当成既定目标。"
                ),
                "check": (
                    f"7 天后记录咨询转化率能否从 {now} 出现可验证变化，并保留统计口径；"
                    "若转化来源仍不完整，先补齐口径，不把短期波动当成结论。"
                ),
            }
        check_target = f"{target_rate:.1%}" if target_rate is not None else "基准值"
        return {
            "dimension": "conversion",
            "title": "重写高意向内容的行动出口",
            "evidence": evidence,
            "change": f"选 3 条高意向内容，在结尾统一使用“适合谁 + 能得到什么 + 评论「{keyword}」”的三句式，不再放多个分散入口。",
            "check": f"7 天后先看咨询转化率能否从 {now} 回到 {check_target}，同时保留内容播放与关注变化作对照。",
        }
    if dim_id == "positioning":
        return {
            "dimension": "positioning",
            "title": "统一主页与置顶三件套",
            "evidence": evidence,
            "change": "第一条置顶讲结果案例，第二条讲适合的人，第三条讲开始路径；主页简介只保留一个主行动入口。",
            "check": "请 5 位目标观众复述“这个账号帮谁解决什么、下一步做什么”，至少 4 人能完整说出。",
        }
    if dim_id == "content":
        if dim["score"] is not None and dim["score"] < 60:
            component_scores = {item["name"]: item["score"] for item in dim["components"] if item["score"] is not None}
            if component_scores.get("互动率", 0) < 70 or component_scores.get("更新完成度", 0) < 70:
                return {
                    "dimension": "content",
                    "title": "先恢复稳定投稿，再把观众留下来",
                    "evidence": evidence,
                    "change": "以最近一条已有作品为起点，下一周期连续发布三条短视频；每条都直接进入结果或问题，中段删掉铺垫，结尾只留一个开放问题。",
                    "check": "先看投稿量能否从 0 恢复，再连续对比 5 秒完播率、互动率和平均播放时长。",
                }
            return {
                "dimension": "content",
                "title": "重做前三秒，让观众有理由留下来",
                "evidence": evidence,
                "change": "从最近三条作品里选一条重剪：第一屏直接出现矛盾或结果，删掉铺垫，中段每三秒给一次新信息，结尾只留一个问题。",
                "check": "连续发布三条后，对比 5 秒完播率、2 秒跳出率和平均播放时长，至少让其中一项连续两期改善。",
            }
        posts = (metrics.get("posts") or {})
        published = number(posts.get("published"))
        target = number(posts.get("target"))
        check = f"从 {published:.0f}/{target:.0f} 的更新完成度回到目标附近" if published is not None and target else "恢复稳定更新节奏"
        return {
            "dimension": "content",
            "title": "把选题收敛成三个可复用支柱",
            "evidence": evidence,
            "change": "保留案例拆解、方法清单、实操演示三类，用同一结构各重做一条表现最好的内容，停止临时起意的泛主题。",
            "check": f"连续 7 天记录完播与互动变化，下一周期先做到{check}。",
        }
    if dim_id == "audience":
        check = (
            "下一次复盘时，三类意向的占比和各自咨询转化都能单独看到。"
            if has_conversion_measurement
            else "下一次复盘时，三类意向的占比和主页行为能单独看到；若之后补到咨询数据，再检验转化差异。"
        )
        return {
            "dimension": "audience",
            "title": "把高意向观众单独接出来",
            "evidence": evidence,
            "change": "在内容结尾与主页使用一个明确的问题筛选意向，再用不同回复区分转岗、提效和副业探索。",
            "check": check,
        }
    if dim_id == "growth":
        if dim["score"] is not None and dim["score"] < 30:
            return {
                "dimension": "growth",
                "title": "恢复稳定更新，再给观众一个关注理由",
                "evidence": evidence,
                "change": "下一周期先恢复固定更新，每条内容都保留一个连续栏目或系列线索，让观众知道下一次回来还能看到什么。",
                "check": "下一周期先看投稿量能否从 0 恢复，再看净增粉丝和主页关注转化是否出现非零变化。",
            }
        if dim["score"] is not None and dim["score"] >= 80:
            offer = str((data.get("account") or {}).get("offer") or "").strip()
            if not offer:
                return {
                    "dimension": "growth",
                    "title": "保持增长节奏，先把主页理由说清楚",
                    "evidence": evidence,
                    "change": (
                        "保留当前有效选题和更新频率，先确认真实要承接的服务，再把主页简介、"
                        "置顶内容和置顶评论统一指向它；未确认前不新增服务承诺。"
                    ),
                    "check": "连续观察 7 天的主页访问、净增粉丝和主页关注转化，确认关注理由是否更清楚。",
                }
            check = (
                "连续观察 7 天的主页访问、净增粉丝和有效咨询，确认增长能继续向后一层流动。"
                if has_conversion_measurement
                else "连续观察 7 天的主页访问、净增粉丝和主页关注转化，确认关注理由是否更清楚。"
            )
            return {
                "dimension": "growth",
                "title": "保持增长节奏，把主页接到明确服务",
                "evidence": evidence,
                "change": f"保留当前有效选题和更新频率，把主页简介、置顶内容和置顶评论统一指向「{offer}」，让新观众知道关注后下一步能获得什么。",
                "check": check,
            }
        return {
            "dimension": "growth",
            "title": "重做主页的十秒关注理由",
            "evidence": evidence,
            "change": "把主页首屏改成一句结果承诺、三条内容证据和一个关注理由，置顶顺序与内容入口保持一致。",
            "check": "追踪主页访问到新增关注的转化，先连续观察 7 天再判断是否有效。",
        }
    return {
        "dimension": "traffic",
        "title": "放大搜索与回访入口",
        "evidence": evidence,
        "change": "从已有搜索命中里挑出 3 个真实问题，统一标题中的问题词与正文中的答案形式。",
        "check": "下一周期分别记录搜索流量占比和回访观众占比，避免只观察总播放。",
    }


def experiment_plan(moves: list[dict[str, Any]]) -> tuple[str, list[dict[str, str]]]:
    primary = moves[0] if moves else None
    secondary = moves[1] if len(moves) > 1 else None
    if primary:
        evidence = primary["evidence"]
        change = primary["change"]
        check = primary["check"]
    else:
        evidence = "当前没有可评分维度"
        change = "先确认一份来源明确、周期一致的数据，再选择一个指标做小范围改动。"
        check = "对照实验前后同一指标的变化，不把缺失数据当成零。"
    second_change = (
        secondary["change"]
        if secondary
        else "保持同一衡量方式，再测试一个内容或主页变量，不同时改动选题、发布时间和入口。"
    )
    days = [
        {
            "day": "D1",
            "title": "确认实验基线",
            "task": f"只使用已取得数据，记录首要证据：{evidence}；不把缺失维度当成零。",
        },
        {"day": "D2", "title": "只改一个变量", "task": change},
        {
            "day": "D3",
            "title": "保留对照条件",
            "task": "其他选题、发布时间和主页信息尽量保持不变，避免同时改变多个变量。",
        },
        {
            "day": "D4",
            "title": "记录第一批变化",
            "task": "记录已具备来源的播放、完播、互动或主页行为变化，不用尚未测量的咨询目标代替可测指标。",
        },
        {
            "day": "D5",
            "title": "标出证据缺口",
            "task": "列出仍为未提供的转化、受众或流量数据；能补充官方导出或明确来源时再纳入。",
        },
        {"day": "D6", "title": "做第二次小实验", "task": second_change},
        {
            "day": "D7",
            "title": "按同一口径复盘",
            "task": (
                f"重新使用相同周期的数据，对照实验前基线；{check} "
                "只有补齐转化数据后，才把咨询入口列为待验证假设。"
            ),
        },
    ]
    return "7 天做一轮有证据的改进实验", days


def build_actions(data: dict[str, Any], ranked: list[dict[str, Any]]) -> dict[str, Any]:
    moves: list[dict[str, Any]] = []
    for index, dim in enumerate(ranked[:3], start=1):
        move = action_copy(dim["id"], data, dim)
        move["rank"] = index
        move["impact"] = "最高杠杆" if index == 1 else "第二优先" if index == 2 else "第三优先"
        moves.append(move)

    keyword = str((data.get("actions") or {}).get("offer_keyword") or "诊断")
    target = number((data.get("metrics", {}).get("qualified_leads") or {}).get("target"))
    if target is None:
        target = number((data.get("actions") or {}).get("target_leads"))
    conversion_scored = any(dim["id"] == "conversion" for dim in ranked)
    consultation_ready = conversion_scored and target is not None and target > 0
    if not consultation_ready:
        headline, days = experiment_plan(moves)
        return {
            "headline": headline,
            "priority_moves": moves,
            "days": days,
        }

    target_clause = (
        f"下一阶段总目标保持 {target:.0f} 条有效咨询"
        if target is not None
        else "先建立可追踪的有效咨询口径"
    )
    days = [
        {"day": "D1", "title": "锁住有效内容", "task": "选出互动和咨询表现最好的 3 条内容，不改已经有效的选题与结构。"},
        {"day": "D2", "title": "统一主页理由", "task": "重写简介和 3 条置顶，让结果、适合人群与下一步只保留一个焦点。"},
        {"day": "D3", "title": "改第一条行动出口", "task": f"重写第一条高意向内容结尾，统一使用评论「{keyword}」作为入口。"},
        {"day": "D4", "title": "发布一条结果案例", "task": "用真实过程与可验证细节说明方法，结尾重复同一个行动入口。"},
        {"day": "D5", "title": "接住关键词", "task": f"准备「{keyword}」后的第一条回复，问清目标、现状和希望解决的问题。"},
        {"day": "D6", "title": "复制第二条承接", "task": "在另一条搜索型内容上做同样改动，保留发布时间与来源记录。"},
        {"day": "D7", "title": "看咨询不看热闹", "task": f"对照 7 天前后转化；{target_clause}，并记录哪项改动生效。"},
    ]
    return {
        "headline": "7 天把流量接成咨询",
        "priority_moves": moves,
        "days": days,
    }


def default_narrative_copy(
    dimensions: list[dict[str, Any]],
    issues: list[dict[str, str]],
    total: int | None,
    quality: dict[str, Any],
) -> dict[str, Any]:
    scored = sorted(
        (item for item in dimensions if item.get("score") is not None),
        key=lambda item: item["score"],
    )
    if not scored:
        return {
            "headline": "关键数据不足，先完成初诊采集",
            "executive_summary": "当前数据缺少完整指标或可靠参考，无法给出负责任的综合评分。已收到的数字会保留并标注来源，缺失项不会按零代替。",
            "bottleneck_explanation": "先补齐统计周期、内容表现和经营目标；涉及后台的转化、受众与流量结构，需要号主授权或导入官方报表。",
            "watchouts": [
                "不要把缺失值当成零，也不要用未经核实的行业数字填空。",
                "公开数据只能支持初步观察，不能替代号主授权后的经营数据。",
                quality.get("detail", "请核对数据来源与统计周期。"),
            ],
        }

    weakest = scored[0]
    leader = scored[-1]
    primary = issues[0] if issues else {}
    scores_text = "、".join(f"{item['name']} {item['score']} 分" for item in scored)
    primary_title = str(primary.get("title") or f"{weakest['name']}是当前最明确的短板")
    primary_decision = str(primary.get("decision") or f"先处理{weakest['name']}")
    primary_because = str(primary.get("because") or weakest.get("summary") or "")

    if leader["score"] >= 80 and weakest["score"] < 60 and leader["id"] != weakest["id"]:
        headline = f"{leader['name']}很强，但{weakest['name']}拖了后腿"
    elif leader["score"] >= 75 and weakest["score"] < 65 and leader["id"] != weakest["id"]:
        headline = f"{leader['name']}更稳，{weakest['name']}是当前短板"
    else:
        headline = primary_title

    if total is None:
        executive_summary = (
            f"当前有 {len(scored)} 个维度可评分：{scores_text}。{primary_because}"
            "其余维度数据未完整提供，暂不计算综合总分，也不会按零代替。"
        )
        watchouts = [
            f"先处理{weakest['name']}，不要同时推翻已经有效的部分。",
            "缺失维度不会按零参与评分，也不使用未经核实的行业数字补位。",
            quality.get("detail", "请核对数据来源与统计周期。"),
        ]
    else:
        executive_summary = f"综合得分 {total} 分。可评分维度为：{scores_text}。{primary_because}"
        heuristic_names = [
            item["name"]
            for item in scored
            if str(item.get("score_method") or "").startswith("heuristic")
        ]
        if heuristic_names:
            executive_summary += (
                f"其中{'、'.join(heuristic_names)}使用观势台启发式评分，不代表抖音官方百分位或行业基准。"
            )
        watchouts = [
            f"先处理{weakest['name']}，每次只改一个环节并保留来源。",
            (
                "启发式评分只用于统一比较和行动排序，下一周期仍要用同一口径复查。"
                if heuristic_names
                else "下一周期用同一口径复查，确认变化来自本次调整。"
            ),
            quality.get("detail", "请核对数据来源与统计周期。"),
        ]

    return {
        "headline": headline,
        "executive_summary": executive_summary,
        "bottleneck_explanation": f"{primary_decision}。{primary_because}",
        "watchouts": watchouts,
    }


def build_report(
    data: dict[str, Any],
    narrative_override: dict[str, Any] | None = None,
) -> dict[str, Any]:
    account = data.get("account") or {}
    quality = data.get("data_quality") or {}
    metrics = data.get("metrics") or {}
    dimensions = make_dimensions(data)
    scored = [item for item in dimensions if item["score"] is not None]
    available_weight = sum(item["weight"] for item in scored)
    total = (
        round(sum(item["score"] * item["weight"] for item in scored) / available_weight)
        if available_weight >= 0.5
        else None
    )
    heuristic_dimensions = [
        item["name"]
        for item in dimensions
        if str(item.get("score_method") or "").startswith("heuristic")
    ]
    partial = len(scored) != len(dimensions) or bool(heuristic_dimensions)
    include_heuristic = bool(heuristic_dimensions)

    previous = number(account.get("previous_score"))
    delta = round(total - previous, 1) if total is not None and previous is not None else None
    grade = (
        "增长标杆" if total is not None and total >= 85
        else "稳健增长" if total is not None and total >= 75
        else "势能充足" if total is not None and total >= 65
        else "优先修复" if total is not None
        else "数据待补"
    )
    ranked = sorted(scored, key=lambda item: (item["score"], item["weight"]), reverse=False)
    issues = [issue_copy(item) for item in ranked]

    views_block = metrics.get("views") or {}
    followers_block = metrics.get("followers") or {}
    conversion_block = metrics.get("lead_conversion_rate") or {}
    views_value = number(views_block.get("value"))
    views_previous = number(views_block.get("previous"))
    views_change = (views_value - views_previous) / views_previous if views_value is not None and views_previous else None
    new_followers = (
        number(followers_block.get("current")) - number(followers_block.get("start"))
        if number(followers_block.get("current")) is not None and number(followers_block.get("start")) is not None
        else None
    )
    conversion_value = number(conversion_block.get("value"))

    evidence = [
        {
            "label": "周期播放",
            "value": display_value(views_value, "count"),
            "detail": (
                f"环比 {'+' if views_change >= 0 else ''}{views_change:.1%}"
                if views_change is not None else "上期数据未提供"
            ),
            "tone": "good" if views_change is not None and views_change > 0 else "near",
        },
        {
            "label": "咨询转化率",
            "value": display_value(conversion_value, "ratio"),
            "detail": reference_text(conversion_block).split(" · ")[0],
            "tone": (
                "missing"
                if conversion_value is None
                else "risk"
                if number(conversion_block.get("benchmark")) is not None
                and conversion_value < number(conversion_block.get("benchmark"))
                else "near"
                if number(conversion_block.get("benchmark")) is None
                else "good"
            ),
        },
        {
            "label": "净增关注",
            "value": f"+{new_followers:,.0f}" if new_followers is not None and new_followers >= 0 else display_value(new_followers, "count"),
            "detail": (
                f"增长率 {(new_followers / number(followers_block.get('start'))):.1%}"
                if new_followers is not None and number(followers_block.get("start")) else "期初数据未提供"
            ),
            "tone": "missing" if new_followers is None else "good" if new_followers > 0 else "risk",
        },
    ]

    funnel_values = [
        ("内容曝光", views_value),
        ("主页访问", number((metrics.get("profile_visits") or {}).get("value"))),
        ("新增关注", new_followers),
        ("有效咨询", number((metrics.get("qualified_leads") or {}).get("value"))),
    ]
    funnel = []
    previous_value: float | None = None
    for label, value in funnel_values:
        if value is None or not views_value:
            funnel.append({"label": label, "value": None, "display": "未提供", "from_previous": None, "step_rate": "—"})
            previous_value = value
            continue
        step_rate = value / previous_value if previous_value else None
        funnel.append(
            {
                "label": label,
                "value": value,
                "display": compact_count(value),
                "from_start": round(value / views_value, 4),
                "from_previous": round(step_rate, 4) if step_rate is not None else None,
                "step_rate": f"{step_rate:.1%}" if step_rate is not None else "100%",
            }
        )
        previous_value = value

    benchmarks = []
    for dim in dimensions:
        for item in dim["components"]:
            if item["score"] is None or not item["reference"].startswith("参考"):
                continue
            benchmarks.append(
                {
                    "dimension": dim["name"],
                    "label": item["name"],
                    "value": item["display"],
                    "reference": item["reference"],
                    "score": item["score"],
                    "tone": item["tone"],
                }
            )

    default_narrative = default_narrative_copy(dimensions, issues, total, quality)
    narrative = deepcopy(default_narrative)
    if narrative_override:
        for key in default_narrative:
            if key in narrative_override:
                narrative[key] = narrative_override[key]
        narrative["author"] = (
            "AI 解释层 · 示例文案"
            if quality.get("mode") == "synthetic_demo"
            else "AI 解释层 · 证据约束文案"
        )
    else:
        narrative["author"] = "规则引擎"

    sources = quality.get("sources") if isinstance(quality.get("sources"), list) else []
    captured_at = sources[0].get("captured_at") if sources and isinstance(sources[0], dict) else ""
    traffic_sources = [
        {"label": item.get("label", "未命名"), "share": number(item.get("share")), "tone": item.get("tone", "muted")}
        for item in (data.get("traffic") or {}).get("sources", [])
        if isinstance(item, dict)
    ]

    report = {
        "schema_version": 1,
        "meta": {
            "product_name": "观势台",
            "report_id": account.get("report_id", "UNSPECIFIED"),
            "generated_at": captured_at,
            "platform": account.get("platform", "未指定平台"),
            "platform_code": account.get("platform_code", ""),
            "industry": account.get("industry", "未指定行业"),
            "period_start": account.get("period_start"),
            "period_end": account.get("period_end"),
            "data_mode": quality.get("mode", "unspecified"),
            "data_label": quality.get("label", "来源未标注"),
            "data_detail": quality.get("detail", "该报告尚未记录完整数据来源。"),
            "sources": sources,
            "benchmark": (data.get("audience") or {}).get("benchmark", {}),
            "partial": partial,
            "scored_dimensions": len(scored),
            "total_dimensions": len(dimensions),
            "heuristic_dimensions": heuristic_dimensions,
            "scoring_note": (
                "总分包含观势台启发式评分："
                + "、".join(heuristic_dimensions)
                + "；启发式评分不代表抖音官方百分位或行业基准。"
                if heuristic_dimensions
                else "各维度使用平台百分位、明确参考基准或目标值计算。"
            ),
            "partial_note": (
                f"当前只有 {available_weight:.0%} 的评分权重具备可比较数据，暂不生成综合评分；缺失项不会按零处理。"
                if partial and total is None and scored
                else "关键数据不足，暂不生成综合评分；缺失项不会按零处理。"
                if partial and total is None
                else (
                    "总分包含观势台启发式评分（"
                    + "、".join(heuristic_dimensions)
                    + "）；启发式不代表平台官方或行业基准。"
                )
                if partial and include_heuristic
                else "部分维度缺少数据，总分按可用权重计算。"
                if partial
                else "六个维度均具备评分所需数据。"
            ),
        },
        "account": deepcopy(account),
        "score": {
            "total": total,
            "previous": previous,
            "delta": delta,
            "grade": grade,
            "max": 100,
            "partial": partial,
            "includes_heuristic": include_heuristic,
            "scored_dimensions": len(scored),
        },
        "headline": narrative["headline"],
        "executive_summary": narrative["executive_summary"],
        "bottleneck_explanation": narrative["bottleneck_explanation"],
        "watchouts": narrative["watchouts"],
        "narrative_author": narrative.get("author", "规则引擎"),
        "dimensions": dimensions,
        "evidence": evidence,
        "issues": issues,
        "funnel": funnel,
        "funnel_note": (
            "逐级转化只描述演示流程中的数据关系，不等同于平台归因模型。"
            if quality.get("mode") == "synthetic_demo"
            else "逐级转化只描述当前可见页面的数据关系，不等同于平台归因模型；未提供环节留空。"
        ),
        "traffic": {"sources": traffic_sources, "note": (data.get("traffic") or {}).get("note", "")},
        "audience": deepcopy(data.get("audience") or {}),
        "trend": deepcopy(data.get("trend") or []),
        "daily_trend": deepcopy(data.get("daily_trend") or []),
        "content_highlights": deepcopy(data.get("content_highlights") or []),
        "work_analyses": deepcopy(data.get("work_analyses") or []),
        "capture_summary": deepcopy(data.get("capture_summary") or {}),
        "benchmarks": benchmarks,
        "benchmark_label": "合成参考基准" if quality.get("mode") == "synthetic_demo" else "参考数据",
        "actions": build_actions(data, ranked),
        "sources": sources,
    }
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="normalized account JSON")
    parser.add_argument("--output", type=Path, default=Path("diagnosis.json"), help="report JSON path")
    parser.add_argument("--narrative", type=Path, help="optional evidence-bounded narrative JSON")
    args = parser.parse_args()

    data = load_json(args.input)
    narrative = load_json(args.narrative) if args.narrative else None
    report = build_report(data, narrative)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("w", encoding="utf-8", newline="\n") as handle:
        json.dump(report, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
    print(f"Wrote {args.output} — score {report['score']['total']} ({report['score']['grade']})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
