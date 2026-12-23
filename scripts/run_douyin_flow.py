#!/usr/bin/env python3
"""One-command Douyin flow: QR wait, capture, export/fallback, diagnose, and local stage."""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

from collect_douyin_pair import update_status
from config_store import ConfigError, LLMConfig, resolve_llm_config
from import_douyin_daily import load_rows
from local_flow_server import FlowBridge, LocalFlowServer


def validate_export(path: Path) -> Path:
    resolved = path.expanduser().resolve()
    if not resolved.is_file():
        raise FileNotFoundError(f"daily export file does not exist: {resolved}")
    load_rows(resolved)
    return resolved


def find_latest_export(downloads: Path, since: float = 0.0) -> Path | None:
    if not downloads.is_dir():
        return None
    candidates = sorted(
        (
            path
            for path in downloads.glob("*.xlsx")
            if path.is_file() and path.stat().st_mtime >= since - 2
        ),
        key=lambda path: path.stat().st_mtime,
        reverse=True,
    )
    for path in candidates:
        try:
            load_rows(path)
            return path.resolve()
        except Exception:
            continue
    return None


SCRIPT_STAGES = {
    "collect_douyin_pair": "账号数据采集",
    "normalize_douyin": "数据标准化",
    "import_douyin_daily": "30天导出解析",
    "diagnose": "诊断计算",
    "validate_report": "报告校验",
    "render_report": "报告渲染",
}


def stage_name(command: list[str]) -> str:
    if len(command) > 1:
        stem = Path(str(command[1])).stem
        if stem in SCRIPT_STAGES:
            return SCRIPT_STAGES[stem]
    return "自动处理"


def read_status_context(status_file: Path | None) -> tuple[int, int, str]:
    if status_file is None:
        return 0, 0, ""
    try:
        data = json.loads(status_file.expanduser().read_text(encoding="utf-8"))
        return (
            max(0, min(100, int(data.get("progress") or 0))),
            max(0, min(3, int(data.get("step") or 0))),
            str(data.get("phase") or ""),
        )
    except Exception:
        return 0, 0, ""


