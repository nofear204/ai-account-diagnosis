"""One-time localhost page that collects and validates the DeepSeek API key."""

from __future__ import annotations

import base64
import json
import secrets
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Callable
from urllib.parse import unquote, urlparse

from config_store import ConfigError, LLMConfig, load_config, write_config


SETUP_BASE_URL = "https://api.deepseek.com/v1"
SETUP_MODEL = "deepseek-chat"
SETUP_PROVIDER = "deepseek"
MAX_BODY_BYTES = 8192


class SetupBridge:
    def __init__(self) -> None:
        self.event = threading.Event()
        self.kind = ""
        self.config: LLMConfig | None = None
        self.error = ""

    def saved(self, config: LLMConfig) -> None:
        self.kind = "saved"
        self.config = config
        self.event.set()

    def skipped(self) -> None:
        self.kind = "skipped"
        self.event.set()

    def wait(self, timeout: float) -> str:
        if not self.event.wait(timeout=max(0.0, timeout)):
            self.kind = "timeout"
        return self.kind


def default_tester(api_key: str) -> dict[str, Any]:
    from configure_llm import test_model_config

    return test_model_config(
        SETUP_BASE_URL,
        SETUP_MODEL,
        api_key,
        timeout=30.0,
    )


def default_writer(api_key: str) -> LLMConfig:
    path = write_config(
        SETUP_BASE_URL,
        SETUP_MODEL,
        api_key,
        provider=SETUP_PROVIDER,
    )
    stored = load_config()
    if stored.get("api_key") != api_key:
        raise ConfigError(f"保存后的密钥校验失败: {path}")
    return LLMConfig(
        provider=SETUP_PROVIDER,
        base_url=SETUP_BASE_URL,
        model=SETUP_MODEL,
        api_key=api_key,
        source="saved",
        key_storage=str(stored.get("api_key_storage") or ""),
    )


