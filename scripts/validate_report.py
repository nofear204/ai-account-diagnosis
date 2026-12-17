#!/usr/bin/env python3
"""Validate provenance and ensure optional narrative numbers already exist in the report."""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any, Iterator


NUMBER_PATTERN = re.compile(r"(?<![A-Za-z])[+-]?\d[\d,]*(?:\.\d+)?%?")


def load_json(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as handle:
        value = json.load(handle)
    if not isinstance(value, dict):
        raise ValueError(f"{path} must contain a JSON object")
    return value


def walk(value: Any) -> Iterator[Any]:
    if isinstance(value, dict):
        for child in value.values():
            yield from walk(child)
    elif isinstance(value, list):
        for child in value:
            yield from walk(child)
    else:
        yield value


def normalize_token(token: str) -> str:
    return token.lstrip("+").replace(",", "")


def tokens_in_text(text: str) -> set[str]:
    return {normalize_token(match.group(0)) for match in NUMBER_PATTERN.finditer(text)}


def report_tokens(report: dict[str, Any]) -> set[str]:
    tokens: set[str] = set()
    for value in walk(report):
        if isinstance(value, bool) or value is None:
            continue
        if isinstance(value, (int, float)):
            tokens.update(tokens_in_text(str(value)))
        elif isinstance(value, str):
            tokens.update(tokens_in_text(value))
    return tokens


def validate(report: dict[str, Any], narrative_override: dict[str, Any] | None = None) -> list[str]:
    errors: list[str] = []
    required = ("meta", "account", "score", "dimensions", "evidence", "issues", "actions")
    for key in required:
        if key not in report:
            errors.append(f"report is missing required key: {key}")

    meta = report.get("meta") or {}
    if not meta.get("data_mode") or not meta.get("data_label"):
        errors.append("report must declare data_mode and a visible data_label")
    if not meta.get("period_start") or not meta.get("period_end"):
        errors.append("report must declare its reporting period")
    if not isinstance(report.get("sources"), list) or not report.get("sources"):
        errors.append("report must preserve at least one source record")

    score = report.get("score") or {}
    if score.get("total") is not None and not 0 <= score["total"] <= 100:
        errors.append("total score must be between 0 and 100")
    if score.get("partial") and not meta.get("partial_note"):
        errors.append("partial score must explain what data is missing")

    dimensions = report.get("dimensions") or []
    if len(dimensions) != 6:
        errors.append("report must expose all six diagnosis dimensions")
    for dim in dimensions:
        if dim.get("score") is None and dim.get("status") != "missing":
            errors.append(f"unscored dimension {dim.get('id')} must use status=missing")
        if dim.get("score") is not None and not 0 <= dim["score"] <= 100:
            errors.append(f"dimension {dim.get('id')} score is outside 0..100")

    if narrative_override:
        allowed = report_tokens(report)
        narrative_text = "\n".join(
            str(value) for key, value in narrative_override.items() if key != "watchouts"
        )
        narrative_text += "\n" + "\n".join(str(item) for item in narrative_override.get("watchouts", []))
        unknown = sorted(token for token in tokens_in_text(narrative_text) if token not in allowed)
        if unknown:
            errors.append("narrative introduces numbers not present in the diagnosis: " + ", ".join(unknown))
    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path, help="diagnosis JSON")
    parser.add_argument("--narrative", type=Path, help="optional narrative JSON to check")
    args = parser.parse_args()
    report = load_json(args.report)
    narrative = load_json(args.narrative) if args.narrative else None
    errors = validate(report, narrative)
    if errors:
        for error in errors:
            print(f"ERROR: {error}")
        return 1
    print(f"OK: {args.report} — provenance valid; {len(report.get('dimensions', []))} dimensions")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
