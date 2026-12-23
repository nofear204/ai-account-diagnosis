#!/usr/bin/env python3
"""Build a dependency-free local report directory from diagnosis JSON."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
from pathlib import Path


def main() -> int:
    skill_root = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("diagnosis", type=Path, help="diagnosis JSON produced by diagnose.py")
    parser.add_argument("--output", type=Path, default=Path("out/report"), help="output report directory")
    parser.add_argument(
        "--assets",
        type=Path,
        default=skill_root / "assets" / "dashboard",
        help="dashboard template directory",
    )
    args = parser.parse_args()

    with args.diagnosis.open("r", encoding="utf-8") as handle:
        report = json.load(handle)
    if not isinstance(report, dict) or "score" not in report or "dimensions" not in report:
        raise ValueError("diagnosis JSON is missing the report structure")

    args.output.mkdir(parents=True, exist_ok=True)
    for filename in (
        "index.html",
        "particle-stage.html",
        "galaxy-demo.html",
        "styles.css",
        "app.js",
        "favicon.svg",
        "fox-color-08-graphite.svg",
    ):
        source = args.assets / filename
        if not source.exists():
            raise FileNotFoundError(f"dashboard asset is missing: {source}")
        shutil.copy2(source, args.output / filename)
    fonts = args.assets / "fonts"
    if fonts.is_dir():
        shutil.copytree(fonts, args.output / "fonts", dirs_exist_ok=True)
    vendor = args.assets / "vendor"
    if vendor.is_dir():
        shutil.copytree(vendor, args.output / "vendor", dirs_exist_ok=True)

    serialized = json.dumps(report, ensure_ascii=False, separators=(",", ":"))
    (args.output / "report-data.js").write_text(
        "window.REPORT_DATA = " + serialized + ";\n",
        encoding="utf-8",
        newline="\n",
    )
    (args.output / "report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
        newline="\n",
    )

    version_source = hashlib.sha256()
    for filename in (
        "styles.css",
        "app.js",
        "report-data.js",
        "particle-stage.html",
        "galaxy-demo.html",
    ):
        version_source.update((args.output / filename).read_bytes())
    asset_version = version_source.hexdigest()[:12]

    def stamp_assets(filename: str, assets: tuple[str, ...]) -> None:
        path = args.output / filename
        html = path.read_text(encoding="utf-8")
        for asset in assets:
            html = re.sub(
                rf"{re.escape(asset)}(?:\?v=[^\"']*)?",
                f"{asset}?v={asset_version}",
                html,
            )
        path.write_text(html, encoding="utf-8", newline="\n")

    stamp_assets("index.html", ("styles.css", "report-data.js", "app.js"))
    stamp_assets("particle-stage.html", ("report-data.js",))

    print(f"Wrote {args.output / 'index.html'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