def run(
    command: list[str],
    status_file: Path | None = None,
    error_grace_seconds: float = 1.5,
) -> None:
    child_env = os.environ.copy()
    child_env["PYTHONUTF8"] = "1"
    child_env["PYTHONIOENCODING"] = "utf-8"
    process = subprocess.Popen(
        command,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=child_env,
    )
    tail: list[str] = []
    if process.stdout is not None:
        try:
            for line in process.stdout:
                try:
                    print(line, end="", flush=True)
                except UnicodeEncodeError:
                    encoding = getattr(sys.stdout, "encoding", None) or "utf-8"
                    safe_line = line.encode(encoding, errors="replace").decode(
                        encoding,
                        errors="replace",
                    )
                    print(safe_line, end="", flush=True)
                cleaned = line.strip()
                if cleaned:
                    tail.append(cleaned)
                    tail = tail[-12:]
        finally:
            process.stdout.close()
    returncode = process.wait()
    if returncode != 0:
        stage = stage_name(command)
        progress, step, _ = read_status_context(status_file)
        last_line = tail[-1] if tail else "未返回错误详情"
        if len(last_line) > 260:
            last_line = last_line[:257] + "..."
        run_dir = status_file.expanduser().resolve().parent if status_file else Path.cwd()
        detail = (
            f"{stage}失败，采集到的原始数据已保留。{last_line} "
            f"（退出码 {returncode}；记录目录：{run_dir}）"
        )
        update_status(
            status_file,
            "error",
            progress,
            f"{stage}失败",
            detail,
            step,
            extra={
                "error_stage": stage,
                "exit_code": returncode,
                "run_dir": str(run_dir),
            },
        )
        if error_grace_seconds > 0:
            time.sleep(error_grace_seconds)
        raise SystemExit(returncode)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", type=Path, default=Path(".state/browser-profile/douyin"))
    parser.add_argument("--output-dir", type=Path, default=Path("out/auto-flow"))
    parser.add_argument("--timeout", type=int, default=300)
    parser.add_argument("--export-timeout", type=int, default=300)
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--daily-export", type=Path)
    parser.add_argument("--no-auto-export", action="store_true")
    parser.add_argument(
        "--no-wait-export",
        action="store_true",
        help="deprecated compatibility flag; missing exports already continue automatically",
    )
    parser.add_argument(
        "--wait-export-upload",
        action="store_true",
        help="debug only: pause for a manual Excel upload when automatic export is unavailable",
    )
    parser.add_argument(
        "--max-work-details",
        type=int,
        default=6,
        help="work detail pages to expand after account overview (default: 6; 0 disables)",
    )
    parser.add_argument(
        "--work-selection",
        choices=("top", "recent"),
        default="top",
        help="choose the highest-play works (default: top) or the newest works (recent)",
    )
    parser.add_argument(
        "--reuse-raw",
        action="store_true",
        help="reuse raw/home.json and raw/overview.json in the output directory instead of opening Edge",
    )
    parser.add_argument(
        "--serve-after-complete",
        type=float,
        default=45.0,
        help="seconds to keep the local report served after completion (default: 45; 0 keeps it open until Ctrl+C)",
    )
    parser.add_argument(
        "--browser",
        type=Path,
        help="browser executable path, or alias: edge / chrome",
    )
    parser.add_argument("--demo-delay", type=float, default=0.0)
    parser.add_argument("--report-id", default="REAL-DOUYIN-001")
    parser.add_argument("--industry", default="未填写")
    parser.add_argument("--goal", default="未填写")
    parser.add_argument("--offer", default="")
    parser.add_argument("--keyword", default="咨询")
    parser.add_argument("--narrative", type=Path)
    parser.add_argument(
        "--llm-base-url",
        help="OpenAI-compatible API base URL (or AI_ACCOUNT_LLM_BASE_URL)",
    )
    parser.add_argument(
        "--llm-model",
        help="model name for automatic narrative generation (or AI_ACCOUNT_LLM_MODEL)",
    )
    parser.add_argument("--llm-api-key-env", default="AI_ACCOUNT_LLM_API_KEY")
    parser.add_argument("--llm-timeout", type=float, default=60.0)
    parser.add_argument("--llm-retries", type=int, default=2)
    parser.add_argument(
        "--no-auto-narrative",
        action="store_true",
        help="do not call the configured LLM; use a manual narrative or deterministic wording",
    )
    parser.add_argument(
        "--no-setup-page",
        action="store_true",
        help="skip the first-run browser setup page and continue with rules when no model is configured",
    )
    parser.add_argument(
        "--no-setup-browser",
        action="store_true",
        help="print the first-run setup URL instead of opening the default browser",
    )
    parser.add_argument("--setup-timeout", type=float, default=600.0)
    args = parser.parse_args()

    try:
        llm_config = resolve_llm_config(
            base_url=args.llm_base_url,
            model=args.llm_model,
            api_key_env=args.llm_api_key_env,
        )
    except ConfigError as exc:
        print(f"[stage] saved AI configuration could not be loaded: {exc}", flush=True)
        llm_config = LLMConfig()

    scripts = Path(__file__).resolve().parent
    out = args.output_dir.expanduser().resolve()
    raw = out / "raw"
    out.mkdir(parents=True, exist_ok=True)
    status_file = out / "status.json"
    assets = scripts.parent / "assets" / "dashboard"
    shutil.copy2(assets / "live-scan.html", out / "index.html")
    shutil.copy2(assets / "fox-color-08-graphite.svg", out / "fox-color-08-graphite.svg")
    shutil.copytree(assets / "fonts", out / "fonts", dirs_exist_ok=True)
    bridge = FlowBridge(out)
    server = LocalFlowServer(out, bridge, preferred_port=args.port)
    server.start()

    if not llm_config.ready and not args.narrative and not args.no_auto_narrative:
        if args.no_setup_page:
            print(
                "[stage] AI model not configured; setup page disabled. "
                "Continuing with rules-based wording.",
                flush=True,
            )
        else:
            try:
                from setup_web_server import run_setup_page

                configured = run_setup_page(
                    timeout=args.setup_timeout,
                    open_browser=not args.no_setup_browser,
                    redirect_url=server.url,
                )
                if configured and configured.ready:
                    llm_config = configured
                else:
                    print(
                        "[stage] DeepSeek setup skipped or timed out; continuing with rules-based wording.",
                        flush=True,
                    )
            except (ConfigError, KeyboardInterrupt) as exc:
                print(f"[stage] first-run setup skipped: {exc}", flush=True)
            except Exception as exc:
                print(
                    f"[stage] first-run setup failed: {exc}; continuing without it",
                    flush=True,
                )

    run_started_at = time.time()
    try:
        update_status(status_file, "waiting", 0, "等待账号扫码登录", "在 Edge 中扫码并在手机上确认，登录完成后会自动开始扫描。", 0)
        print(f"[stage] live page: {server.url}", flush=True)

        if args.reuse_raw:
            for required in (raw / "home.json", raw / "overview.json"):
                if not required.is_file():
                    raise FileNotFoundError(f"reuse-raw input is missing: {required}")
            update_status(
                status_file,
                "scanning",
                68,
                "正在复用已保存快照",
                "跳过浏览器采集，直接使用当前输出目录里的原始页面证据。",
                1,
            )
            print("[stage] reusing saved raw home and overview snapshots", flush=True)
        else:
            collect = [
                sys.executable,
                str(scripts / "collect_douyin_pair.py"),
                "--profile",
                str(args.profile),
                "--output-dir",
                str(raw),
                "--timeout",
                str(args.timeout),
                "--status-file",
                str(status_file),
                "--max-work-details",
                str(args.max_work_details),
                "--work-selection",
                str(args.work_selection),
            ]
            if args.browser:
                collect.extend(["--browser", str(args.browser)])
            if args.demo_delay:
                collect.extend(["--demo-delay", str(args.demo_delay)])
            if args.daily_export or args.no_auto_export:
                collect.append("--no-auto-export")
            run(collect, status_file)

        account_path = out / "account.json"
        update_status(status_file, "scanning", 71, "正在建立统一数据口径", "把首页与数据总览写入同一份账号数据。", 1)
        run(
            [
                sys.executable,
                str(scripts / "normalize_douyin.py"),
                "--home-snapshot",
                str(raw / "home.json"),
                "--overview-snapshot",
                str(raw / "overview.json"),
                *[
                    item
                    for section_path in sorted((raw / "sections").glob("*.json"))
                    if (raw / "sections").is_dir()
                    for item in ("--section-snapshot", str(section_path))
                ],
                "--output",
                str(account_path),
                "--report-id",
                args.report_id,
                "--industry",
                args.industry,
                "--goal",
                args.goal,
                "--offer",
                args.offer,
                "--keyword",
                args.keyword,
            ],
            status_file,
        )

        export_path: Path | None = None
        export_source = "none"
        if args.daily_export:
            export_path = validate_export(args.daily_export)
            export_source = "provided"
        else:
            export_path = find_latest_export(
                raw / "downloads",
                since=0.0 if args.reuse_raw else run_started_at,
            )
            if export_path:
                export_source = "auto"
        if export_path is None and args.wait_export_upload and not args.no_wait_export:
            update_status(
                status_file,
                "needs_export",
                72,
                "还差一份30天数据",
                "自动导出没有完成。请选择抖音后台导出的《数据表现_短视频全量指标.xlsx》；也可以跳过，先看当前可见数据。",
                1,
                extra={
                    "upload_url": "/api/upload-export",
                    "skip_url": "/api/skip-export",
                },
            )
            print("[stage] automatic export unavailable; waiting for page upload or skip", flush=True)
            kind, uploaded_path = bridge.wait(float(args.export_timeout))
            if kind == "upload" and uploaded_path:
                export_path = uploaded_path
                export_source = "upload"
            elif kind == "timeout":
                update_status(
                    status_file,
                    "scanning",
                    73,
                    "先使用当前可见数据",
                    "等待上传超时，报告将继续生成，但不会展示30天逐日海浪。",
                    1,
                )
            else:
                update_status(
                    status_file,
                    "scanning",
                    73,
                    "先使用当前可见数据",
                    "未加入30天导出，报告只展示已经取得的页面数据。",
                    1,
                )
        elif export_path is None:
            update_status(
                status_file,
                "scanning",
                73,
                "自动继续基础报告",
                "本轮没有可用的30天逐日导出，已自动使用当前抓取到的账号与作品数据继续生成报告，不等待人工上传。",
                1,
            )
            print(
                "[stage] automatic 30-day export unavailable; continuing with captured data",
                flush=True,
            )

        if export_path:
            rows = load_rows(export_path)
            update_status(
                status_file,
                "scanning",
                74,
                "正在接入30天官方导出",
                f"已读取 {len(rows)} 天逐日指标，将自动接入趋势与诊断报告。",
                1,
            )
            account_with_daily = out / "account-with-daily.json"
            run(
                [
                    sys.executable,
                    str(scripts / "import_douyin_daily.py"),
                    "--account",
                    str(account_path),
                    "--export",
                    str(export_path),
                    "--output",
                    str(account_with_daily),
                ],
                status_file,
            )
            os.replace(account_with_daily, account_path)
            print(
                f"[stage] daily export ready ({export_source}): {len(rows)} rows from {export_path}",
                flush=True,
            )

        base_diagnosis = out / "diagnosis-base.json"
        update_status(status_file, "scanning", 77, "正在计算六维诊断", "计算内容、增长、流量、受众、定位与转化。", 1)
        run([sys.executable, str(scripts / "diagnose.py"), str(account_path), "--output", str(base_diagnosis)], status_file)
        update_status(status_file, "scanning", 84, "正在定位主要瓶颈", "比较可评分维度与缺失项，找出优先动作。", 2)

        narrative_path = args.narrative
        narrative_source = "manual" if narrative_path else "rules"
        if (
            narrative_path is None
            and not args.no_auto_narrative
            and llm_config.ready
        ):
            update_status(
                status_file,
                "scanning",
                88,
                "正在生成 AI 解读",
                f"调用已配置的证据约束模型 {llm_config.model}，只解释现有诊断结果。",
                2,
            )
            generated_narrative = out / "narrative.generated.json"
            child_env = os.environ.copy()
            if llm_config.api_key:
                child_env[args.llm_api_key_env] = llm_config.api_key
            generated = subprocess.run(
                [
                    sys.executable,
                    str(scripts / "generate_narrative.py"),
                    "--diagnosis",
                    str(base_diagnosis),
                    "--output",
                    str(generated_narrative),
                    "--base-url",
                    str(llm_config.base_url),
                    "--model",
                    str(llm_config.model),
                    "--api-key-env",
                    args.llm_api_key_env,
                    "--timeout",
                    str(args.llm_timeout),
                    "--max-retries",
                    str(args.llm_retries),
                ],
                check=False,
                env=child_env,
            )
            if generated.returncode == 0 and generated_narrative.is_file():
                narrative_path = generated_narrative
                narrative_source = "auto_ai"
                print(f"[stage] AI narrative generated with {llm_config.model}", flush=True)
            else:
                update_status(
                    status_file,
                    "scanning",
                    89,
                    "AI 解读暂不可用",
                    "已自动改用规则引擎文案，不影响评分、证据和报告生成。",
                    2,
                )
                print("[stage] AI narrative unavailable; continuing with rules-based wording", flush=True)

        diagnosis_path = out / "diagnosis.json"
        diagnose = [sys.executable, str(scripts / "diagnose.py"), str(account_path), "--output", str(diagnosis_path)]
        validate = [sys.executable, str(scripts / "validate_report.py"), str(diagnosis_path)]
        if narrative_path:
            diagnose.extend(["--narrative", str(narrative_path)])
            validate.extend(["--narrative", str(narrative_path)])
            update_status(status_file, "scanning", 89, "正在校验证据与解读", "确保解读只使用报告里已经出现的数字。", 2)
        run(diagnose, status_file)
        update_status(status_file, "scanning", 93, "正在编排行动优先级", "整理优先动作与七天执行节奏。", 3)
        run(validate, status_file)
        update_status(status_file, "scanning", 97, "正在生成诊断驾驶舱", "把评分、证据和行动方案装入最终界面。", 3)
        run([sys.executable, str(scripts / "render_report.py"), str(diagnosis_path), "--output", str(out / "report")], status_file)
        update_status(status_file, "complete", 100, "诊断完成", "扫描完成，正在打开最终驾驶舱。", 3)

        diagnosis = json.loads(diagnosis_path.read_text(encoding="utf-8"))
        summary = {
            "status": "complete",
            "account": diagnosis.get("account", {}).get("name"),
            "score": diagnosis.get("score", {}).get("total"),
            "headline": diagnosis.get("headline"),
            "narrative_source": narrative_source,
            "narrative_author": diagnosis.get("narrative_author"),
            "daily_rows": len(diagnosis.get("daily_trend") or []),
            "daily_source": export_source,
            "report": str(out / "report" / "index.html"),
            "stage_url": f"{server.url}report/galaxy-demo.html",
        }
        print(json.dumps(summary, ensure_ascii=False), flush=True)
        if args.serve_after_complete > 0:
            time.sleep(args.serve_after_complete)
        else:
            print("[stage] report server is still running; press Ctrl+C to stop.", flush=True)
            while True:
                time.sleep(1)
        return 0
    except KeyboardInterrupt:
        return 130
    finally:
        server.stop()


if __name__ == "__main__":
    raise SystemExit(main())
