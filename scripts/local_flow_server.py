"""Local-only page server and upload bridge for the live diagnosis flow."""

from __future__ import annotations

import json
import os
import re
import socket
import threading
import time
from collections.abc import Callable
from datetime import datetime
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlparse

from import_douyin_daily import load_rows


MAX_UPLOAD_BYTES = 25 * 1024 * 1024


class ExclusiveThreadingHTTPServer(ThreadingHTTPServer):
    """Bind one live flow to an exclusive localhost port on Windows."""

    allow_reuse_address = os.name != "nt"

    def server_bind(self) -> None:
        if os.name == "nt" and hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


class FlowBridge:
    """Coordinates the browser upload/skip action with the waiting flow process."""

    def __init__(self, output_dir: Path):
        self.output_dir = output_dir.expanduser().resolve()
        self.upload_dir = self.output_dir / "downloads" / "uploads"
        self.upload_dir.mkdir(parents=True, exist_ok=True)
        self.event = threading.Event()
        self.kind: str | None = None
        self.path: Path | None = None
        self.details: dict[str, Any] = {}

    def accept_upload(self, path: Path, details: dict[str, Any]) -> None:
        self.kind = "upload"
        self.path = path.expanduser().resolve()
        self.details = details
        self.event.set()

    def skip(self) -> None:
        self.kind = "skip"
        self.event.set()

    def wait(self, timeout: float) -> tuple[str, Path | None]:
        completed = self.event.wait(timeout=max(0.0, timeout))
        if not completed:
            return "timeout", None
        if self.kind == "upload":
            return "upload", self.path
        return self.kind or "skip", None


class LocalFlowServer:
    def __init__(
        self,
        output_dir: Path,
        bridge: FlowBridge,
        preferred_port: int = 8765,
        post_routes: dict[str, Callable[[], None]] | None = None,
    ):
        self.output_dir = output_dir.expanduser().resolve()
        self.bridge = bridge
        self.server: ThreadingHTTPServer | None = None
        self.thread: threading.Thread | None = None
        self.port = 0
        self.preferred_port = preferred_port
        # optional local actions, for example the scripted demo's replay route
        self.post_routes = dict(post_routes or {})

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.port}/"

    def start(self) -> None:
        bridge = self.bridge
        routes = self.post_routes

        class Handler(SimpleHTTPRequestHandler):
            def __init__(self, *args: Any, **kwargs: Any):
                super().__init__(*args, directory=str(self.server_root), **kwargs)

            def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
                return

            def end_headers(self) -> None:
                if (
                    self.path.endswith(".json")
                    or self.path.startswith("/api/")
                    or self.path in ("/", "/index.html")
                ):
                    self.send_header("Cache-Control", "no-store")
                super().end_headers()

            def _send_json(self, status: int, payload: dict[str, Any]) -> None:
                body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
                self.send_response(status)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self) -> None:  # noqa: N802
                route = urlparse(self.path).path
                if route == "/api/health":
                    payload = {"ok": True, "server": "local-flow"}
                    if routes:
                        payload["actions"] = sorted(routes)
                    self._send_json(200, payload)
                    return
                super().do_GET()

            def do_POST(self) -> None:  # noqa: N802
                route = urlparse(self.path).path
                action = routes.get(route)
                if action is not None:
                    action()
                    self._send_json(200, {"ok": True})
                    return
                if route == "/api/skip-export":
                    bridge.skip()
                    self._send_json(200, {"ok": True, "action": "skip"})
                    return
                if route != "/api/upload-export":
                    self._send_json(404, {"ok": False, "message": "未知的本地操作"})
                    return
                try:
                    length = int(self.headers.get("Content-Length") or "0")
                except ValueError:
                    length = 0
                if length <= 0 or length > MAX_UPLOAD_BYTES:
                    self._send_json(413, {"ok": False, "message": "文件为空或超过 25 MB，请重新选择官方导出文件。"})
                    return
                original_name = Path(unquote(self.headers.get("X-Filename") or "daily-export.xlsx")).name
                if Path(original_name).suffix.lower() != ".xlsx":
                    self._send_json(415, {"ok": False, "message": "请选择 .xlsx 格式的官方导出文件。"})
                    return
                safe_stem = re.sub(r"[^\w\u4e00-\u9fff.-]+", "-", Path(original_name).stem).strip(".-") or "daily-export"
                stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
                target = bridge.upload_dir / f"{stamp}-{safe_stem}.xlsx"
                partial = bridge.upload_dir / f".{target.stem}.part.xlsx"
                remaining = length
                try:
                    with partial.open("wb") as handle:
                        while remaining:
                            chunk = self.rfile.read(min(1024 * 1024, remaining))
                            if not chunk:
                                raise OSError("upload ended early")
                            handle.write(chunk)
                            remaining -= len(chunk)
                    rows = load_rows(partial)
                    partial.replace(target)
                except Exception as exc:
                    try:
                        partial.unlink(missing_ok=True)
                    except OSError:
                        pass
                    self._send_json(
                        422,
                        {
                            "ok": False,
                            "message": "这份表格不是完整的抖音近30天全量指标导出，请重新选择官方 Excel。",
                            "detail": str(exc),
                        },
                    )
                    return
                details = {
                    "filename": original_name,
                    "row_count": len(rows),
                    "date_start": rows[0]["date"],
                    "date_end": rows[-1]["date"],
                }
                bridge.accept_upload(target, details)
                self._send_json(200, {"ok": True, **details})

        class HandlerContext(Handler):
            server_root = self.output_dir

        candidates = [self.preferred_port]
        if self.preferred_port:
            candidates = list(range(self.preferred_port, self.preferred_port + 12))
        else:
            candidates = [0]
        last_error: OSError | None = None
        for port in candidates:
            try:
                self.server = ExclusiveThreadingHTTPServer(("127.0.0.1", port), HandlerContext)
                self.port = int(self.server.server_address[1])
                break
            except OSError as exc:
                last_error = exc
        if self.server is None:
            raise RuntimeError(f"无法启动本地展示服务: {last_error}")
        self.thread = threading.Thread(
            target=self.server.serve_forever,
            name="local-flow-server",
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
