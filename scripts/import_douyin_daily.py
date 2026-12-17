#!/usr/bin/env python3
"""Merge official Douyin short-video daily metric export into normalized account JSON."""

from __future__ import annotations

import argparse
import json
import re
from copy import deepcopy
from datetime import date, datetime
from pathlib import Path
from typing import Any


COLUMN_MAP = {
    "日期": "date",
    "投稿量": "posts",
    "总播放量": "views",
    "总点赞量": "likes",
    "总分享量": "shares",
    "总评论量": "comments",
    "5秒完播率": "five_second_completion_rate",
    "2秒跳出率": "two_second_bounce_rate",
    "封面点击率": "cover_click_rate",
    "平均播放时长": "average_watch_seconds",
}

MISSING_MARKERS = {"-", "--", "—", "–", "/", "N/A", "n/a", "#N/A"}


def is_missing(value: Any) -> bool:
    if value is None:
        return True
    if isinstance(value, str):
        stripped = value.strip()
        return stripped == "" or stripped in MISSING_MARKERS
    return False


def parse_count(value: Any) -> int | None:
    if is_missing(value):
        return None
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return int(round(value))
    text = str(value).replace(",", "").strip()
    if text.endswith("万"):
        return round(float(text[:-1]) * 10000)
    if text.endswith("亿"):
        return round(float(text[:-1]) * 100000000)
    return int(float(text))


def parse_ratio(value: Any) -> float | None:
    if is_missing(value):
        return None
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return round(float(value), 6)
    text = str(value).strip()
    if text.endswith("%"):
        return round(float(text[:-1]) / 100, 6)
    return round(float(text), 6)


def parse_seconds(value: Any) -> float | None:
    if is_missing(value):
        return None
    match = re.search(r"-?\d+(?:\.\d+)?", str(value))
    return round(float(match.group(0)), 4) if match else None


def parse_date(value: Any) -> str:
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    match = re.search(r"(\d{4})[-/.年](\d{1,2})[-/.月](\d{1,2})", str(value))
    if not match:
        raise ValueError(f"unrecognized date: {value!r}")
    year, month, day = (int(part) for part in match.groups())
    return date(year, month, day).isoformat()


def load_rows(path: Path) -> list[dict[str, Any]]:
    try:
        from openpyxl import load_workbook
    except ImportError as exc:
        raise SystemExit("openpyxl is required to import the official Excel export") from exc

    workbook = load_workbook(path, read_only=True, data_only=True)
    try:
        sheet = workbook.active
        values = sheet.iter_rows(values_only=True)
        headers = [str(value).strip() if value is not None else "" for value in next(values)]
        missing = [header for header in COLUMN_MAP if header not in headers]
        if missing:
            raise ValueError("official export is missing columns: " + ", ".join(missing))
        indexes = {COLUMN_MAP[header]: headers.index(header) for header in COLUMN_MAP}
        rows: list[dict[str, Any]] = []
        for raw in values:
            if is_missing(raw[indexes["date"]]):
                continue
            rows.append(
                {
                    "date": parse_date(raw[indexes["date"]]),
                    "posts": parse_count(raw[indexes["posts"]]),
                    "views": parse_count(raw[indexes["views"]]),
                    "likes": parse_count(raw[indexes["likes"]]),
                    "shares": parse_count(raw[indexes["shares"]]),
                    "comments": parse_count(raw[indexes["comments"]]),
                    "five_second_completion_rate": parse_ratio(raw[indexes["five_second_completion_rate"]]),
                    "two_second_bounce_rate": parse_ratio(raw[indexes["two_second_bounce_rate"]]),
                    "cover_click_rate": parse_ratio(raw[indexes["cover_click_rate"]]),
                    "average_watch_seconds": parse_seconds(raw[indexes["average_watch_seconds"]]),
                }
            )
    finally:
        workbook.close()
    rows.sort(key=lambda item: item["date"])
    if len(rows) < 7:
        raise ValueError(f"daily export contains only {len(rows)} rows; at least 7 are required")
    dates = [row["date"] for row in rows]
    if len(set(dates)) != len(dates):
        raise ValueError("daily export contains duplicate dates")
    return rows


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--account", type=Path, required=True)
    parser.add_argument("--export", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    account = json.loads(args.account.read_text(encoding="utf-8"))
    rows = load_rows(args.export)
    updated = deepcopy(account)
    updated["daily_trend"] = rows
    quality = updated.setdefault("data_quality", {})
    sources = quality.setdefault("sources", [])
    source_name = f"官方导出：{args.export.name}"
    if not any(item.get("name") == source_name for item in sources):
        sources.append(
            {
                "name": source_name,
                "type": "owner_export",
                "captured_at": datetime.fromtimestamp(args.export.stat().st_mtime).astimezone().isoformat(timespec="seconds"),
                "file": str(args.export),
            }
        )
    quality["daily_export"] = {
        "file": str(args.export),
        "date_start": rows[0]["date"],
        "date_end": rows[-1]["date"],
        "row_count": len(rows),
        "fields": list(rows[0].keys()),
        "note": "官方导出包含每日播放、投稿、互动与秒级指标，不包含每日新增粉丝或有效咨询。",
    }
    detail = str(quality.get("detail") or "")
    suffix = (
        f" 逐日播放、点赞和评论来自官方导出《{args.export.name}》，"
        f"覆盖 {rows[0]['date']} 至 {rows[-1]['date']}，共 {len(rows)} 天。"
    )
    if suffix not in detail:
        quality["detail"] = detail.rstrip() + suffix

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(updated, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(
        f"Wrote {args.output} — {len(rows)} official daily rows "
        f"({rows[0]['date']} to {rows[-1]['date']})"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