class SetupConfigServer:
    def __init__(
        self,
        tester: Callable[[str], dict[str, Any]] = default_tester,
        writer: Callable[[str], LLMConfig] = default_writer,
        redirect_url: str = "",
    ):
        self.bridge = SetupBridge()
        self.tester = tester
        self.writer = writer
        self.redirect_url = redirect_url
        self.token = secrets.token_urlsafe(24)
        self.server: ThreadingHTTPServer | None = None
        self.thread: threading.Thread | None = None
        self.port = 0
        dashboard_dir = (
            Path(__file__).resolve().parents[1]
            / "assets"
            / "dashboard"
        )
        fox_logo = dashboard_dir / "fox-color-08-graphite.svg"
        fox_logo_data = "data:image/svg+xml;base64," + base64.b64encode(
            fox_logo.read_bytes()
        ).decode("ascii")
        self.html = (
            (dashboard_dir / "setup.html")
            .read_text(encoding="utf-8")
            .replace("__SETUP_TOKEN__", self.token)
            .replace("__REDIRECT_URL__", self.redirect_url)
            .replace("__FOX_LOGO_DATA__", fox_logo_data)
        )
        self.fonts_dir = dashboard_dir / "fonts"

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.port}/?token={self.token}"

    def start(self) -> None:
        server_ref = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
                return

            def end_headers(self) -> None:
                self.send_header("Cache-Control", "no-store")
                self.send_header("X-Content-Type-Options", "nosniff")
                self.send_header("Referrer-Policy", "no-referrer")
                super().end_headers()

            def _json(self, status: int, payload: dict[str, Any]) -> None:
                body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
                self.send_response(status)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def _html(self, content: str) -> None:
                body = content.encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.send_header(
                    "Content-Security-Policy",
                    "default-src 'none'; style-src 'unsafe-inline'; "
                    "script-src 'unsafe-inline'; font-src 'self'; img-src data:; "
                    "connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'",
                )
                self.end_headers()
                self.wfile.write(body)

            def _token_ok(self) -> bool:
                supplied = self.headers.get("X-Setup-Token") or ""
                return secrets.compare_digest(supplied, server_ref.token)

            def do_GET(self) -> None:  # noqa: N802
                route = urlparse(self.path)
                if route.path in ("/", "/setup.html"):
                    self._html(server_ref.html)
                    return
                if route.path.startswith("/fonts/"):
                    name = Path(unquote(route.path[len("/fonts/") :])).name
                    if not name.endswith(".woff2"):
                        self._json(404, {"ok": False, "message": "font not found"})
                        return
                    path = server_ref.fonts_dir / name
                    if not path.is_file():
                        self._json(404, {"ok": False, "message": "font not found"})
                        return
                    body = path.read_bytes()
                    self.send_response(200)
                    self.send_header("Content-Type", "font/woff2")
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                    return
                self._json(404, {"ok": False, "message": "not found"})

            def do_POST(self) -> None:  # noqa: N802
                route = urlparse(self.path).path
                if not self._token_ok():
                    self._json(403, {"ok": False, "message": "配置页面令牌无效，请重新运行首次配置。"})
                    return
                try:
                    length = int(self.headers.get("Content-Length") or "0")
                except ValueError:
                    length = 0
                if length > MAX_BODY_BYTES:
                    self._json(413, {"ok": False, "message": "请求内容过大。"})
                    return
                raw = self.rfile.read(length) if length else b"{}"
                if route == "/api/skip":
                    self._json(200, {"ok": True, "action": "skip"})
                    server_ref.bridge.skipped()
                    return
                if route != "/api/test-and-save":
                    self._json(404, {"ok": False, "message": "未知的本地操作。"})
                    return
                try:
                    payload = json.loads(raw.decode("utf-8"))
                    api_key = str(payload.get("api_key") or "").strip()
                except Exception:
                    self._json(400, {"ok": False, "message": "输入格式不正确，请重新输入 API Key。"})
                    return
                if not api_key:
                    self._json(400, {"ok": False, "message": "请输入 DeepSeek API Key。"})
                    return
                if len(api_key) > 512:
                    self._json(400, {"ok": False, "message": "API Key 过长，请检查是否粘贴了多余内容。"})
                    return
                try:
                    server_ref.tester(api_key)
                    config = server_ref.writer(api_key)
                except Exception as exc:
                    detail = str(exc)
                    if "401" in detail or "403" in detail or "authentication" in detail.lower():
                        message = "DeepSeek API Key 无效或没有权限，请检查后重试。"
                    elif "timed out" in detail.lower() or "could not reach" in detail.lower():
                        message = "无法连接 DeepSeek，请检查网络后重试。"
                    else:
                        message = "DeepSeek 连接测试未通过，请检查 Key 后重试。"
                    self._json(422, {"ok": False, "message": message})
                    return
                self._json(
                    200,
                    {
                        "ok": True,
                        "provider": config.provider,
                        "model": config.model,
                        "key_storage": config.key_storage,
                    },
                )
                server_ref.bridge.saved(config)

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.server.daemon_threads = True
        self.port = int(self.server.server_address[1])
        self.thread = threading.Thread(
            target=self.server.serve_forever,
            name="deepseek-setup-server",
            daemon=True,
        )
        self.thread.start()

    def stop(self) -> None:
        if not self.server:
            return
        self.server.shutdown()
        self.server.server_close()
        if self.thread:
            self.thread.join(timeout=3)
        self.server = None
        self.thread = None


def run_setup_page(
    timeout: float = 600.0,
    open_browser: bool = True,
    tester: Callable[[str], dict[str, Any]] = default_tester,
    writer: Callable[[str], LLMConfig] = default_writer,
    redirect_url: str = "",
) -> LLMConfig | None:
    server = SetupConfigServer(tester=tester, writer=writer, redirect_url=redirect_url)
    server.start()
    print(f"[setup] DeepSeek setup page: {server.url}", flush=True)
    if open_browser:
        try:
            opened = webbrowser.open(server.url, new=1, autoraise=True)
            if not opened:
                print("[setup] browser did not report success; open the URL above manually.", flush=True)
        except Exception as exc:
            print(f"[setup] could not open browser automatically: {exc}", flush=True)
    try:
        result = server.bridge.wait(timeout)
        if result == "saved":
            return server.bridge.config
        return None
    finally:
        server.stop()
