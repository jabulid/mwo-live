# 设计原理

`mwo-live` 是从一个本地项目状态看板演进而来的配套观测工具。原版只解析手写 Markdown 窗口板与工作日志；配套 `multi-window-orchestrator` 后，观测源改为调度内核真实落盘的状态文件，因此从「人写什么看什么」升级为「系统实际在做什么看什么」。

## 1. 核心原则

1. **严格只读**：采集器只调用 `read_text / read_json / stat / os.walk`，不创建目录、不写文件、不调用主包命令。单元测试用状态目录的 SHA-256 快照前后比对来守这条线。
2. **单一事实源**：主包状态目录 `.mwo/` 是唯一权威；看板不复写、不缓存业务状态，只在内存中对健康检查做短时缓存。
3. **进程在线 ≠ 业务在线**：沿用主包的设计，窗口状态由 `run/window-state-<window>.json` 的业务状态机与 `run/assign-<window>.lock` 的 PID 锁共同推导，而非只看某个进程是否存在。
4. **无中间件**：浏览器每秒请求一次 `/api/state`，服务端即时遍历状态目录并组装 JSON；无需 WebSocket、消息队列或数据库。
5. **默认安全**：仅回环绑定、无外部脚本/CDN、响应禁缓存、前端全量 HTML 转义。

## 2. 数据源映射

| 状态目录路径 | 看板字段 | 用途 |
|---|---|---|
| `config/presets.json`（主包根目录） | `preset`、`preset_label` | 当前窗口拓扑与角色映射 |
| `dispatch/staff.json` | `windows[].tasks_done / max_tasks / status` | 名册、班次额度与完成计数 |
| `run/window-state-<window>.json` | `windows[].business_state / task / round / ts` | 业务状态机（`assigned/working/in_review/...`） |
| `run/assign-<window>.lock` | `windows[].standby_alive`、预检项 | 待命等待进程是否在线 |
| `run/*.lock` | `locks[]` | PID 锁全量巡检、标记 `STALE` |
| `dispatch/assignments/*.json`、`acks/`、`closed/`、`reassigned/` | `assignments[]` | 派工链路与是否 ACK / 结单 / 改派 |
| `signals/<task>/*.json` | `signals[]`、`summary.pending_signals` | 写一次的信号；按 `delivery` 无 `conclusion`、`qa-reject` 无 `rework-assign` 推算待处理数 |
| `dispatch/events.jsonl` | `events[]`、`summary.events_total` | 追加式事件流，尾部 60 条反向展示 |
| `dispatch/issues/*.json` | `issues` | 用户问题通道条目计数 |

附加观测项目的 `log_dir / memory_file / recent_files / checks` 与调度状态完全隔离，仅作进度参考。

## 3. 窗口状态推导优先级

对每个名册窗口，按以下顺序确定展示状态：

1. 业务状态为 `working / in_review`，或存在 `working-<window>.json` → `working / in_review`；
2. 业务状态为 `assigned` → `assigned`（等待 ACK，含宽限期）；
3. 存在 `assign-<window>.lock` 且其中 PID 存活 → `standby`（后台等待已挂起）；
4. 名册状态为 `retired` → `retired`；
5. 其余 → `no_state`（提示需回到对应窗口重新挂起）。

未在名册中但存在状态文件的窗口也会以 `unregistered` 展示，便于发现残留。

## 4. 预检复算

看板不调用 `python -m mwo preflight`，而是按同一规则只读复算：对每个 `active` 且非忙碌的 `worker*` 检查 `assign-<window>.lock`，再检查 `wait-delivery-any.lock`、按预设检查 `wait-qa-any.lock` / `wait-acceptance-any.lock`。每项同时校验 PID 存活，因此「有锁但进程已死」会被判为 `MISSING`，与命令行口径一致。

## 5. 前端更新策略

- 每秒轮询 `/api/state`，计算业务字段签名；无变化时不重绘 DOM，避免闪烁与滚动位置丢失；
- 时钟独立每 500ms 刷新，并显示距上次成功同步的秒数；
- 连接失败时切换为「连接中断，重试中」，恢复后自动重新渲染；
- 深浅色跟随系统 `prefers-color-scheme`，所有动态文本经 HTML 转义。

## 6. 与命令行工具的取舍

| 场景 | 推荐 |
|---|---|
| 查看全局态势、发现卡住的窗口 | `mwo-live` 看板 |
| 精确排查某个信号或执行动作 | `python -m mwo status / presence / events / watchdog --clean` |
| 需要证据文件与日志归档 | 主包审查目录与事件日志 |

看板只观测、不操作；任何派工、返工、结单与清锁都应由对应角色窗口按协议执行。

## 7. 演示隐私模式

看板默认展示真实状态目录路径，便于本地定位问题；对外截屏、录屏时可用 `hide_paths` 或 `MWO_LIVE_HIDE_PATHS=1` 把 `state_dir / root_dir / projects[].path` 替换为 `<state_dir> / <root_dir> / <project>`、把健康检查 URL 替换为 `<hidden>`。脱敏在采集出口统一执行，前端无需特殊分支，因此演示图与实际渲染来自同一套代码。
