# 使用手册

本手册覆盖 `mwo-live` 的启动、与主包 `multi-window-orchestrator` 联动的完整流程、看板各区域读法、日常值守与排障。

> 记住边界：**mwo-live 只读观测**；派工、交付、审查、返工、结单、清锁都在主包中由对应角色窗口执行。

---

## 1. 三种启动方式

前提：Python 3.10+，两个包放在同一工作目录（或已知各自路径）。

### 1.1 命令行直启（Windows / macOS / Linux 通用）

```bash
# 在主包工作目录直接启动（默认读取 ./.mwo 与 ./config/presets.json）
cd <工作目录>/multi-window-orchestrator
python -m mwo_live

# 或从任意位置启动，显式指定主包状态目录
cd <工作目录>/mwo-live
python -m mwo_live --state <工作目录>/multi-window-orchestrator/.mwo
```

浏览器打开 `http://127.0.0.1:17645/`。端口被占用时服务静默退出，由已运行实例继续服务。

### 1.2 Windows 双击启动

1. 在 `config.json` 中把 `state_dir` / `root_dir` 指向主包，或设置系统/会话环境变量 `MWO_STATE`；
2. 双击 `mwo-live.vbs`；
3. 启动器先探测 `/api/ping`，未存活则用 `pythonw.exe -m mwo_live` 无窗口启动，再用 Chrome / Edge 的 `--app` 模式打开独立窗口；
4. 关闭窗口不影响后台服务，下次双击直接复用。

如需换端口，设置环境变量 `MWO_LIVE_PORT`（启动器会自动读取并传给服务子进程）。

### 1.3 后台常驻 / 单次诊断

```bash
# 后台常驻（宿主支持后台任务时，用 run_in_background=true）
python -m mwo_live --state <状态目录>

# 单次输出当前状态 JSON，不启动服务（适合脚本巡检与排错）
python -m mwo_live --state <状态目录> --check
```

---

## 2. 从零跑一轮联动并观测

下面是一套最小可复现流程，用来理解「主包写状态 → 看板实时变化」的对应关系。命令在主包目录执行。

### 2.1 初始化预设与各窗口挂起

```bash
python -m mwo preset --list
python -m mwo preset --apply standard --reset-counters
```

每个角色在**自己的窗口**后台挂起（宿主需支持后台进程结束即唤醒会话）：

```bash
python -m mwo wait-event --poll 2 --timeout 600       # director
python -m mwo wait-assignment --window worker-1       # worker-1
python -m mwo wait-assignment --window worker-2       # worker-2
python -m mwo wait-assignment --window worker-3       # worker-3
python -m mwo wait-delivery --poll 2                  # code-reviewer
python -m mwo wait-qa-review --poll 2                 # qa-reviewer
```

此时打开看板：
- 顶部「在线窗口」显示 `6/6`（名册 3 个 worker + 代码/实测审查）；
- 右侧「提交前预检」为 `PREFLIGHT_OK`，逐项列出待命锁 `OK`；
- 「PID 锁与残留」显示全部 `ALIVE`，残留锁 `0`。

### 2.2 派工 → ACK → 交付

```bash
python -m mwo assign --task demo-01 --window worker-1 --pack briefs/demo-01.md --title "示例任务 A"
python -m mwo ack --window worker-1 --task demo-01
python -m mwo deliver --task demo-01 --round 1 --summary "完成首版"
```

看板变化：
- worker-1 从 `standby` 变为 `working`，卡片显示 `r1 · demo-01`；
- 「派工与 ACK」新增 `demo-01 → worker-1`，状态从 `assigned` 变为 `working`；
- 「信号流」出现 `delivery-r1`；顶部「待处理信号」变为 `1`；
- 「实时事件流」尾部新增 `assignment`、`ack`、`delivery`。

### 2.3 代码审查 fail → 显式返工

代码审查角色产出 `reviews/demo-01/r1/review-report.md` 与 `issue-list.md` 后：

