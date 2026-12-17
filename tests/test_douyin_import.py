from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

from openpyxl import Workbook


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from import_douyin_daily import (  # noqa: E402
    COLUMN_MAP,
    is_missing,
    load_rows,
    parse_count,
    parse_ratio,
    parse_seconds,
)


class DouyinDailyParserTests(unittest.TestCase):
    def test_missing_markers_are_none_for_all_parsers(self) -> None:
        markers = [None, "", " ", "-", "--", "—", "–", "/", "N/A", "n/a", "#N/A"]
        for marker in markers:
            with self.subTest(marker=marker):
                self.assertTrue(is_missing(marker))
                self.assertIsNone(parse_count(marker))
                self.assertIsNone(parse_ratio(marker))
                self.assertIsNone(parse_seconds(marker))

    def test_zero_and_valid_values_are_preserved(self) -> None:
        self.assertFalse(is_missing(0))
        self.assertEqual(parse_count(0), 0)
        self.assertEqual(parse_count("1.2万"), 12000)
        self.assertEqual(parse_count("1亿"), 100000000)
        self.assertEqual(parse_count("1,234"), 1234)
        self.assertEqual(parse_ratio("12.5%"), 0.125)
        self.assertEqual(parse_ratio(0), 0.0)
        self.assertEqual(parse_seconds("11.22s"), 11.22)
        self.assertEqual(parse_seconds("0"), 0.0)

    def test_workbook_with_official_missing_markers_loads_as_null(self) -> None:
        headers = list(COLUMN_MAP)
        rows = [
            [
                "2026-01-01",
                1,
                "1.2万",
                0,
                "1,234",
                "N/A",
                "-",
                "—",
                "/",
                "--",
            ],
            [
                "2026-01-02",
                0,
                "80",
                3,
                1,
                2,
                "12.5%",
                "40%",
                0.21,
                "11.22s",
            ],
            ["2026-01-03", 1, 0, 0, 0, 0, 0, 0, 0, 0],
            ["2026-01-04", 1, 1, None, None, "", "N/A", "n/a", "#N/A", "-"],
            ["2026-01-05", 1, 2, 1, 1, 1, "0%", "0%", "0%", "5s"],
            ["2026-01-06", 1, 3, 2, 2, 2, "20%", "30%", "40%", "6.5s"],
            ["2026-01-07", 1, 4, 3, 3, 3, "30%", "40%", "50%", "7s"],
        ]
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "official-short-video-metrics.xlsx"
            workbook = Workbook()
            sheet = workbook.active
            sheet.append(headers)
            for row in rows:
                sheet.append(row)
            workbook.save(path)
            workbook.close()

            parsed = load_rows(path)

        self.assertEqual(len(parsed), 7)
        first = parsed[0]
        self.assertEqual(first["date"], "2026-01-01")
        self.assertEqual(first["posts"], 1)
        self.assertEqual(first["views"], 12000)
        self.assertEqual(first["likes"], 0)
        self.assertEqual(first["shares"], 1234)
        self.assertIsNone(first["comments"])
        self.assertIsNone(first["five_second_completion_rate"])
        self.assertIsNone(first["two_second_bounce_rate"])
        self.assertIsNone(first["cover_click_rate"])
        self.assertIsNone(first["average_watch_seconds"])

        second = parsed[1]
        self.assertEqual(second["five_second_completion_rate"], 0.125)
        self.assertEqual(second["two_second_bounce_rate"], 0.4)
        self.assertEqual(second["cover_click_rate"], 0.21)
        self.assertEqual(second["average_watch_seconds"], 11.22)
        self.assertEqual(parsed[2]["views"], 0)


if __name__ == "__main__":
    unittest.main()
