"""Use the signed-in Douyin creator overview to export official 30-day video metrics."""

from __future__ import annotations

import json
import shutil
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

from import_douyin_daily import load_rows


ProgressCallback = Callable[[int, str, str, int], None]


def _leaf_control_state(tab: Any, label: str) -> list[dict[str, str]]:
    raw = tab.run_js(
        """
        const label = arguments[0];
        const clean = (value) => (value || '').replace(/\\s+/g, ' ').trim();
        return JSON.stringify(
          Array.from(document.querySelectorAll('*'))
            .filter((element) =>
              clean(element.innerText || element.textContent) === label
              && !Array.from(element.children).some(
                (child) => clean(child.innerText || child.textContent) === label
              )
            )
            .map((element) => ({
              tag: element.tagName,
              class_name: String(element.className || ''),
              text: clean(element.innerText || element.textContent)
            }))
        );
        """,
        label,
    )
    if isinstance(raw, str):
        return json.loads(raw)
    return raw or []


def _click_first_exact_text(tab: Any, label: str) -> bool:
    raw = tab.run_js(
        """
        const label = arguments[0];
        const clean = (value) => (value || '').replace(/\\s+/g, ' ').trim();
        const target = Array.from(document.querySelectorAll('*')).find((element) =>
          clean(element.innerText || element.textContent) === label
          && !Array.from(element.children).some(
            (child) => clean(child.innerText || child.textContent) === label
          )
        );
        if (!target) return false;
        target.click();
        return true;
        """,
        label,
    )
    return bool(raw)


def _wait_for_30_day_selection(tab: Any, timeout: float = 10.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        controls = _leaf_control_state(tab, "近30天")
        if controls and any("checked" in item.get("class_name", "").lower() for item in controls):
            return True
        time.sleep(0.35)
    return False


def _new_xlsx_candidates(downloads: Path, started_at: float) -> list[Path]:
    folders = [downloads, Path.cwd(), Path.cwd() / "downloads"]
    found: list[Path] = []
    for folder in folders:
        if not folder.is_dir():
            continue
        for path in folder.glob("*.xlsx"):
            if not any(marker in path.name for marker in ("数据表现", "短视频", "全量指标")):
                continue
            try:
                if path.stat().st_mtime >= started_at - 2:
                    found.append(path.resolve())
            except OSError:
                continue
    unique: dict[str, Path] = {}
    for path in found:
        unique[str(path)] = path
    return sorted(unique.values(), key=lambda item: item.stat().st_mtime, reverse=True)


def _store_export(path: Path, downloads: Path) -> Path:
    downloads.mkdir(parents=True, exist_ok=True)
    resolved = path.resolve()
    try:
        resolved.relative_to(downloads.resolve())
        return resolved
    except ValueError:
        target = downloads / f"douyin-daily-{datetime.now().strftime('%Y%m%d-%H%M%S')}.xlsx"
        shutil.move(str(resolved), str(target))
        return target.resolve()


def export_daily_metrics(
    tab: Any,
    downloads: Path,
    timeout: float = 60.0,
    progress: ProgressCallback | None = None,
) -> Path | None:
    """Trigger the official 30-day video-data export and return a validated workbook.

    The caller must already be on the authorized Douyin data-overview page.
    Missing controls, a platform change, or a download failure return ``None`` so
    the caller can continue with already captured data instead of retrying around
    access controls.
    """

    downloads = downloads.expanduser().resolve()
    downloads.mkdir(parents=True, exist_ok=True)
    if progress:
        progress(62, "正在导出近30天作品数据", "已切换到作品数据，选择近30天官方口径。", 1)

    if not _click_first_exact_text(tab, "近30天"):
        return None
    if not _wait_for_30_day_selection(tab, timeout=min(10.0, timeout)):
        return None

    buttons = [
        element
        for element in tab.eles("tag:button")
        if (element.text or "").strip() == "导出数据"
    ]
    if not buttons:
        return None

    if progress:
        progress(65, "正在下载官方30天数据", "抖音后台正在生成《数据表现_短视频全量指标.xlsx》。", 1)
    tab.set.download_path(str(downloads))
    started_at = time.time()
    mission = buttons[0].click.to_download(save_path=str(downloads), timeout=min(20.0, timeout))
    if not mission:
        return None
    deadline = time.monotonic() + min(60.0, timeout)
    while not mission.is_done and time.monotonic() < deadline:
        time.sleep(0.2)
    if not mission.is_done:
        mission.cancel()
        return None
    final_path = mission.final_path

    candidate = Path(final_path).resolve() if final_path else None
    if not candidate or not candidate.is_file():
        candidates = _new_xlsx_candidates(downloads, started_at)
        candidate = candidates[0] if candidates else None
    if not candidate or not candidate.is_file():
        return None

    rows = load_rows(candidate)
    stored = _store_export(candidate, downloads)
    result = {
        "schema_version": 1,
        "source": "douyin_official_export",
        "file": str(stored),
        "row_count": len(rows),
        "date_start": rows[0]["date"],
        "date_end": rows[-1]["date"],
        "auto_exported": True,
    }
    (downloads / "export-result.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    if progress:
        progress(
            67,
            "30天官方数据已下载",
            f"已取得 {len(rows)} 天逐日指标，接下来会自动接入报告。",
            1,
        )
    return stored
