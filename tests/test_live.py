#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Tests for mwo-live collector, HTTP API and read-only guarantee."""
from __future__ import annotations

import json
import os
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from mwo_live import collector, core, server  # noqa: E402


def write_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def snapshot(root: Path) -> dict[str, str]:
    import hashlib
    return {str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(root.rglob("*")) if p.is_file()}


class CollectorTests(unittest.TestCase):
    def test_empty_state(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            state = root / ".mwo"
            cfg = {"state_dir": str(state), "root_dir": str(root), "projects": []}
            data = collector.collect_state(cfg)
            self.assertEqual(data["windows"], [])
            self.assertEqual(data["events"], [])
            self.assertEqual(data["signals"], [])
            self.assertEqual(data["summary"]["windows_total"], 0)
            self.assertFalse(data["preflight"]["ok"])

    def test_full_state_and_read_only(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            state = root / ".mwo"
            run = state / "run"
            disp = state / "dispatch"
            write_json(root / "config" / "presets.json", {
                "active_preset": "standard",
                "presets": {"standard": {"workers": ["worker-1", "worker-2"],
                                         "code_reviewer": "code-reviewer",
                                         "qa_reviewer": "qa-reviewer", "director": "director"}},
            })
            write_json(disp / "staff.json", {"staff": [
                {"window": "worker-1", "status": "active", "tasks_done": 2, "max_tasks": 5},
                {"window": "worker-2", "status": "active", "tasks_done": 0, "max_tasks": 5},
            ]})
            write_json(run / "window-state-worker-1.json", {"window": "worker-1", "state": "working", "task": "demo-01", "ts": "2026-12-30T10:00:00+08:00"})
            write_text(run / "assign-worker-2.lock", f"pid={os.getpid()}\nstarted=2026-12-30T10:00:00+08:00\n")
            write_text(run / "wait-delivery-any.lock", f"pid={os.getpid()}\nstarted=2026-12-30T10:00:00+08:00\n")
            write_text(run / "wait-qa-any.lock", "pid=999999\nstarted=2026-12-30T10:00:00+08:00\n")
            write_json(disp / "assignments" / "demo-01.json", {"window": "worker-1", "title": "demo", "pack": "briefs/demo.md", "ts": "2026-12-30T10:00:00+08:00"})
            write_json(disp / "acks" / "demo-01.json", {"window": "worker-1", "task": "demo-01"})
            write_json(state / "signals" / "demo-01" / "delivery-r1.json", {"task": "demo-01", "round": 1, "summary": "v1", "ts": "2026-12-30T10:01:00+08:00"})
            write_text(disp / "events.jsonl",
                       '{"event":"ASSIGN","ts":"2026-12-30T10:00:00+08:00","task":"demo-01"}\n'
                       '{"event":"DELIVERY","ts":"2026-12-30T10:01:00+08:00","task":"demo-01"}\n')
            log_dir = root / "logs"
            write_text(log_dir / "2026-12-30.md", "## Progress\n- step one\n")
            write_text(log_dir / "MEMORY.md", "# Notes\n\n## Current\n- status ok\n")
            write_text(root / "notes.txt", "hello")

            before = snapshot(state)
            cfg = {"state_dir": str(state), "root_dir": str(root), "projects": [
                {"id": "demo", "name": "Demo", "path": str(root), "log_dir": str(log_dir)},
            ]}
            data = collector.collect_state(cfg)
            self.assertEqual(snapshot(state), before, "collector must never modify the state directory")

            self.assertEqual(data["preset"], "standard")
            self.assertEqual(data["summary"]["windows_total"], 2)
            self.assertEqual(data["summary"]["windows_online"], 2)
            self.assertEqual(data["summary"]["active_tasks"], 1)
            self.assertEqual(data["summary"]["done_total"], 2)
            self.assertEqual(data["summary"]["pending_signals"], 1)
            self.assertEqual(data["summary"]["stale_locks"], 1)
            self.assertEqual(data["summary"]["events_total"], 2)
            self.assertEqual(data["events"][0]["event"], "DELIVERY")
            self.assertTrue(data["assignments"][0]["acked"])
            self.assertEqual(data["signals"][0]["kind"], "delivery")
            self.assertFalse(data["preflight"]["ok"])
            self.assertIn("qa-reviewer wait-qa-review", data["preflight"]["missing"])
            self.assertEqual(data["projects"][0]["log"]["lines"], ["Progress", "• step one"])
            self.assertEqual(data["projects"][0]["memory"]["excerpt"], ["• status ok"])

    def test_preflight_ok(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            run = root / ".mwo" / "run"
            write_text(run / "assign-worker-1.lock", f"pid={os.getpid()}\n")
            write_text(run / "wait-delivery-any.lock", f"pid={os.getpid()}\n")
            staff = [{"window": "worker-1", "status": "active"}]
            pf = collector.collect_preflight(root / ".mwo", staff, {"roles": {}})
            self.assertTrue(pf["ok"])
            self.assertEqual(len(pf["checks"]), 2)

    def test_hide_paths(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            cfg = {"state_dir": str(root / ".mwo"), "root_dir": str(root), "projects": [
                {"id": "demo", "name": "Demo", "path": str(root),
                 "checks": [{"name": "probe", "url": "http://127.0.0.1:9/health"}]},
            ]}
            os.environ["MWO_LIVE_HIDE_PATHS"] = "1"
            try:
                data = collector.collect_state(cfg)
            finally:
                os.environ.pop("MWO_LIVE_HIDE_PATHS", None)
            self.assertEqual(data["state_dir"], "<state_dir>")
            self.assertEqual(data["root_dir"], "<root_dir>")
            self.assertEqual(data["projects"][0]["path"], "<project>")
            self.assertEqual(data["projects"][0]["checks"][0]["url"], "<hidden>")

    def test_host_is_loopback_only(self):
        os.environ["MWO_LIVE_HOST"] = "0.0.0.0"
        try:
            self.assertEqual(core.server_host({}), core.DEFAULT_HOST)
        finally:
            os.environ.pop("MWO_LIVE_HOST", None)


class ServerTests(unittest.TestCase):
    def test_http_endpoints(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            cfg = {"state_dir": str(root / ".mwo"), "root_dir": str(root), "port": 0, "projects": []}
            srv = server.Server(("127.0.0.1", 0), server.Handler)
            server.Handler.config = cfg
            port = srv.server_address[1]
            t = threading.Thread(target=srv.serve_forever, kwargs={"poll_interval": 0.1}, daemon=True)
            t.start()
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/ping", timeout=3) as r:
                    self.assertEqual(r.status, 200)
                    self.assertTrue(json.loads(r.read())["ok"])
                with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/state", timeout=3) as r:
                    self.assertEqual(r.status, 200)
                    self.assertIn("no-store", r.headers.get("Cache-Control", ""))
                    self.assertEqual(json.loads(r.read())["summary"]["windows_total"], 0)
                with urllib.request.urlopen(f"http://127.0.0.1:{port}/", timeout=3) as r:
                    self.assertIn("mwo-live", r.read().decode("utf-8"))
                with self.assertRaises(urllib.error.HTTPError):
                    urllib.request.urlopen(f"http://127.0.0.1:{port}/nope", timeout=3)
            finally:
                srv.shutdown()
                srv.server_close()


if __name__ == "__main__":
    unittest.main()
