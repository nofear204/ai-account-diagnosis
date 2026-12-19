#!/usr/bin/env python3
"""One-command classroom demo: simulated scan -> particle stage -> planet report.

Uses the labelled synthetic demo dataset, so no login or real account data is
involved. The scan progress is scripted for the stage reveal. 重播演示 on the
final screen (or ``POST /api/demo-restart``) replays the whole sequence.
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
import threading
import time
import webbrowser
from pathlib import Path

from collect_douyin_pair import update_status
from local_flow_server import FlowBridge, LocalFlowServer


def run(command: list[str]) -> None:
    result = subprocess.run(command, check=False)
    if result.returncode != 0:
        raise SystemExit(result.returncode)


def main() -> int:
    skill_root = Path(__file__).resolve().parents[1]
    scripts = skill_root / "scripts"
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--assets", type=Path, default=skill_root / "assets" / "dashboard")
    parser.add_argument("--output-dir", type=Path, default=Path("out/full-demo"))
    parser.add_argument("--port", type=int, default=8772)
    parser.add_argument("--scan-seconds", type=float, default=13.0)
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()

    out = args.output_dir.expanduser().resolve()
    report_dir = out / "report"
    out.mkdir(parents=True, exist_ok=True)

    diagnosis = out / "diagnosis.json"
    print("[demo] rendering synthetic diagnosis...", flush=True)
    run([sys.executable, str(scripts / "diagnose.py"), str(skill_root / "assets" / "demo" / "account.json"), "--output", str(diagnosis)])
    run([sys.executable, str(scripts / "render_report.py"), str(diagnosis), "--output", str(report_dir), "--assets", str(args.assets)])

    stage_assets = skill_root / "assets" / "dashboard"
    shutil.copy2(stage_assets / "live-scan.html", out / "index.html")
    for asset_name in ("fox-color-08-graphite.svg", "favicon.svg"):
        source = stage_assets / asset_name
        if source.exists():
            shutil.copy2(source, out / asset_name)
    shutil.copytree(stage_assets / "fonts", out / "fonts", dirs_exist_ok=True)

    # third act: the planet overview sits next to the rendered report. The scan page follows
    # status.json -> particle stage -> the page named by `next`; without the planet page the
    # stage keeps its default destination, the classic full report.
    galaxy = args.assets / "galaxy-demo.html"
    has_galaxy = galaxy.exists()
    if has_galaxy:
        shutil.copy2(galaxy, report_dir / "galaxy-demo.html")
    stage_url = (
        "report/particle-stage.html?next=galaxy-demo.html&demo=1"
        if has_galaxy
        else "report/particle-stage.html?demo=1"
    )

    phases = [
        ("waiting", 0, "等待账号扫码登录", "演示模式：使用合成数据，即将开始模拟扫描。", 0),
        ("scanning", 8, "正在读取账号首页", "已进入创作者中心，正在保存首页证据。", 0),
        ("scanning", 22, "正在读取数据总览", "核对近30天核心指标与统计口径。", 0),
        ("scanning", 38, "正在导出30天数据", "下载官方《数据表现_短视频全量指标.xlsx》。", 1),
        ("scanning", 55, "正在导入逐日指标", "30行官方数据已校验，缺失标记按未提供处理。", 1),
        ("scanning", 68, "正在计算六维诊断", "确定性计算内容、增长、流量、受众、定位与转化。", 2),
        ("scanning", 82, "正在定位主要瓶颈", "比较可评分维度与缺失项，找出优先动作。", 2),
        ("scanning", 92, "正在生成 AI 解读", "调用证据约束模型，只解释现有诊断结果。", 2),
        ("scanning", 97, "正在生成诊断驾驶舱", "把评分、证据和行动方案装入最终界面。", 3),
        ("complete", 100, "诊断完成", "扫描完成，正在打开最终驾驶舱。", 3),
    ]
    step_delay = max(0.4, args.scan_seconds / (len(phases) - 1))

    status_file = out / "status.json"
    bridge = FlowBridge(out)
    restart = threading.Event()

    def play() -> None:
        restart.clear()
        for index, (state, progress, phase, detail, step) in enumerate(phases):
            update_status(status_file, state, progress, phase, detail, step, stage_url)
            print(f"[demo] {progress:>3}% {phase}", flush=True)
            if index < len(phases) - 1 and restart.wait(step_delay):
                return  # replay requested: start again from the first phase

    def run_demo() -> None:
        while True:
            play()
            print("[demo] flow complete; 重播演示 on the final screen plays it again (Ctrl+C stops).", flush=True)
            restart.wait()

    server = LocalFlowServer(out, bridge, preferred_port=args.port, post_routes={"/api/demo-restart": restart.set})
    server.start()
    threading.Thread(target=run_demo, name="demo-script", daemon=True).start()
    print(f"[demo] live page: {server.url}", flush=True)
    if not args.no_browser:
        try:
            webbrowser.open(server.url, new=1, autoraise=True)
        except Exception as exc:
            print(f"[demo] could not open browser automatically: {exc}", flush=True)

    try:
        while True:
            time.sleep(3600)
    except KeyboardInterrupt:
        return 130
    finally:
        server.stop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
