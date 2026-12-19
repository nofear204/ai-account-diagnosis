#!/usr/bin/env python3
"""Generate evidence-bounded AI narrative copy for an already-scored diagnosis."""

from __future__ import annotations

import argparse
import json
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

from config_store import resolve_llm_config
from validate_report import validate as validate_report_narrative


SYSTEM_PROMPT = """你是“观势台”的中文诊断编辑。
你只能解释输入 JSON 里已经存在的分数、证据、问题和行动，不得改变分数，不得编造数字、行业均值、同行案例、因果关系或平台归因。
凡是输入中没有的数字都不要写；缺失维度必须明确视为未提供，不能当成零或正常值。
凡 score_method 含 heuristic 或 proxy 的维度，必须称为“观势台启发式评分”或“转化承接代理评分”，不得写成抖音官方评分、同类作者百分位或行业基准；代理分不得写成真实转化率。
文案要像给非技术账号负责人看的直接建议，短、具体、可执行，不使用“赋能、抓手、闭环”等空话。
严格输出一个 JSON 对象，不要 Markdown，不要代码块，不要额外说明。
JSON 必须包含且只包含以下字段：
- headline：一句中文诊断标题，6–36 个汉字，点名当前最值得处理的问题或优势与短板的关系。
- executive_summary：70–180 个汉字，先说明可评分结果，再解释主要问题；只能引用输入里出现的数字。
- bottleneck_explanation：45–140 个汉字，说明为什么这是当前首要瓶颈，以及第一步动作方向。
- watchouts：2–4 条字符串，每条说明执行时需要注意的证据限制或动作边界。
如果输入标记 includes_heuristic，要明确说明总分包含启发式或代理评分，不代表平台官方或行业基准；如果确实存在缺失维度，再直接说明“当前有 X 个维度可评分”，不要写“关键数据不足”作为标题。
"""


REQUIRED_KEYS = (
    "headline",
    "executive_summary",
    "bottleneck_explanation",
    "watchouts",
)


def completion_endpoint(base_url: str) -> str:
    url = base_url.strip().rstrip("/")
    if not url:
        raise ValueError("LLM base URL is required")
    if url.endswith("/chat/completions"):
        return url
    if re.search(r"/v\d+$", url):
        return url + "/chat/completions"
    return url + "/v1/chat/completions"


def _compact_dimensions(report: dict[str, Any]) -> list[dict[str, Any]]:
    compact: list[dict[str, Any]] = []
    for dimension in report.get("dimensions") or []:
        if not isinstance(dimension, dict):
            continue
        components = []
        for component in dimension.get("components") or []:
            if not isinstance(component, dict):
                continue
            components.append(
                {
                    "name": component.get("name"),
                    "display": component.get("display"),
                    "reference": component.get("reference"),
                    "peer_note": component.get("peer_note"),
                    "score": component.get("score"),
                    "score_method": component.get("score_method"),
                    "source": component.get("source"),
                }
            )
        compact.append(
            {
                "id": dimension.get("id"),
                "name": dimension.get("name"),
                "score": dimension.get("score"),
                "status": dimension.get("status"),
                "status_label": dimension.get("status_label"),
                "score_method": dimension.get("score_method"),
                "score_method_label": dimension.get("score_method_label"),
                "summary": dimension.get("summary"),
                "components": components,
            }
        )
    return compact


def build_evidence_pack(report: dict[str, Any]) -> dict[str, Any]:
    """Keep only evidence relevant to wording; omit handles, raw snapshots, and credentials."""

    meta = report.get("meta") or {}
    account = report.get("account") or {}
    score = report.get("score") or {}
    return {
        "meta": {
            "platform": meta.get("platform"),
            "industry": meta.get("industry"),
            "period_start": meta.get("period_start"),
            "period_end": meta.get("period_end"),
            "data_mode": meta.get("data_mode"),
            "data_label": meta.get("data_label"),
            "data_detail": meta.get("data_detail"),
            "partial": meta.get("partial"),
            "partial_note": meta.get("partial_note"),
            "includes_heuristic": bool(score.get("includes_heuristic")),
            "heuristic_dimensions": meta.get("heuristic_dimensions") or [],
            "scoring_note": meta.get("scoring_note"),
        },
        "account_context": {
            "offer": account.get("offer"),
            "goal": account.get("goal"),
        },
        "score": {
            "total": score.get("total"),
            "grade": score.get("grade"),
            "partial": score.get("partial"),
            "includes_heuristic": score.get("includes_heuristic"),
        },
        "dimensions": _compact_dimensions(report),
        "evidence": report.get("evidence") or [],
        "issues": report.get("issues") or [],
        "funnel": report.get("funnel") or [],
        "daily_range": {
            "rows": len(report.get("daily_trend") or []),
            "first_date": (report.get("daily_trend") or [{}])[0].get("date"),
            "last_date": (report.get("daily_trend") or [{}])[-1].get("date"),
        },
        "actions": {
            "headline": (report.get("actions") or {}).get("headline"),
            "priority_moves": [
                {
                    "title": move.get("title"),
                    "evidence": move.get("evidence"),
                    "change": move.get("change"),
                    "check": move.get("check"),
                }
                for move in (report.get("actions") or {}).get("priority_moves") or []
                if isinstance(move, dict)
            ],
        },
        "sources": [
            {
                "name": source.get("name"),
                "type": source.get("type"),
                "captured_at": source.get("captured_at"),
            }
            for source in report.get("sources") or []
            if isinstance(source, dict)
        ],
    }