```bash
python -m mwo conclude --task demo-01 --round 1 --verdict fail \
  --p0 0 --p1 1 --reason "边界条件未处理" --report-dir reviews/demo-01/r1
python -m mwo rework-assign --task demo-01 --round 1 --window worker-2 \
  --note "由 worker-2 按问题清单整改"
python -m mwo ack --window worker-2 --task demo-01
python -m mwo deliver --task demo-01 --round 2 --summary "修复并补自测"
```

看板变化：
- 「信号流」依次出现 `conclusion-r1 (fail)`、`rework-request-r1`、`rework-assign-r1`、`delivery-r2`；
- worker-2 接管任务，`in_review` 状态出现在「窗口状态板」；
- 事件流中 `FAIL` 类事件以红色标识，`REWORK` 类以琥珀色标识。

### 2.4 审查通过 → 实测 → 结单

```bash
python -m mwo conclude --task demo-01 --round 2 --verdict pass \
  --p0 0 --p1 0 --report-dir reviews/demo-01/r2
python -m mwo qa-review --task demo-01 --round 2 --result pass --evidence evidence/demo-01
python -m mwo accept-confirm --task demo-01 --round 2
```

看板变化：
- 「待处理信号」回落为 `0`，`demo-01` 在「派工与 ACK」显示 `closed`；
- worker-2 的「班次额度」进度条 +1，「完成计数」+1；
- 事件流尾部出现 `qa_passed`、`accept_confirmed`、`task_closed`。

---

## 3. 看板区域逐项解读

| 区域 | 看什么 | 异常信号 |
|---|---|---|
| 顶部统计 | 在线窗口、活跃任务、待处理信号、残留锁、完成计数、事件累计 | 残留锁 > 0、待处理信号长期不降 |
| 预设徽标 / `PREFLIGHT` | 当前窗口拓扑、待命锁是否齐备 | `PREFLIGHT_FAIL` 表示某角色窗口掉线，此时不应跨窗口提交 |
| 窗口状态板 | 每个窗口的 `standby / assigned / working / in_review / no_state / retired`、当前任务轮次、班次额度 | `no_state` 且非 retired → 对应会话需要重挂 `wait-*` |
| 派工与 ACK | 每个任务的归属、标题、是否 ACK / 结单 / 改派 | `assigned` 长期未 ACK（超过宽限期会被 `auto-recover` 改派） |
| 信号流（写一次） | 按任务与轮次展示 `delivery / conclusion / qa-* / rework-*` 与摘要 | 同轮出现多个 `conclusion`，或 `delivery` 长时间无 `conclusion` |
| 实时事件流 | 最近 60 条追加事件，红=失败、绿=通过、琥珀=返工/退休 | 连续 `FAIL` 或 `STANDBY_MISSING` |
| PID 锁与残留 | 每个 `*.lock` 的 PID 与进程存活 | `STALE` → 主包执行 `watchdog --clean` |
| 附加项目观测 | 仅在 `config.json` 配置了 `projects` 时出现：日志、记忆摘要、最近文件、健康检查 | `down` 或「目录不存在」 |

**状态推导优先级**（记住这条就不会误判）：业务状态机 `working / in_review` > `assigned` > 待命锁存活 `standby` > `retired` > `no_state`。因此「有锁但在干活」会显示为工作态，而不是待命态。

---

## 4. 日常值守工作流

**开工**
1. 打开看板，确认 `PREFLIGHT_OK`、残留锁 `0`；
2. 确认预设与当日计划一致（顶部预设徽标）；
3. 对照「窗口状态板」确认所有需要的角色窗口 `standby` 或忙碌。

**过程中**
1. 盯「活跃任务」与「待处理信号」：有 `delivery` 无 `conclusion` 说明代码审查角色未落结论；
2. 盯 `conclusion fail` 与 `rework-assign`：返工必须由协调窗口显式分派，不能自行开下一轮；
3. 盯「完成计数」与班次额度：接近 `max_tasks` 的窗口会发起下班申请，需要协调窗口批复。

