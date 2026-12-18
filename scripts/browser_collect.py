#!/usr/bin/env python3
"""Human-assisted visible-page snapshot for one owner-authorized dashboard."""

from __future__ import annotations

import argparse
import json
import re
import socket
import sys
from datetime import datetime
from pathlib import Path
from urllib.parse import urlparse


ALLOWED_HOSTS = {
    "douyin": ("douyin.com",),
}
BLOCK_MARKERS = re.compile(r"(安全验证|身份验证|完成验证|滑动验证|验证码|访问异常|访问受限)")


def validate_url(platform: str, url: str) -> None:
    parsed = urlparse(url)
    if parsed.scheme != "https":
        raise ValueError("only https URLs are accepted")
    host = (parsed.hostname or "").lower()
    allowed = ALLOWED_HOSTS.get(platform, ())
    if not any(host == domain or host.endswith("." + domain) for domain in allowed):
        raise ValueError(f"{host or 'unknown host'} is not allowed for platform {platform!r}")


def free_local_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


EDGE_CANDIDATES = [
    Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"),
    Path(r"C:\Program Files\Microsoft\Edge\Application\msedge.exe"),
]
CHROME_CANDIDATES = [
    Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe"),
    Path(r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe"),
]


def _first_existing(candidates: list[Path], label: str) -> Path:
    for candidate in candidates:
        if candidate.exists():
            return candidate
    raise FileNotFoundError(f"{label} executable was not found")


def browser_path(explicit: str | Path | None) -> Path:
    if explicit is not None and str(explicit).strip():
        reference = str(explicit).strip().strip('"')
        alias = reference.lower()
        if alias in {"edge", "msedge", "microsoft-edge"}:
            return _first_existing(EDGE_CANDIDATES, "Microsoft Edge")
        if alias in {"chrome", "google-chrome"}:
            return _first_existing(CHROME_CANDIDATES, "Google Chrome")
        path = Path(reference).expanduser()
        if not path.is_file():
            raise FileNotFoundError(
                f"browser executable was not found: {reference}; "
                "pass an executable path or use edge/chrome"
            )
        return path.resolve()
    candidates = [*EDGE_CANDIDATES, *CHROME_CANDIDATES]
    for candidate in candidates:
        if candidate.exists():
            return candidate
    raise FileNotFoundError("Edge or Chrome was not found; pass --browser with its executable path")


PAGE_EXTRACT_SCRIPT = r"""
return (() => {
  const rows = Array.from(document.querySelectorAll('table tr')).slice(0, 200).map((row) =>
    Array.from(row.querySelectorAll('th,td')).slice(0, 30).map((cell) =>
      (cell.innerText || cell.textContent || '').replace(/\s+/g, ' ').trim()
    )
  ).filter((row) => row.some(Boolean));
  const visibleText = (document.body && document.body.innerText ? document.body.innerText : '')
    .replace(/\n{3,}/g, '\n\n')
    .trim()
    .slice(0, 200000);
  return {
    title: document.title,
    url: location.href,
    visible_text: visibleText,
    tables: rows
  };
})();
"""


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--platform", choices=sorted(ALLOWED_HOSTS), default="douyin")
    parser.add_argument("--url", default="https://creator.douyin.com/", help="official dashboard entry")
    parser.add_argument("--output", type=Path, default=Path(".state/raw/dashboard-snapshot.json"))
    parser.add_argument("--profile", type=Path, default=Path(".state/browser-profile/douyin"))
    parser.add_argument(
        "--browser",
        type=Path,
        help="browser executable path, or alias: edge / chrome",
    )
    args = parser.parse_args()

    try:
        validate_url(args.platform, args.url)
    except ValueError as exc:
        parser.error(str(exc))
    profile = args.profile.expanduser().resolve()
    output = args.output.expanduser().resolve()
    downloads = output.parent / "downloads"
    profile.mkdir(parents=True, exist_ok=True)
    output.parent.mkdir(parents=True, exist_ok=True)
    downloads.mkdir(parents=True, exist_ok=True)

    try:
        from DrissionPage import Chromium, ChromiumOptions
    except ImportError as exc:
        raise SystemExit(
            "DrissionPage is not installed. Install the pinned personal-test release with: "
            "python -m pip install DrissionPage==4.1.1.4"
        ) from exc

    options = ChromiumOptions()
    options.set_browser_path(str(browser_path(args.browser)))
    options.set_local_port(free_local_port())
    options.set_user_data_path(str(profile))
    options.set_download_path(str(downloads))
    options.mute(True)
    options.set_argument("--no-first-run")
    options.set_argument("--no-default-browser-check")
    options.set_argument("--disable-features", "msEdgeFirstRunExperience,msEdgeFRE,PrivacySandboxSettings4")
    options.set_argument("--disable-sync")

    print("A dedicated browser profile will open. Only the owner should sign in.")
    print("Complete QR or device verification yourself; this tool never reads credentials or cookies.")
    browser = Chromium(options)
    try:
        tab = browser.latest_tab
        tab.get(args.url)
        print("1. Sign in on the official dashboard.")
        print("2. Open the one report page you consent to snapshot.")
        input("3. Leave that page in front and press Enter here to read its visible content... ")

        current = str(tab.url or "")
        validate_url(args.platform, current)
        snapshot = tab.run_js(PAGE_EXTRACT_SCRIPT)
        if not isinstance(snapshot, dict):
            raise RuntimeError("the page returned an unexpected snapshot structure")
        validate_url(args.platform, str(snapshot.get("url") or current))

        visible = str(snapshot.get("visible_text") or "")
        challenge_found = bool(BLOCK_MARKERS.search(visible))
        record = {
            "schema_version": 1,
            "kind": "owner_authorized_visible_page_snapshot",
            "collected_at": datetime.now().astimezone().isoformat(timespec="seconds"),
            "platform": args.platform,
            "requested_url": args.url,
            "title": snapshot.get("title") or "",
            "url": snapshot.get("url") or current,
            "challenge_marker_found": challenge_found,
            "visible_text": visible,
            "tables": snapshot.get("tables") or [],
            "handling": {
                "cookies_exported": False,
                "internal_api_called": False,
                "single_page_only": True,
            },
        }
        with output.open("w", encoding="utf-8", newline="\n") as handle:
            json.dump(record, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
        print(f"Saved visible-page evidence to {output}")
        if challenge_found:
            print("A verification or access warning marker was found. Stop here and use an official export.")
            return 2
        print("This is raw evidence. Normalize the consented fields before running diagnose.py.")
        return 0
    finally:
        try:
            browser.quit()
        except Exception:
            pass


if __name__ == "__main__":
    raise SystemExit(main())
