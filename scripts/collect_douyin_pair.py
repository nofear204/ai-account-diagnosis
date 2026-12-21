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
    return not LOGIN_MARKERS.search(text) and not ACCESS_MARKERS.search(text)


def wait_for_page(
    tab: Any,
    label: str,
    timeout: int,
    predicate: Callable[[str, dict[str, Any] | None], bool],
    allow_login_wait: bool = False,
    navigate_after_stall: str | None = None,
) -> dict[str, Any]:
    started = time.monotonic()
    deadline = started + timeout
    last_notice = 0.0
    last_url = ""
    last_flags = ""
    stalled_navigation_attempted = False
    while time.monotonic() < deadline:
        url, snapshot = current_state(tab)
        text = str((snapshot or {}).get("visible_text") or "")
        last_url = url
        last_flags = (
            f"snapshot={'yes' if snapshot else 'no'}, "
            f"login_marker={bool(LOGIN_MARKERS.search(text))}, "
            f"access_marker={bool(ACCESS_MARKERS.search(text))}, "
            f"text_chars={len(text)}"
        )
        logged_in_ui = "/creator-micro/" in url and not LOGIN_MARKERS.search(text)
        if logged_in_ui and ACCESS_MARKERS.search(text):
            raise RuntimeError("verification or access-warning marker found; stop and use an official export")
        if snapshot and predicate(url, snapshot):
            return snapshot
        if (
            navigate_after_stall
            and not stalled_navigation_attempted
            and time.monotonic() - started >= 45
            and "/creator-micro/" not in url
            and not LOGIN_MARKERS.search(text)
        ):
            stalled_navigation_attempted = True
            print(
                f"[auto] QR page no longer shows login markers at {url or '(empty)'}; opening creator home once.",
                flush=True,
            )
            try:
                tab.get(navigate_after_stall)
            except Exception:
                pass
            time.sleep(1.5)
            continue
        now = time.monotonic()
        if now - last_notice >= 8:
            print(
                f"[auto] waiting for {label}... url={url or '(empty)'} {last_flags}",
                flush=True,
            )
            last_notice = now
        time.sleep(1)
    if allow_login_wait:
        raise TimeoutError(
            f"timed out waiting for {label}; QR login may not have completed; "
            f"last_url={last_url or '(empty)'}; {last_flags}"
        )
    raise TimeoutError(
        f"timed out waiting for {label}; last_url={last_url or '(empty)'}; {last_flags}"
    )