def parse_json_object(content: str) -> dict[str, Any]:
    text = content.strip()
    fenced = re.search(r"```(?:json)?\s*(\{.*\})\s*```", text, re.DOTALL | re.IGNORECASE)
    if fenced:
        text = fenced.group(1)
    else:
        start = text.find("{")
        end = text.rfind("}")
        if start >= 0 and end > start:
            text = text[start : end + 1]
    value = json.loads(text)
    if not isinstance(value, dict):
        raise ValueError("model response must be a JSON object")
    return value


def validate_narrative(report: dict[str, Any], narrative: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    for key in REQUIRED_KEYS:
        if key not in narrative:
            errors.append(f"missing narrative key: {key}")
    for key, low, high in (
        ("headline", 6, 44),
        ("executive_summary", 25, 260),
        ("bottleneck_explanation", 15, 220),
    ):
        value = narrative.get(key)
        if not isinstance(value, str) or not value.strip():
            errors.append(f"{key} must be a non-empty string")
        elif not low <= len(value.strip()) <= high:
            errors.append(f"{key} length must be {low}..{high} characters")
        elif "\n" in value.strip():
            errors.append(f"{key} must be a single paragraph")
    watchouts = narrative.get("watchouts")
    if not isinstance(watchouts, list) or not 2 <= len(watchouts) <= 4:
        errors.append("watchouts must contain 2..4 strings")
    elif any(not isinstance(item, str) or not item.strip() for item in watchouts):
        errors.append("every watchout must be a non-empty string")
    if not errors:
        cleaned = {
            "headline": narrative["headline"].strip(),
            "executive_summary": narrative["executive_summary"].strip(),
            "bottleneck_explanation": narrative["bottleneck_explanation"].strip(),
            "watchouts": [item.strip() for item in watchouts],
        }
        errors.extend(validate_report_narrative(report, cleaned))
    return errors


def _extract_content(payload: dict[str, Any]) -> str:
    choices = payload.get("choices")
    if not isinstance(choices, list) or not choices:
        raise ValueError("model response did not include choices")
    message = choices[0].get("message") if isinstance(choices[0], dict) else None
    content = message.get("content") if isinstance(message, dict) else None
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = [
            item.get("text", "")
            for item in content
            if isinstance(item, dict) and isinstance(item.get("text"), str)
        ]
        return "".join(parts)
    raise ValueError("model response did not include text content")


def request_completion(
    base_url: str,
    model: str,
    api_key: str | None,
    messages: list[dict[str, str]],
    timeout: float,
) -> str:
    endpoint = completion_endpoint(base_url)
    body = json.dumps(
        {
            "model": model,
            "messages": messages,
            "temperature": 0.2,
            "max_tokens": 1200,
        },
        ensure_ascii=False,
    ).encode("utf-8")
    headers = {"Content-Type": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    request = urllib.request.Request(endpoint, data=body, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read(800).decode("utf-8", errors="replace")
        raise RuntimeError(f"model endpoint returned HTTP {exc.code}: {detail}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"could not reach model endpoint: {exc.reason}") from exc
    return _extract_content(payload)


def generate_narrative(
    report: dict[str, Any],
    base_url: str,
    model: str,
    api_key: str | None,
    timeout: float = 60.0,
    max_retries: int = 2,
) -> dict[str, Any]:
    evidence_pack = build_evidence_pack(report)
    messages: list[dict[str, str]] = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {
            "role": "user",
            "content": "请基于下面这份已经完成计算的诊断证据写中文解读。只输出 JSON。\n"
            + json.dumps(evidence_pack, ensure_ascii=False, separators=(",", ":")),
        },
    ]
    last_errors: list[str] = []
    last_raw = ""
    for _attempt in range(max(1, max_retries + 1)):
        raw = request_completion(base_url, model, api_key, messages, timeout)
        last_raw = raw
        try:
            candidate = parse_json_object(raw)
        except Exception as exc:
            last_errors = [f"response was not valid JSON: {exc}"]
        else:
            cleaned = {
                "headline": candidate.get("headline"),
                "executive_summary": candidate.get("executive_summary"),
                "bottleneck_explanation": candidate.get("bottleneck_explanation"),
                "watchouts": candidate.get("watchouts"),
            }
            last_errors = validate_narrative(report, cleaned)
            if not last_errors:
                return {
                    "headline": cleaned["headline"].strip(),
                    "executive_summary": cleaned["executive_summary"].strip(),
                    "bottleneck_explanation": cleaned["bottleneck_explanation"].strip(),
                    "watchouts": [item.strip() for item in cleaned["watchouts"]],
                }
        messages.extend(
            [
                {"role": "assistant", "content": last_raw[:4000]},
                {
                    "role": "user",
                    "content": "上一次输出未通过证据校验："
                    + "；".join(last_errors)
                    + "。请修正后重新输出完整 JSON，禁止解释错误信息。",
                },
            ]
        )
    raise ValueError("model narrative failed validation: " + "; ".join(last_errors))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--diagnosis", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--base-url")
    parser.add_argument("--model")
    parser.add_argument("--api-key-env", default="AI_ACCOUNT_LLM_API_KEY")
    parser.add_argument("--timeout", type=float, default=60.0)
    parser.add_argument("--max-retries", type=int, default=2)
    args = parser.parse_args()

    report = json.loads(args.diagnosis.read_text(encoding="utf-8"))
    try:
        runtime = resolve_llm_config(
            base_url=args.base_url,
            model=args.model,
            api_key_env=args.api_key_env,
        )
        if not runtime.ready:
            raise ValueError(
                "AI model is not configured; run scripts/configure_llm.py once "
                "or pass --base-url and --model"
            )
        narrative = generate_narrative(
            report,
            runtime.base_url,
            runtime.model,
            runtime.api_key or None,
            timeout=args.timeout,
            max_retries=args.max_retries,
        )
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(narrative, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    print(f"Wrote {args.output} — evidence-validated AI narrative ({runtime.model})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
