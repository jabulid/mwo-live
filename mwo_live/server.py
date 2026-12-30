#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Local read-only HTTP server for the live status board."""
from __future__ import annotations

import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import collector, core

DASHBOARD_FILE = Path(__file__).resolve().parent / "dashboard.html"


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    config: dict = {}

    def log_message(self, fmt, *args):
        return

    def _send(self, code: int, body, ctype: str) -> None:
        data = body if isinstance(body, bytes) else body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store, no-cache, must-revalidate")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        try:
            self.wfile.write(data)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def do_GET(self) -> None:
        path = self.path.split("?", 1)[0]
        if path in ("/", "/index.html"):
            try:
                self._send(200, DASHBOARD_FILE.read_bytes(), "text/html; charset=utf-8")
            except OSError:
                self._send(500, "dashboard.html missing", "text/plain; charset=utf-8")
        elif path == "/api/state":
            try:
                body = json.dumps(collector.collect_state(self.config), ensure_ascii=False)
                self._send(200, body, "application/json; charset=utf-8")
            except Exception as exc:
                body = json.dumps({"error": type(exc).__name__, "message": str(exc)}, ensure_ascii=False)
                self._send(500, body, "application/json; charset=utf-8")
        elif path == "/api/ping":
            self._send(200, json.dumps({"ok": True, "time": core.now_iso()}), "application/json; charset=utf-8")
        elif path == "/favicon.ico":
            self._send(204, b"", "image/x-icon")
        else:
            self._send(404, '{"error":"not_found"}', "application/json; charset=utf-8")


class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True


def serve(config: dict) -> None:
    host = core.server_host(config)
    port = core.server_port(config)
    Handler.config = config
    server = Server((host, port), Handler)
    try:
        server.serve_forever(poll_interval=0.4)
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
