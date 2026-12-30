#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Shared configuration and read-only file primitives for mwo-live."""
from __future__ import annotations

import json
import os
import re
import sys
from datetime import datetime
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

BASE_DIR = Path(__file__).resolve().parent.parent
DEFAULT_PORT = 17645
DEFAULT_HOST = "127.0.0.1"
ALLOWED_HOSTS = {"127.0.0.1", "localhost", "::1"}

SKIP_SCAN_DIRS = {
    ".git", ".svn", ".hg", "node_modules", "vendor", ".idea", ".vscode",
    "__pycache__", "归档", "dist", "build", ".next",
    "target", ".venv", "venv", ".mwo",
}

ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{1,39}$")


def _env_int(name: str, default: int) -> int:
    try:
        return int(os.environ.get(name, "").strip() or default)
    except ValueError:
        return default


def now_iso() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def load_config(path: str | Path | None = None) -> dict:
    cfg_path = Path(path) if path else Path(os.environ.get("MWO_LIVE_CONFIG", "").strip() or (BASE_DIR / "config.json"))
    try:
        data = json.loads(cfg_path.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            return data
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        pass
    return {"refresh_ms": 1000, "projects": []}


def state_dir(config: dict | None = None) -> Path:
    raw = (
        os.environ.get("MWO_STATE", "").strip()
        or str((config or {}).get("state_dir") or "").strip()
        or ".mwo"
    )
    return Path(raw).expanduser().resolve()


def root_dir(config: dict | None = None) -> Path:
    raw = (
        os.environ.get("MWO_ROOT", "").strip()
        or str((config or {}).get("root_dir") or "").strip()
        or str(state_dir(config).parent)
    )
    return Path(raw).expanduser().resolve()


def server_host(config: dict | None = None) -> str:
    raw = os.environ.get("MWO_LIVE_HOST", "").strip() or str((config or {}).get("host") or DEFAULT_HOST).strip()
    return raw if raw in ALLOWED_HOSTS else DEFAULT_HOST


def hide_paths(config: dict | None = None) -> bool:
    """Replace local absolute paths with placeholders (useful for screenshots)."""
    env = os.environ.get("MWO_LIVE_HIDE_PATHS", "").strip().lower()
    if env in ("1", "true", "yes", "on"):
        return True
    if env in ("0", "false", "no", "off"):
        return False
    return bool((config or {}).get("hide_paths"))


def server_port(config: dict | None = None) -> int:
    env = os.environ.get("MWO_LIVE_PORT", "").strip()
    if env:
        try:
            return int(env)
        except ValueError:
            pass
    return int((config or {}).get("port") or DEFAULT_PORT)


def read_json(path: Path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return None


def read_text(path: Path, tail: int | None = None) -> str:
    text = path.read_text(encoding="utf-8", errors="replace")
    return text if tail is None else text[-tail:]


def mtime_str(path: Path) -> str:
    try:
        return datetime.fromtimestamp(os.path.getmtime(path)).strftime("%Y-%m-%d %H:%M:%S")
    except OSError:
        return ""


def mtime_ts(path: Path) -> float:
    try:
        return os.path.getmtime(path)
    except OSError:
        return 0.0


def pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    if os.name == "nt":
        try:
            import ctypes

            kernel32 = ctypes.windll.kernel32
            handle = kernel32.OpenProcess(0x1000, False, pid)
            if not handle:
                return False
            kernel32.CloseHandle(handle)
            return True
        except Exception:
            return False
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return False


def read_lock(path: Path) -> dict:
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return {}
    match = re.search(r"pid=(\d+)", text)
    pid = int(match.group(1)) if match else None
    started = ""
    m = re.search(r"started=(.+)", text)
    if m:
        started = m.group(1).strip()
    return {"name": path.name, "pid": pid, "started": started, "alive": pid_alive(pid) if pid else False}


def age_seconds(ts: str) -> int:
    if not ts:
        return 0
    try:
        dt = datetime.fromisoformat(ts)
        if dt.tzinfo is None:
            dt = dt.astimezone()
        return max(0, int((datetime.now().astimezone() - dt).total_seconds()))
    except (ValueError, TypeError):
        return 0


def clean_md_line(line: str) -> str:
    s = line.rstrip()
    s = re.sub(r"^\s{0,3}#{1,6}\s*", "", s)
    s = re.sub(r"^\s*[-*+]\s+", "• ", s)
    return s.strip().replace("**", "").replace("__", "")
