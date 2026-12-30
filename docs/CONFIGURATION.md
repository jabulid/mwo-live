# 配置指导

## 1. 目录与文件

```text
mwo-live/
├── config.json              # 默认配置（端口、状态目录、附加观测项目）
├── mwo_live/
│   ├── core.py              # 配置解析、只读文件原语、PID 存活检测
│   ├── collector.py         # 状态采集与附加项目观测
│   ├── server.py            # 本地只读 HTTP 服务
│   ├── dashboard.html       # 单页看板（无外部依赖）
│   └── __main__.py          # python -m mwo_live 入口
├── launch.vbs               # Windows 启动器（探测服务 → 启动 → 打开应用窗口）
├── mwo-live.vbs             # 双击入口
├── docs/                    # 设计原理、配置指导、赞赏码
└── tests/                   # 采集、只读与 HTTP 测试
```

## 2. config.json 字段

| 字段 | 类型 | 默认 | 说明 |
|---|---|---|---|
| `refresh_ms` | int | `1000` | 前端轮询间隔（毫秒） |
| `port` | int | `17645` | 监听端口，仅回环绑定 |
| `state_dir` | string | `".mwo"` | 主包状态目录；相对路径按启动时的当前工作目录解析 |
| `root_dir` | string | `""` | 主包根目录（读取 `config/presets.json`）；留空则取 `state_dir` 的父目录 |
| `hide_paths` | bool | `false` | 隐藏本机路径与健康检查 URL，用于截图/演示/对外分享 |
| `projects` | array | `[]` | 附加观测项目，见第 4 节 |

示例：

```json
{
  "refresh_ms": 1000,
  "port": 17645,
  "state_dir": "../multi-window-orchestrator/.mwo",
  "root_dir": "../multi-window-orchestrator",
  "hide_paths": false,
  "projects": []
}
```

## 3. 环境变量与命令行

环境变量优先级高于 `config.json`：

| 变量 | 说明 |
|---|---|
| `MWO_STATE` | 覆盖 `state_dir`，与主包使用同名变量，便于共用 |
| `MWO_ROOT` | 覆盖 `root_dir` |
| `MWO_LIVE_PORT` | 覆盖监听端口 |
| `MWO_LIVE_HOST` | 仅接受 `127.0.0.1` / `localhost` / `::1`，其他值强制回落到 `127.0.0.1` |
| `MWO_LIVE_CONFIG` | 指定其他配置文件路径 |
| `MWO_LIVE_HIDE_PATHS` | `1/true/yes/on` 开启路径隐藏，`0/false/no/off` 关闭；未设置时取 `hide_paths` |

```bash
python -m mwo_live                       # 按 config.json 启动
python -m mwo_live --state /path/.mwo    # 临时指定状态目录
python -m mwo_live --port 18080          # 临时换端口
python -m mwo_live --check               # 单次输出状态 JSON，不启动服务
```

服务端口已被占用时静默退出，由已运行的实例继续服务（与 Windows 双击启动器配合，避免重复进程）。

## 4. 附加观测项目

`projects` 数组中的每一项都是可选的，与联动状态互不干扰：

```json
{
  "projects": [
    {
      "id": "demo",
      "name": "Demo Workspace",
      "path": "../demo",
      "log_dir": "../demo/logs",
      "memory_file": "",
      "checks": [
        { "name": "local app", "url": "http://127.0.0.1:8080/health" }
      ]
    }
  ]
}
```

| 字段 | 说明 |
|---|---|
| `id` / `name` | 项目标签 ID 与显示名；`name` 留空则取目录名 |
| `path` | 项目根目录，用于扫描最近修改文件（深度 ≤ 3，跳过常见依赖与构建目录，最多 8 条） |
| `log_dir` | 日志目录，读取其中最新的 `YYYY-MM-DD.md` 尾部 18 行；留空则不读取日志 |
| `memory_file` | 记忆摘要文件；留空则取 `<log_dir>/MEMORY.md`（未配置 `log_dir` 时不读取） |
| `checks` | 可选 HTTP GET 健康检查，超时 4 秒、后台缓存 25 秒，失败只显示状态 |

> 不配置 `projects` 时，看板只显示联动状态，完全不访问任何其他目录。

## 5. Windows 启动器

- 双击 `mwo-live.vbs` → 转调 `launch.vbs`；
- 启动器先向 `http://127.0.0.1:<port>/api/ping` 探活，未存活才用 `pythonw.exe -m mwo_live` 无窗口启动；
- Python 查找顺序：`PATH` 中的 `pythonw.exe` → `%LOCALAPPDATA%\Programs\Python\*\pythonw.exe` → `%ProgramFiles%\Python3*`；找不到时给出提示；
- 浏览器优先 Chrome / Edge 的 `--app` 独立窗口；
- 端口读取 `%MWO_LIVE_PORT%`（空则 17645），环境变量会自动继承给服务子进程；
- 启动器不含任何硬编码的用户目录或 Python 绝对路径。

## 6. 跨平台与排错

Windows / macOS / Linux 均可直接运行 `python -m mwo_live`（Python 3.10+，仅标准库）；macOS / Linux 无 VBS，可用系统服务或 shell 后台启动。

| 现象 | 原因 | 处置 |
|---|---|---|
| 页面显示 `no_state` | 窗口未挂起对应 `wait-*`，或名册已重建 | 回到该角色窗口重新挂起；主包执行 `python -m mwo status` 核对 |
| 预检 `PREFLIGHT_FAIL` | 待命锁缺失，或锁内 PID 已退出 | 重挂对应 `wait-*`；残留锁用主包 `watchdog --clean` 处理 |
| `STALE` 锁 | 锁内 PID 已不存在 | 主包执行 `python -m mwo watchdog --clean` |
| 看板一直「连接中」 | 服务未启动或端口被占 | `python -m mwo_live --check` 验证配置；换端口设 `MWO_LIVE_PORT` |
| 看不到预设名 | `MWO_ROOT` 未指向主包根目录 | 设置 `MWO_ROOT` 或在 `config.json` 填 `root_dir` |
| 项目日志为空 | `log_dir` 下无 `YYYY-MM-DD.md` | 配置实际日志目录或 `memory_file` |

## 7. 安全提醒

- 不要把 `mwo-live` 暴露到公网，也不要把 `MWO_LIVE_HOST` 改成非回环地址（程序会强制回落）；
- 状态目录与日志中可能包含你的本地路径或业务文本，公开发布仓库时请保持 `config.json` 中的 `projects` 为空、不要提交真实状态目录；
- 健康检查 URL 会发起真实 GET 请求，只填写你信任的地址。
