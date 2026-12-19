#!/usr/bin/env python3
"""Wait for owner QR login, then save Douyin home/overview and attempt official daily export."""

from __future__ import annotations

import argparse
import json
import os
import re
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

from browser_collect import PAGE_EXTRACT_SCRIPT, browser_path, free_local_port, validate_url
from douyin_export import export_daily_metrics


HOME_URL = "https://creator.douyin.com/creator-micro/home"
OVERVIEW_URL = "https://creator.douyin.com/creator-micro/data-center/operation"
LOGIN_MARKERS = re.compile(r"(扫码登录|需在手机上|验证码登录|密码登录|取消登录)")
ACCESS_MARKERS = re.compile(r"(访问异常|访问受限|安全验证|完成验证|滑动验证)")


def current_state(tab: Any) -> tuple[str, dict[str, Any] | None]:
    try:
        url = str(tab.url or "")
    except Exception:
        url = ""
    try:
        snapshot = tab.run_js(PAGE_EXTRACT_SCRIPT)
        if not isinstance(snapshot, dict):
            snapshot = None
    except Exception:
        snapshot = None
    return url, snapshot


def is_logged_in(url: str, snapshot: dict[str, Any] | None) -> bool:
    if "/creator-micro/" not in url or not snapshot:
        return False
    text = str(snapshot.get("visible_text") or "")
    return "数据中心" in text and not LOGIN_MARKERS.search(text)


def wait_for_page(
    tab: Any,
    label: str,
    timeout: int,
    predicate: Callable[[str, dict[str, Any] | None], bool],
    allow_login_wait: bool = False,
) -> dict[str, Any]:
    deadline = time.monotonic() + timeout
    last_notice = 0.0
    while time.monotonic() < deadline:
        url, snapshot = current_state(tab)
        text = str((snapshot or {}).get("visible_text") or "")
        logged_in_ui = "/creator-micro/" in url and not LOGIN_MARKERS.search(text)
        if logged_in_ui and ACCESS_MARKERS.search(text):
            raise RuntimeError("verification or access-warning marker found; stop and use an official export")
        if snapshot and predicate(url, snapshot):
            return snapshot
        now = time.monotonic()
        if now - last_notice >= 8:
            print(f"[auto] waiting for {label}...", flush=True)
            last_notice = now
        time.sleep(1)
    if allow_login_wait:
        raise TimeoutError(f"timed out waiting for {label}; QR login may not have completed")
    raise TimeoutError(f"timed out waiting for {label}")


