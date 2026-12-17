#!/usr/bin/env python3
"""Configure the per-user DeepSeek key, with advanced OpenAI-compatible CLI options."""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any

from config_store import (
    ConfigError,
    LLMConfig,
    clear_config,
    config_path,
    load_config,
    resolve_llm_config,
    write_config,
)
from diagnose import build_report
from generate_narrative import generate_narrative
from setup_web_server import run_setup_page


PRESETS = {
    "deepseek": {
        "label": "DeepSeek",
        "base_url": "https://api.deepseek.com/v1",
        "model": "deepseek-chat",
    },
    "qwen": {
        "label": "通义千问（兼容模式）",
        "base_url": "https://dashscope.aliyuncs.com/compatible-mode/v1",
        "model": "qwen-plus",
    },
    "openai": {
        "label": "OpenAI",
        "base_url": "https://api.openai.com/v1",
        "model": "gpt-4.1-mini",
    },
    "custom": {
        "label": "自定义 OpenAI 兼容服务",
        "base_url": "",
        "model": "",
    },
}


def test_model_config(
    base_url: str,
    model: str,
    api_key: str,
    timeout: float = 30.0,
) -> dict[str, Any]:
    skill_root = Path(__file__).resolve().parents[1]
    account = json.loads((skill_root / "assets" / "demo" / "account.json").read_text(encoding="utf-8"))
    report = build_report(account)
    return generate_narrative(
        report,
        base_url=base_url,
        model=model,
        api_key=api_key or None,
        timeout=timeout,
        max_retries=0,
    )


def _read_key(args: argparse.Namespace) -> str:
    if args.api_key_stdin:
        value = sys.stdin.readline()
        return value.strip()
    env_name = args.api_key_env or "AI_ACCOUNT_LLM_API_KEY"
    return os.environ.get(env_name, "").strip()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--provider", choices=sorted(PRESETS))
    parser.add_argument("--base-url")
    parser.add_argument("--model")
    parser.add_argument("--api-key-env", help="read API key from this environment variable")
    parser.add_argument("--api-key-stdin", action="store_true", help="read API key from one stdin line")
    parser.add_argument("--allow-no-key", action="store_true", help="allow a local endpoint without an API key")
    parser.add_argument("--skip-test", action="store_true")
    parser.add_argument("--test", action="store_true", help="test connection before saving non-interactively")
    parser.add_argument("--timeout", type=float, default=30.0)
    parser.add_argument("--setup-timeout", type=float, default=600.0)
    parser.add_argument("--no-browser", action="store_true", help="print the setup page URL instead of opening a browser")
    parser.add_argument("--show", action="store_true")
    parser.add_argument("--clear", action="store_true")
    args = parser.parse_args()

    try:
        if args.clear:
            removed = clear_config()
            print("已删除模型配置。" if removed else "当前没有保存的模型配置。")
            return 0
        if args.show:
            config = resolve_llm_config()
            if not config.ready:
                print("尚未配置 AI 模型。")
                return 1
            print(json.dumps(config.public_summary(config_path()), ensure_ascii=False, indent=2))
            return 0
        if not (args.provider or args.base_url or args.model):
            configured = run_setup_page(
                timeout=args.setup_timeout,
                open_browser=not args.no_browser,
            )
            if configured:
                stored = load_config()
                print(
                    f"DeepSeek 配置已保存：{config_path()} "
                    f"({configured.model}, {stored.get('api_key_storage') or 'none'})"
                )
            else:
                print("未保存 DeepSeek 配置；可继续使用规则文案。")
            return 0

        provider = args.provider or "custom"
        preset = PRESETS[provider]
        base_url = (args.base_url or preset["base_url"]).strip().rstrip("/")
        model = (args.model or preset["model"]).strip()
        if not base_url or not model:
            raise ConfigError("接口地址和模型名称不能为空")
        api_key = _read_key(args)
        if not api_key and not args.allow_no_key:
            raise ConfigError("缺少 API Key；请使用 --api-key-env 或 --api-key-stdin，或加 --allow-no-key")
        if args.test and not args.skip_test:
            print("正在测试模型连接和证据校验...")
            test_model_config(base_url, model, api_key, timeout=args.timeout)
            print("连接测试通过。")
        path = write_config(base_url, model, api_key, provider=provider)
        stored = load_config()
        print(f"Wrote {path} — {model}; key storage: {stored.get('api_key_storage') or 'none'}")
        return 0
    except (ConfigError, ValueError, RuntimeError, OSError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\n已取消配置。")
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