**收工**
1. 确认没有未结的 `assigned / working / in_review` 窗口；
2. 查看事件流末尾是否有异常 `FAIL / STALE`；
3. 如需停止监控台，结束 `python -m mwo_live` 进程即可，不影响主包状态目录。

---

## 5. 典型排障

| 现象 | 含义 | 在主包中的处置 |
|---|---|---|
| `PREFLIGHT_FAIL` + 某项 `MISSING` | 对应角色没挂 `wait-*`，或锁内 PID 已死 | 回到该角色窗口重新挂起对应 `wait-*` |
| 窗口显示 `no_state` | 名册中该窗口既无业务状态也无存活待命锁 | 同上；确认会话未被关闭 |
| 残留锁 > 0 / 看到 `STALE` | 锁内 PID 已退出但锁文件残留 | `python -m mwo watchdog --clean` |
| 「待处理信号」长期 > 0 | 有 `delivery` 未落 `conclusion`，或 `qa-reject` 未分派返工 | 代码审查角色按协议落结论；fail 后由协调窗口 `rework-assign` |
| 看不到预设名 | `MWO_ROOT` 未指向主包根目录 | 设置 `MWO_ROOT` 或 `config.json` 的 `root_dir` |
| 看板一直「连接中」 | 服务未启动或端口被占 | `python -m mwo_live --check` 验证配置；设 `MWO_LIVE_PORT` 换端口 |
| 页面数据比命令行旧 | 浏览器缓存或轮询被暂停 | 看板每秒轮询且响应 `no-store`；刷新页面即可 |

---

## 6. 截图与对外演示模式

需要截图、录屏或分享界面时，开启路径隐藏，避免暴露本机目录与健康检查地址：

```bash
MWO_LIVE_HIDE_PATHS=1 python -m mwo_live --state <状态目录>
```

或在 `config.json` 中设置 `"hide_paths": true`。开启后：
- 状态目录、根目录、附加项目路径显示为 `<state_dir>`、`<root_dir>`、`<project>`；
- 健康检查 URL 显示为 `<hidden>`；
- 任务 ID、轮次、状态与事件文本照常显示，便于演示。

本仓库 `docs/screenshots/` 中的示例图即由虚构演示状态 + 该模式生成。

---

## 7. 一键部署口令

把下面这句话发给你的 AI 编码助手 / Agent 工具，即可自动完成部署并与主包联动：

```text
请把 multi-window-orchestrator 与 mwo-live 两个仓库放到同一工作目录，先读两个仓库的 README.md 和 mwo-live/docs/CONFIGURATION.md，然后分别在两个仓库执行 `python -m unittest discover -s tests -v` 确认自测通过，接着在 multi-window-orchestrator 中执行 `python -m mwo preset --apply standard --reset-counters` 初始化预设，并用 `MWO_STATE=<工作目录>/multi-window-orchestrator/.mwo python -m mwo_live` 以 run_in_background=true 启动只读监控台，最后请求 `http://127.0.0.1:17645/api/state` 校验 preset 与 windows 字段并汇报访问地址；全程只读取状态目录，不修改业务代码、不跳过任何确认门。
```

---

## 8. 命令速查

| 目的 | 命令 |
|---|---|
| 启动看板 | `python -m mwo_live [--state DIR] [--port N]` |
| 单次状态 JSON | `python -m mwo_live --check` |
| 指定配置文件 | `python -m mwo_live --config <path>` |
| 隐藏本机路径 | `MWO_LIVE_HIDE_PATHS=1 python -m mwo_live` |
| 跑测试 | `python -m unittest discover -s tests -v` |
| 主包预检 / 在线状态 | `python -m mwo preflight` / `python -m mwo presence` |
| 主包清理残留锁 | `python -m mwo watchdog --clean` |