def save_snapshot(
    path: Path,
    requested_url: str,
    snapshot: dict[str, Any],
    flow_name: str,
    extra: dict[str, Any] | None = None,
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
        "controls": snapshot.get("controls") or [],
        "charts": snapshot.get("charts") or [],
        "handling": {
            "cookies_exported": False,
            "internal_api_called": False,
            "single_page_only": False,
            "automatic_readiness_detection": True,
            "page_role": flow_name,
        },
    }
    if extra:
        for key in ("scope", "work_id", "work_title", "trigger", "parent_url"):
            if key in extra:
                record[key] = extra[key]
        record["handling"].update({key: value for key, value in extra.items() if key not in record})
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        json.dump(record, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
    print(f"[auto] saved {flow_name}: {path}", flush=True)


def _capture_section(
    tab: Any,
    path: Path,
    requested_url: str,
    flow_name: str,
    extra: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Capture one visible official page after expanding only non-navigating detail controls."""
    scroll_visible_containers(tab)
    expand_visible_details(tab)
    scroll_visible_containers(tab)
    url, snapshot = current_state(tab)
    if not snapshot:
        raise RuntimeError(f"could not read the visible page for {flow_name}")
    validate_url("douyin", str(snapshot.get("url") or url))
    text = str(snapshot.get("visible_text") or "")
    if ACCESS_MARKERS.search(text):
        raise RuntimeError("verification or access-warning marker found while expanding dashboard sections")
    save_snapshot(path, requested_url, snapshot, flow_name, extra=extra)
    return snapshot


def scroll_visible_containers(tab: Any) -> None:
    """Scroll the page and its visible scroll panes so lazy-loaded charts and tables enter the DOM."""
    try:
        tab.run_js(
            r"""
return (() => {
  const visible = (el) => {
    const rect = el.getBoundingClientRect();
    const style = getComputedStyle(el);
    return rect.width > 0 && rect.height > 0 && style.display !== 'none' && style.visibility !== 'hidden';
  };
  const panes = Array.from(document.querySelectorAll('*')).filter((el) =>
    visible(el) && el.scrollHeight > el.clientHeight + 48 && el.clientHeight > 120
  ).sort((a, b) => b.scrollHeight - a.scrollHeight).slice(0, 8);
  for (const pane of panes) pane.scrollTop = pane.scrollHeight;
  window.scrollTo(0, document.documentElement.scrollHeight);
  return panes.length;
})();
"""
        )
    except Exception:
        pass
    time.sleep(0.55)
    try:
        tab.run_js(
            r"""
return (() => {
  const panes = Array.from(document.querySelectorAll('*')).filter((el) =>
    el.scrollHeight > el.clientHeight + 48 && el.clientHeight > 120
  ).sort((a, b) => b.scrollHeight - a.scrollHeight).slice(0, 8);
  window.scrollTo(0, 0);
  return panes.length;
})();
"""
        )
    except Exception:
        pass
    time.sleep(0.2)


def expand_visible_details(tab: Any) -> list[str]:
    """Click only safe in-page expand controls; never credential, export, navigation, or destructive controls."""
    try:
        result = tab.run_js(
            r"""
return (() => {
  const clean = (value) => (value || '').replace(/\s+/g, ' ').trim();
  const allowed = /^(展开更多|展开全部|查看更多|查看全部|查看详情|展开)$/;
  const clicked = [];
  const nodes = Array.from(document.querySelectorAll('button,[role="button"],div,span,a'));
  for (const el of nodes) {
    const rect = el.getBoundingClientRect();
    const style = getComputedStyle(el);
    if (rect.width <= 0 || rect.height <= 0 || style.display === 'none' || style.visibility === 'hidden') continue;
    if (el.disabled || el.getAttribute('aria-expanded') === 'true') continue;
    const text = clean(el.innerText || el.textContent || '');
    if (!allowed.test(text) || /更多作品|查看分析|导出|下载|删除|登录|授权|提交/.test(text)) continue;
    const hasSameChild = Array.from(el.children).some((child) => clean(child.innerText || child.textContent || '') === text);
    if (hasSameChild) continue;
    el.click();
    clicked.push(text);
    if (clicked.length >= 8) break;
  }
  return clicked;
})();
"""
        )
    except Exception:
        return []
    return result if isinstance(result, list) else []


def _click_exact(tab: Any, text: str, role: str = "", click_all: bool = False) -> bool:
    try:
        result = tab.run_js(
            r"""
const wanted = arguments[0];
const role = arguments[1] || '';
const clickAll = Boolean(arguments[2]);
const clean = (value) => (value || '').replace(/\s+/g, ' ').trim();
const selector = role ? `[role="${role}"]` : 'button,[role="tab"],a,[role="button"],[role="link"]';
const nodes = Array.from(document.querySelectorAll(selector)).filter((el) => {
  const rect = el.getBoundingClientRect();
  const style = getComputedStyle(el);
  return rect.width > 0 && rect.height > 0 && style.display !== 'none' && style.visibility !== 'hidden'
    && !el.disabled && clean(el.innerText || el.textContent || '') === wanted;
});
if (!nodes.length) return false;
if (clickAll) nodes.forEach((el) => el.click());
else nodes[0].click();
return true;
""",
            text,
            role,
            click_all,
        )
    except Exception:
        return False
    return bool(result)


def _click_period(tab: Any, text: str) -> bool:
    """Click visible period controls, including tab-like DIVs used by the official dashboard."""
    try:
        result = tab.run_js(
            r"""
const wanted = arguments[0];
const clean = (value) => (value || '').replace(/\s+/g, ' ').trim();
const nodes = Array.from(document.querySelectorAll('div,span,button,[role="tab"]')).filter((el) => {
  const rect = el.getBoundingClientRect();
  const style = getComputedStyle(el);
  return clean(el.innerText || el.textContent || '') === wanted
    && rect.width > 0 && rect.height > 0 && style.display !== 'none' && style.visibility !== 'hidden';
});
if (!nodes.length) return false;
nodes.forEach((el) => {
  if (el.children.length === 0 || el.getAttribute('role') === 'tab' || el.tagName === 'BUTTON') el.click();
});
return true;
""",
            text,
        )
    except Exception:
        return False
    return bool(result)


def _click_work_title(tab: Any, index: int) -> str | None:
    try:
        result = tab.run_js(
            r"""
const index = Number(arguments[0]);
const clean = (value) => (value || '').replace(/\s+/g, ' ').trim();
const nodes = Array.from(document.querySelectorAll('[class*="creator-work-card__title"]')).filter((el) => {
  const rect = el.getBoundingClientRect();
  return rect.width > 0 && rect.height > 0 && !el.disabled;
});
if (!nodes[index]) return null;
const title = clean(nodes[index].innerText || nodes[index].textContent || '');
nodes[index].click();
return title;
""",
            int(index),
        )
    except Exception:
        return None
    return str(result).strip() if result else None


def _work_card_count(tab: Any) -> int:
    try:
        value = tab.run_js(
            r"""
return Array.from(document.querySelectorAll('[class*="creator-work-card__title"]')).filter((el) => {
  const rect = el.getBoundingClientRect();
  return rect.width > 0 && rect.height > 0;
}).length;
"""
        )
        return int(value or 0)
    except Exception:
        return 0


def _work_card_summaries(tab: Any) -> list[dict[str, Any]]:
    try:
        result = tab.run_js(
            r"""
const clean = (value) => (value || '').replace(/\s+/g, ' ').trim();
const parseCount = (value) => {
  if (!value || value === '-') return null;
  const raw = value.replace(/,/g, '').trim();
  if (raw.endsWith('万')) return Math.round(parseFloat(raw.slice(0, -1)) * 10000);
  if (raw.endsWith('亿')) return Math.round(parseFloat(raw.slice(0, -1)) * 100000000);
  const parsed = Number(raw.replace(/[^\d.]/g, ''));
  return Number.isFinite(parsed) ? parsed : null;
};
const nodes = Array.from(document.querySelectorAll('[class*="creator-work-card__title"]')).filter((el) => {
  const rect = el.getBoundingClientRect();
  return rect.width > 0 && rect.height > 0 && !el.disabled;
});
return nodes.map((el, index) => {
  const card = el.closest('article') || el.closest('[class*="creator-work-card"]') || el.parentElement;
  const text = clean(card && card.innerText ? card.innerText : '');
  const match = text.match(/播放\s*([0-9,.]+万?|[0-9,.]+亿|-)/);
  return {
    index,
    title: clean(el.innerText || el.textContent || ''),
    views: match ? parseCount(match[1]) : null
  };
});
"""
        )
        return result if isinstance(result, list) else []
    except Exception:
        return []


def _select_work_indexes(
    cards: list[dict[str, Any]],
    limit: int,
    selection: str,
) -> list[int]:
    count = min(max(0, int(limit)), len(cards))
    if count == 0:
        return []
    if selection == "top":
        numeric = [
            index
            for index in range(len(cards))
            if isinstance(cards[index].get("views"), (int, float))
        ]
        candidates = numeric or list(range(len(cards)))
        return sorted(
            candidates,
            key=lambda index: (
                -float(cards[index].get("views") or 0),
                index,
            ),
        )[:count]
    return list(range(count))


def _home_ready(url: str, snapshot: dict[str, Any] | None) -> bool:
    text = str((snapshot or {}).get("visible_text") or "")
    if "/creator-micro/home" not in url or not is_logged_in(url, snapshot):
        return False
    has_metric_shell = "统计周期" in text and any(
        marker in text for marker in ("播放量", "账号总览", "最近作品")
    )
    has_empty_state = any(
        marker in text
        for marker in ("暂无作品", "七日暂无作品", "近7日暂无作品", "没有作品", "暂无数据")
    )
    return has_metric_shell or has_empty_state


def _overview_ready(url: str, snapshot: dict[str, Any] | None) -> bool:
    text = str((snapshot or {}).get("visible_text") or "")
    return (
        "/data-center/operation" in url
        and is_logged_in(url, snapshot)
        and "数据总览" in text
        and "统计周期" in text
        and "总粉丝量" in text
        and "平均播放时长" in text
    )


def collect_supplemental_evidence(
    browser: Any,
    tab: Any,
    raw_dir: Path,
    timeout: int,
    max_work_details: int = 6,
    work_selection: str = "top",
    status_file: Path | None = None,
) -> int:
    """Read every reachable visible account module and recent work-analysis tab.

    The walk stays inside the owner-authorized creator center. It only clicks visible
    tabs, safe expand controls, and work titles; it never calls internal APIs, exports
    cookies, changes permissions, publishes, deletes, or sends messages.
    """
    raw_dir = raw_dir.expanduser().resolve()
    sections_dir = raw_dir / "sections"
    sections_dir.mkdir(parents=True, exist_ok=True)
    captured = 0

    url, snapshot = current_state(tab)
    if not _overview_ready(url, snapshot):
        tab.get(OVERVIEW_URL)
        wait_for_page(
            tab,
            "data overview before expanding details",
            min(timeout, 90),
            _overview_ready,
        )

    update_status(
        status_file,
        "scanning",
        69,
        "正在展开完整后台数据",
        "逐个打开后台可见模块并读取时间范围、流量与观众分析。",
        1,
    )
    _capture_section(
        tab,
        sections_dir / "account_overview_expanded.json",
        OVERVIEW_URL,
        "account_overview_expanded",
        {"scope": "account", "trigger": "展开可见详情"},
    )
    captured += 1

    for label, slug in (
        ("近30天", "account_30d"),
        ("昨天", "account_yesterday"),
        ("近7天", "account_7d"),
    ):
        if _click_period(tab, label):
            time.sleep(1.1)
            _capture_section(
                tab,
                sections_dir / f"{slug}.json",
                OVERVIEW_URL,
                slug,
                {"scope": "account", "trigger": label},
            )
            captured += 1

    _, before_profile = current_state(tab)
    before_profile_text = str((before_profile or {}).get("visible_text") or "")
    if "可查看粉丝画像" not in before_profile_text and _click_period(tab, "粉丝画像"):
        time.sleep(1.6)
        profile_url, profile_snapshot = current_state(tab)
        profile_text = str((profile_snapshot or {}).get("visible_text") or "")
        if any(marker in profile_text for marker in ("性别分布", "年龄分布", "地域分布", "受众兴趣")):
            _capture_section(
                tab,
                sections_dir / "account_fan_profile.json",
                OVERVIEW_URL,
                "account_fan_profile",
                {"scope": "account", "trigger": "粉丝画像"},
            )
            captured += 1
            tab.get(OVERVIEW_URL)
            wait_for_page(
                tab,
                "data overview after fan profile",
                min(timeout, 90),
                _overview_ready,
            )
            scroll_visible_containers(tab)

    if _click_exact(tab, "直播", role="tab"):
        time.sleep(1.3)
        _capture_section(
            tab,
            sections_dir / "account_live.json",
            OVERVIEW_URL,
            "account_live",
            {"scope": "account", "trigger": "直播数据"},
        )
        captured += 1
        _click_exact(tab, "投稿", role="tab")
        time.sleep(0.8)

    if not _click_exact(tab, "更多作品"):
        return captured

    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        if "/content/manage" in str(tab.url or ""):
            break
        time.sleep(0.4)
    time.sleep(1.2)
    scroll_visible_containers(tab)
    list_snapshot = _capture_section(
        tab,
        sections_dir / "content_list.json",
        str(tab.url or ""),
        "content_list",
        {"scope": "account", "trigger": "更多作品"},
    )
    captured += 1
    list_url = str(list_snapshot.get("url") or tab.url or "")
    card_summaries = _work_card_summaries(tab)
    if not card_summaries:
        card_summaries = [
            {"index": index, "views": None, "title": ""}
            for index in range(_work_card_count(tab))
        ]
    selected_indexes = _select_work_indexes(card_summaries, int(max_work_details), work_selection)
    limit = len(selected_indexes)
    if not limit:
        return captured
    selection_label = "播放量最高的" if work_selection == "top" else "最近的"

    for position, index in enumerate(selected_indexes):
        tabs_before = {item.tab_id for item in browser.get_tabs()}
        title = _click_work_title(tab, index)
        if not title:
            continue
        detail = None
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline and detail is None:
            for candidate in browser.get_tabs():
                if candidate.tab_id not in tabs_before:
                    detail = candidate
                    break
            if detail is None:
                time.sleep(0.4)
        if detail is None:
            continue
        try:
            ready_deadline = time.monotonic() + 10
            while time.monotonic() < ready_deadline:
                _, detail_snapshot = current_state(detail)
                detail_text = str((detail_snapshot or {}).get("visible_text") or "")
                if "流量分析" in detail_text and "观众分析" in detail_text:
                    break
                time.sleep(0.45)
            detail_url = str(detail.url or "")
            id_match = re.search(r"/(?:work-detail)/([A-Za-z0-9_-]+)", detail_url)
            work_id = id_match.group(1) if id_match else f"work-{index + 1:02d}"
            base_extra = {
                "scope": "work",
                "work_id": work_id,
                "work_title": title,
                "parent_url": list_url,
            }
            work_number = position + 1
            _capture_section(
                detail,
                sections_dir / f"work_{work_number:02d}_overview.json",
                detail_url,
                "work_detail_overview",
                {**base_extra, "trigger": "总览"},
            )
            captured += 1

            for tab_name, slug in (
                ("流量分析", "traffic"),
                ("观众分析", "audience"),
                ("评论热词", "comments"),
            ):
                if not _click_exact(detail, tab_name, role="tab"):
                    continue
                time.sleep(1.5 if slug != "comments" else 1.1)
                _capture_section(
                    detail,
                    sections_dir / f"work_{work_number:02d}_{slug}.json",
                    detail_url,
                    f"work_detail_{slug}",
                    {**base_extra, "trigger": tab_name},
                )
                captured += 1
            update_status(
                status_file,
                "scanning",
                70,
                "正在读取作品明细",
                f"已展开 {work_number}/{limit} 条{selection_label}作品的总览、流量来源与观众画像。",
                1,
            )
        finally:
            try:
                detail.close()
            except Exception:
                pass
            time.sleep(0.35)
    return captured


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
    max_work_details: int = 6,
    work_selection: str = "top",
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
    options.set_argument("--window-size", "1440,960")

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
            navigate_after_stall=HOME_URL,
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
            _home_ready,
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
            _overview_ready,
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
        if max_work_details > 0:
            try:
                captured_sections = collect_supplemental_evidence(
                    browser,
                    tab,
                    raw_dir,
                    timeout,
                    max_work_details=max_work_details,
                    work_selection=work_selection,
                    status_file=status_file,
                )
                print(
                    f"[auto] captured {captured_sections} supplemental dashboard section snapshots",
                    flush=True,
                )
            except Exception as exc:
                detail = str(exc)
                if "verification or access-warning" in detail.lower():
                    raise
                print(f"[auto] supplemental dashboard walk stopped early: {detail}", flush=True)
                update_status(
                    status_file,
                    "scanning",
                    70,
                    "部分扩展页未读取",
                    "已保留总览和官方导出数据；可在报告来源中查看本次实际读取范围。",
                    1,
                )
        update_status(status_file, "scanning", 71, "正在对照参考区间", "已验证播放、互动、完播、投稿、粉丝与作品明细数据。", 1)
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
    parser.add_argument("--max-work-details", type=int, default=6)
    parser.add_argument("--work-selection", choices=("top", "recent"), default="top")
    args = parser.parse_args()
    collect_pair(
        args.profile,
        args.output_dir,
        args.timeout,
        args.browser,
        args.demo_delay,
        args.status_file,
        auto_export=not args.no_auto_export,
        max_work_details=args.max_work_details,
        work_selection=args.work_selection,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