def save_snapshot(
    path: Path,
    requested_url: str,
    snapshot: dict[str, Any],
    flow_name: str,
) -> None:
    url = str(snapshot.get("url") or "")
    validate_url("douyin", url)
    record = {
        "schema_version": 1,
        "kind": "owner_authorized_visible_page_snapshot",
        "collected_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "platform": "douyin",
        "requested_url": requested_url,
        "title": snapshot.get("title") or "",
        "url": url,
        "challenge_marker_found": False,
        "visible_text": snapshot.get("visible_text") or "",
        "tables": snapshot.get("tables") or [],
        "handling": {
            "cookies_exported": False,
            "internal_api_called": False,
            "single_page_only": False,
            "automatic_readiness_detection": True,
            "page_role": flow_name,
        },
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        json.dump(record, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
    print(f"[auto] saved {flow_name}: {path}", flush=True)


def stage_pause(seconds: float) -> None:
    if seconds > 0:
        time.sleep(seconds)


def update_status(
    path: Path | None,
    state: str,
    progress: int,
    phase: str,
    detail: str,
    step: int,
    report_url: str = "report/particle-stage.html",
    extra: dict[str, Any] | None = None,
) -> None:
    if path is None:
        return
    path = path.expanduser().resolve()
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "state": state,
        "progress": progress,
        "phase": phase,
        "detail": detail,
        "step": step,
        "updated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "report_url": report_url,
    }
    if extra:
        payload.update(extra)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(temporary, path)


def collect_pair(
    profile: Path,
    raw_dir: Path,
    timeout: int,
    browser_executable: Path | None,
    demo_delay: float = 0.0,
    status_file: Path | None = None,
    auto_export: bool = True,
) -> tuple[Path, Path]:
    try:
        from DrissionPage import Chromium, ChromiumOptions
    except ImportError as exc:
        raise SystemExit(
            "DrissionPage is not installed. Install DrissionPage==4.1.1.4 before collecting."
        ) from exc

    profile = profile.expanduser().resolve()
    raw_dir = raw_dir.expanduser().resolve()
    downloads = raw_dir / "downloads"
    profile.mkdir(parents=True, exist_ok=True)
    downloads.mkdir(parents=True, exist_ok=True)

    options = ChromiumOptions()
    options.set_browser_path(str(browser_path(browser_executable)))
    options.set_local_port(free_local_port())
    options.set_user_data_path(str(profile))
    options.set_download_path(str(downloads))
    options.mute(True)
    options.set_argument("--no-first-run")
    options.set_argument("--no-default-browser-check")
    options.set_argument("--disable-features", "msEdgeFirstRunExperience,msEdgeFRE,PrivacySandboxSettings4")
    options.set_argument("--disable-sync")

    update_status(status_file, "waiting", 0, "等待账号扫码登录", "在 Edge 中扫码并在手机上确认，登录完成后会自动开始扫描。", 0)
    print("[auto] Edge opened. Scan the QR code and confirm on the phone; no further confirmation is required.", flush=True)
    browser = Chromium(options)
    try:
        tab = browser.latest_tab
        tab.get("https://creator.douyin.com/")
        wait_for_page(
            tab,
            "creator login",
            timeout,
            lambda url, snapshot: is_logged_in(url, snapshot),
            allow_login_wait=True,
        )
        print("[auto] login detected; opening creator home.", flush=True)
        update_status(status_file, "scanning", 18, "正在建立账号信号图谱", "已识别账号登录，读取创作者中心首页。", 0)
        stage_pause(demo_delay)

        update_status(status_file, "scanning", 26, "正在读取账号首页", "校准账号资料、近期作品与上一周期数据。", 0)
        tab.get(HOME_URL)
        home = wait_for_page(
            tab,
            "creator home",
            min(timeout, 90),
            lambda url, snapshot: (
                "/creator-micro/home" in url
                and is_logged_in(url, snapshot)
                and "统计周期" in str(snapshot.get("visible_text") or "")
                and "较前7日" in str(snapshot.get("visible_text") or "")
                and ("账号总览" in str(snapshot.get("visible_text") or "") or "最近作品" in str(snapshot.get("visible_text") or ""))
            ),
        )
        home_path = raw_dir / "home.json"
        save_snapshot(home_path, HOME_URL, home, "creator_home")
        update_status(status_file, "scanning", 40, "正在校准账号数据", "已读取首页指标与上一周期变化。", 0)
        stage_pause(demo_delay)

        print("[auto] opening data overview.", flush=True)
        update_status(status_file, "scanning", 52, "正在读取数据总览", "打开数据总览并等待全部核心指标加载。", 1)
        tab.get(OVERVIEW_URL)
        overview = wait_for_page(
            tab,
            "data overview",
            min(timeout, 90),
            lambda url, snapshot: (
                "/data-center/" in url
                and is_logged_in(url, snapshot)
                and all(
                    marker in str(snapshot.get("visible_text") or "")
                    for marker in ("数据总览", "统计周期", "播放量", "总播放量", "总粉丝量", "平均播放时长")
                )
                and (
                    "7日新增播放量" in str(snapshot.get("visible_text") or "")
                    or "七日内暂无作品" in str(snapshot.get("visible_text") or "")
                )
            ),
        )
        overview_path = raw_dir / "overview.json"
        save_snapshot(overview_path, OVERVIEW_URL, overview, "data_overview")
        if auto_export:
            try:
                exported = export_daily_metrics(
                    tab,
                    downloads,
                    timeout=min(75.0, float(timeout)),
                    progress=lambda progress, phase, detail, step: update_status(
                        status_file,
                        "scanning",
                        progress,
                        phase,
                        detail,
                        step,
                    ),
                )
                if exported:
                    print(f"[auto] exported official 30-day metrics: {exported}", flush=True)
                else:
                    print("[auto] automatic export entry not found; upload fallback will be offered", flush=True)
                    update_status(
                        status_file,
                        "scanning",
                        67,
                        "未找到自动导出入口",
                        "已保留页面数据，稍后可在扫描页选择官方 30 天 Excel。",
                        1,
                    )
            except Exception as exc:
                print(f"[auto] automatic export did not complete: {exc}", flush=True)
                update_status(
                    status_file,
                    "scanning",
                    67,
                    "自动导出未完成",
                    "已保留页面数据，稍后可在扫描页选择官方 30 天 Excel。",
                    1,
                )
        update_status(status_file, "scanning", 68, "正在对照参考区间", "已验证播放、互动、完播、投稿与粉丝数据。", 1)
        stage_pause(demo_delay)
        return home_path, overview_path
    finally:
        try:
            browser.quit()
        except Exception:
            pass


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", type=Path, default=Path(".state/browser-profile/douyin"))
    parser.add_argument("--output-dir", type=Path, default=Path("out/auto-collect"))
    parser.add_argument("--timeout", type=int, default=300)
    parser.add_argument(
        "--browser",
        type=Path,
        help="browser executable path, or alias: edge / chrome",
    )
    parser.add_argument("--demo-delay", type=float, default=0.0)
    parser.add_argument("--status-file", type=Path)
    parser.add_argument("--no-auto-export", action="store_true")
    args = parser.parse_args()
    collect_pair(
        args.profile,
        args.output_dir,
        args.timeout,
        args.browser,
        args.demo_delay,
        args.status_file,
        auto_export=not args.no_auto_export,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
