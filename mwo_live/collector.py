#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Read-only collector for orchestrator state and optional project observations.

Never writes to the orchestrator state directory or to any observed project.
"""
from __future__ import annotations

import json
import os
import re
import ssl
import threading
import time
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path

from . import core

SIGNAL_RE = re.compile(r"^([a-z-]+)-r(\d+)\.json$")
LOG_RE = re.compile(r"^\d{4}-\d{2}-\d{2}\.md$")
ACTIVE_STATES = {"assigned", "working", "in_review"}
ROLE_MAP = {
    "code_reviewer": "code-reviewer",
    "qa_reviewer": "qa-reviewer",
    "assistant": "assistant",
    "issue_assistant": "issue-assistant",
    "director": "director",
}

_checks_lock = threading.Lock()
_checks_cache: dict[str, dict] = {}
_checks_running: set[str] = set()


def _run_check(url: str, ttl: int) -> None:
    t0 = time.time()
    result = {"state": "down", "code": None, "ms": 0, "error": "", "ts": time.time()}
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "mwo-live/1.0 (read-only status check)"})
        with urllib.request.urlopen(req, timeout=4, context=ssl.create_default_context()) as resp:
            result["code"] = getattr(resp, "status", None)
            result["state"] = "up" if (result["code"] or 0) < 400 else "down"
    except urllib.error.HTTPError as exc:
        result["code"] = exc.code
        result["state"] = "up" if exc.code < 500 else "down"
        result["error"] = f"HTTP {exc.code}"
    except Exception as exc:  # timeout / dns / tls
        result["error"] = type(exc).__name__
    result["ms"] = int((time.time() - t0) * 1000)
    with _checks_lock:
        _checks_cache[url] = result
        _checks_running.discard(url)


def check_status(name: str, url: str, ttl: int = 25) -> dict:
    with _checks_lock:
        cached = _checks_cache.get(url)
        if cached and time.time() - cached["ts"] < ttl:
            item = dict(cached)
        else:
            item = {
                "state": "checking",
                "code": cached.get("code") if cached else None,
                "ms": cached.get("ms", 0) if cached else 0,
                "error": cached.get("error", "") if cached else "",
            }
        if url not in _checks_running:
            _checks_running.add(url)
            threading.Thread(target=_run_check, args=(url, ttl), daemon=True).start()
    return {"name": name, "url": url, "state": item["state"], "code": item.get("code"),
            "ms": item.get("ms", 0), "error": item.get("error", "")}


def load_preset(root: Path) -> dict:
    data = core.read_json(root / "config" / "presets.json")
    if not isinstance(data, dict) or not isinstance(data.get("presets"), dict):
        return {"active_preset": "", "label": "", "roles": {}}
    active = str(data.get("active_preset") or "")
    cfg = data["presets"].get(active) or {}
    roles: dict[str, str] = {}
    for key, window in cfg.items():
        if key.endswith("_reviewer") or key in ROLE_MAP:
            for wid in (window if isinstance(window, list) else [window]):
                if isinstance(wid, str):
                    roles[wid] = ROLE_MAP.get(key, key.replace("_", "-"))
    for wid in cfg.get("workers") or []:
        if isinstance(wid, str):
            roles[wid] = "worker"
    return {"active_preset": active, "label": str(cfg.get("label") or ""), "roles": roles}


def load_staff(state: Path) -> list[dict]:
    data = core.read_json(state / "dispatch" / "staff.json")
    if not isinstance(data, dict) or not isinstance(data.get("staff"), list):
        return []
    return [r for r in data["staff"] if isinstance(r, dict)]


def collect_windows(state: Path, staff: list[dict], roles: dict[str, str]) -> list[dict]:
    run = state / "run"
    out: list[dict] = []
    for rec in staff:
        wid = str(rec.get("window") or "")
        if not wid:
            continue
        sf = run / f"window-state-{wid}.json"
        st = core.read_json(sf) or {}
        biz = str(st.get("state") or "")
        assign_lock = core.read_lock(run / f"assign-{wid}.lock") if (run / f"assign-{wid}.lock").is_file() else None
        working_flag = (run / f"working-{wid}.json").is_file()
        roster_status = str(rec.get("status") or "active")
        if biz in ACTIVE_STATES or working_flag:
            display = "in_review" if biz == "in_review" else "working"
        elif biz == "assigned":
            display = "assigned"
        elif assign_lock and assign_lock["alive"]:
            display = "standby"
        elif roster_status == "retired":
            display = "retired"
        else:
            display = "no_state"
        done = int(rec.get("tasks_done") or 0)
        maximum = int(rec.get("max_tasks") or 5)
        out.append({
            "window": wid,
            "role": roles.get(wid, "worker" if wid.startswith("worker") else "custom"),
            "status": roster_status,
            "display": display,
            "business_state": biz,
            "task": str(st.get("task") or ""),
            "round": st.get("round"),
            "ts": str(st.get("ts") or ""),
            "age": core.age_seconds(str(st.get("ts") or "")),
            "standby_alive": bool(assign_lock and assign_lock["alive"]),
            "tasks_done": done,
            "max_tasks": maximum,
            "last_task": str(rec.get("last_task") or ""),
            "last_ts": str(rec.get("last_ts") or ""),
        })
    # Include any state files from windows not currently in the roster.
    known = {w["window"] for w in out}
    for sf in sorted(run.glob("window-state-*.json")):
        wid = sf.name[len("window-state-"):-len(".json")]
        if wid in known or not core.ID_RE.fullmatch(wid):
            continue
        st = core.read_json(sf) or {}
        biz = str(st.get("state") or "")
        out.append({
            "window": wid, "role": roles.get(wid, "custom"), "status": "unregistered",
            "display": biz if biz in ACTIVE_STATES else "no_state", "business_state": biz,
            "task": str(st.get("task") or ""), "round": st.get("round"),
            "ts": str(st.get("ts") or ""), "age": core.age_seconds(str(st.get("ts") or "")),
            "standby_alive": False, "tasks_done": 0, "max_tasks": 5,
            "last_task": "", "last_ts": "",
        })
    return out


def collect_locks(state: Path) -> list[dict]:
    run = state / "run"
    if not run.is_dir():
        return []
    items = []
    for path in sorted(run.glob("*.lock")):
        rec = core.read_lock(path)
        rec["mtime"] = core.mtime_str(path)
        rec["stale"] = not rec["alive"]
        items.append(rec)
    return items


def collect_assignments(state: Path) -> list[dict]:
    disp = state / "dispatch"
    items: list[dict] = []
    for path in sorted((disp / "assignments").glob("*.json")):
        data = core.read_json(path)
        if not isinstance(data, dict):
            continue
        task = path.stem
        items.append({
            "task": task,
            "window": str(data.get("window") or ""),
            "title": str(data.get("title") or ""),
            "pack": str(data.get("pack") or ""),
            "ts": str(data.get("ts") or ""),
            "mtime": core.mtime_str(path),
            "acked": (disp / "acks" / f"{task}.json").is_file(),
            "closed": (disp / "closed" / f"{task}.json").is_file(),
            "reassigned": (disp / "reassigned" / f"{task}.json").is_file(),
        })
    items.sort(key=lambda x: x["mtime"], reverse=True)
    return items[:60]


def collect_signals(state: Path) -> tuple[list[dict], int]:
    base = state / "signals"
    items: list[dict] = []
    pending = 0
    if base.is_dir():
        for task_dir in sorted(base.iterdir()):
            if not task_dir.is_dir() or not core.ID_RE.fullmatch(task_dir.name):
                continue
            rounds: dict[int, set[str]] = {}
            for path in task_dir.glob("*.json"):
                m = SIGNAL_RE.fullmatch(path.name)
                if not m:
                    continue
                kind, rnd = m.group(1), int(m.group(2))
                rounds.setdefault(rnd, set()).add(kind)
                data = core.read_json(path)
                if not isinstance(data, dict):
                    continue
                preview = (
                    data.get("summary") or data.get("reason") or data.get("note")
                    or data.get("verdict") or data.get("result") or ""
                )
                items.append({
                    "task": task_dir.name,
                    "kind": kind,
                    "round": rnd,
                    "ts": str(data.get("ts") or ""),
                    "mtime": core.mtime_str(path),
                    "verdict": data.get("verdict") or "",
                    "result": data.get("result") or "",
                    "preview": str(preview)[:200],
                })
            for rnd, kinds in rounds.items():
                if ("delivery" in kinds and "conclusion" not in kinds) or \
                   ("qa-reject" in kinds and "rework-assign" not in kinds):
                    pending += 1
    items.sort(key=lambda x: x["mtime"], reverse=True)
    return items[:80], pending


def collect_events(state: Path, tail: int = 60) -> list[dict]:
    path = state / "dispatch" / "events.jsonl"
    if not path.is_file():
        return []
    try:
        lines = [ln for ln in path.read_text(encoding="utf-8", errors="replace").splitlines() if ln.strip()]
    except OSError:
        return []
    out = []
    for line in reversed(lines[-tail:]):
        try:
            rec = json.loads(line)
            if isinstance(rec, dict):
                out.append(rec)
        except json.JSONDecodeError:
            continue
    return out


def collect_issues(state: Path) -> dict:
    base = state / "dispatch" / "issues"
    if not base.is_dir():
        return {"total": 0, "digest_count": 0}
    files = [p for p in base.iterdir() if p.is_file() and p.suffix == ".json"]
    return {
        "total": len(files),
        "digest_count": len([p for p in files if "digest" in p.name]),
    }


def collect_preflight(state: Path, staff: list[dict], preset: dict) -> dict:
    run = state / "run"
    checks: list[dict] = []
    expected: list[tuple[str, Path]] = []
    for rec in staff:
        if rec.get("status") != "active":
            continue
        wid = str(rec.get("window") or "")
        if not wid.startswith("worker"):
            continue
        sf = core.read_json(run / f"window-state-{wid}.json") or {}
        if str(sf.get("state") or "") in ACTIVE_STATES:
            continue
        expected.append((f"{wid} wait-assignment", run / f"assign-{wid}.lock"))
    expected.append(("code-reviewer wait-delivery", run / "wait-delivery-any.lock"))
    roles = preset.get("roles") or {}
    if "qa-reviewer" in roles.values():
        expected.append(("qa-reviewer wait-qa-review", run / "wait-qa-any.lock"))
    if "assistant" in roles.values():
        expected.append(("assistant wait-acceptance", run / "wait-acceptance-any.lock"))
    for label, path in expected:
        alive = path.is_file() and core.read_lock(path)["alive"]
        checks.append({"name": label, "ok": alive, "file": path.name})
    missing = [c["name"] for c in checks if not c["ok"]]
    return {"ok": not missing, "checks": checks, "missing": missing}


def _latest_log(log_dir: Path, tail_lines: int = 18) -> dict | None:
    if not log_dir.is_dir():
        return None
    files = sorted((p for p in log_dir.iterdir() if p.is_file() and LOG_RE.fullmatch(p.name)), reverse=True)
    if not files:
        return None
    f = files[0]
    lines = [core.clean_md_line(ln)[:260] for ln in core.read_text(f, tail=8000).splitlines()]
    lines = [ln for ln in lines if ln]
    return {"file": ln_rel(log_dir, f), "mtime": core.mtime_str(f), "lines": lines[-tail_lines:]}


def ln_rel(base: Path, path: Path) -> str:
    try:
        return path.relative_to(base).as_posix()
    except ValueError:
        return path.name


def _memory_summary(mem_file: Path) -> dict | None:
    if not mem_file.is_file():
        return None
    try:
        text = core.read_text(mem_file)
    except OSError:
        return None
    headings = [re.sub(r"^#+\s*", "", ln).strip() for ln in text.splitlines() if ln.startswith("#")]
    excerpt = []
    for ln in text.splitlines():
        raw = ln.strip()
        if not raw or raw.startswith("#") or raw.startswith(">"):
            continue
        excerpt.append(core.clean_md_line(ln)[:240])
        if len(excerpt) >= 5:
            break
    return {"headings": headings[:10], "excerpt": excerpt, "mtime": core.mtime_str(mem_file)}


def _recent_files(root: Path, max_items: int = 8) -> list[dict]:
    found = []
    for cur, dirs, files in os.walk(root):
        rel = os.path.relpath(cur, root)
        depth = 0 if rel == "." else rel.count(os.sep) + 1
        dirs[:] = [d for d in dirs if d not in core.SKIP_SCAN_DIRS and not d.startswith((".", "_"))]
        if depth >= 3:
            dirs[:] = []
        for fn in files:
            if fn.startswith(".") or fn.endswith((".pyc", ".log", ".tmp")):
                continue
            fp = os.path.join(cur, fn)
            try:
                st = os.stat(fp)
            except OSError:
                continue
            found.append((st.st_mtime, os.path.relpath(fp, root).replace(os.sep, "/"), st.st_size))
    found.sort(reverse=True)
    return [{"path": rel, "mtime": datetime.fromtimestamp(mt).strftime("%Y-%m-%d %H:%M:%S"),
             "age": max(0, int(time.time() - mt)), "size": size} for mt, rel, size in found[:max_items]]


def collect_projects(config: dict) -> list[dict]:
    out = []
    for item in config.get("projects") or []:
        if not isinstance(item, dict) or not item.get("path"):
            continue
        p = Path(str(item["path"])).expanduser()
        entry = {
            "id": str(item.get("id") or p.name),
            "name": str(item.get("name") or p.name),
            "path": str(p), "exists": p.is_dir(),
            "log": None, "memory": None, "recent_files": [], "checks": [], "errors": [],
        }
        if not entry["exists"]:
            entry["errors"].append("目录不存在")
            out.append(entry)
            continue
        raw_log = str(item.get("log_dir") or "").strip()
        log_dir = Path(raw_log).expanduser() if raw_log else None
        raw_mem = str(item.get("memory_file") or "").strip()
        mem_file = Path(raw_mem).expanduser() if raw_mem else (log_dir / "MEMORY.md" if log_dir else None)
        if log_dir:
            try:
                entry["log"] = _latest_log(log_dir)
            except OSError as exc:
                entry["errors"].append(f"日志读取失败: {type(exc).__name__}")
        if mem_file:
            try:
                entry["memory"] = _memory_summary(mem_file)
            except OSError as exc:
                entry["errors"].append(f"记忆读取失败: {type(exc).__name__}")
        try:
            entry["recent_files"] = _recent_files(p)
        except OSError as exc:
            entry["errors"].append(f"文件扫描失败: {type(exc).__name__}")
        ttl = int(config.get("checks_ttl") or 25)
        for chk in item.get("checks") or []:
            if isinstance(chk, dict) and chk.get("url"):
                entry["checks"].append(check_status(str(chk.get("name") or chk["url"]), str(chk["url"]), ttl))
        out.append(entry)
    return out


def count_events(state: Path) -> int:
    path = state / "dispatch" / "events.jsonl"
    if not path.is_file():
        return 0
    try:
        return sum(1 for ln in path.read_text(encoding="utf-8", errors="replace").splitlines() if ln.strip())
    except OSError:
        return 0


def collect_state(config: dict) -> dict:
    t0 = time.time()
    state = core.state_dir(config)
    root = core.root_dir(config)
    preset = load_preset(root)
    staff = load_staff(state)
    windows = collect_windows(state, staff, preset["roles"])
    locks = collect_locks(state)
    assignments = collect_assignments(state)
    signals, pending_signals = collect_signals(state)
    events = collect_events(state)
    issues = collect_issues(state)
    preflight = collect_preflight(state, staff, preset)
    projects = collect_projects(config)
    summary = {
        "windows_total": len(windows),
        "windows_online": len([w for w in windows if w["display"] in ("standby", "working", "assigned", "in_review")]),
        "active_tasks": len([w for w in windows if w["display"] in ("working", "assigned", "in_review")]),
        "done_total": sum(int(w["tasks_done"]) for w in windows),
        "assignments_open": len([a for a in assignments if not a["closed"]]),
        "pending_signals": pending_signals,
        "stale_locks": len([l for l in locks if l["stale"]]),
        "events_total": count_events(state),
        "issues_total": issues["total"],
        "preflight_ok": preflight["ok"],
    }
    result = {
        "server_time": core.now_iso(),
        "elapsed_ms": int((time.time() - t0) * 1000),
        "port": core.server_port(config),
        "state_dir": str(state),
        "root_dir": str(root),
        "preset": preset["active_preset"],
        "preset_label": preset["label"],
        "refresh_ms": int(config.get("refresh_ms") or 1000),
        "summary": summary,
        "preflight": preflight,
        "windows": windows,
        "locks": locks,
        "assignments": assignments,
        "signals": signals,
        "events": events,
        "issues": issues,
        "projects": projects,
    }
    if core.hide_paths(config):
        result["state_dir"] = "<state_dir>"
        result["root_dir"] = "<root_dir>"
        for proj in result["projects"]:
            proj["path"] = "<project>"
            for chk in proj.get("checks") or []:
                chk["url"] = "<hidden>"
    return result
