# mwo-live

> [**multi-window-orchestrator**](https://github.com/jabulid/multi-window-orchestrator) 的配套实时监控台：
> 把多个 AI 对话窗口的**在线状态、派工、ACK、信号、事件流与待命锁**呈现在一个本地只读页面里。
> 纯 Python 标准库实现，无数据库、无第三方依赖、无 CDN，仅绑定 `127.0.0.1`。

## 为什么需要它

多窗口联动运行时，状态分散在状态目录的多个文件里：名册、窗口状态机、PID 锁、派工、信号、事件日志。命令行虽然能逐个查看，但很难一眼判断「谁在干活、哪张卡在待审、哪个等待进程已掉线」。

`mwo-live` 不参与调度，只做一件事：**实时、只读地把这些文件翻译成一屏可观测的状态**，并在数据变化时自动刷新（默认每秒轮询）。

## 特性

| 能力 | 说明 |
|---|---|
| 窗口状态板 | 合并名册 + 业务状态机 + PID 锁，区分 `standby / assigned / working / in_review / no_state / retired`，附班次完成额度 |
| 派工与 ACK | 展示所有派工、是否已 ACK、是否结单、是否被改派 |
| 信号流 | 按任务/轮次列出写一次的信号文件，突出 `delivery / conclusion / qa-*` 与退回原因 |
| 实时事件流 | 尾部 60 条事件，按 pass / fail / warn 着色 |
| 提交前预检 | 本地复算 `preflight`：列出每个应挂起的 `wait-*` 待命锁是否存活，给出 `PREFLIGHT_OK / FAIL` |
| 锁与残留巡检 | 扫描全部 PID 锁并校验进程存活，标记 `STALE` |
| 附加项目观测 | 可选配置额外项目，查看最新工作日志、记忆摘要、最近文件活动与 HTTP 健康检查（后台缓存 25 秒，不阻塞看板） |
| 一键启动 | Windows 双击 `mwo-live.vbs` 自动起服务并打开独立应用窗口；跨平台可用 `python -m mwo_live` |
| 演示隐私模式 | `hide_paths` 开启后隐藏本机路径与健康检查 URL，适合截屏、录屏或对外分享 |

## 界面示例

以下截图来自一份**完全虚构的演示状态**（`standard` 预设、两个示例任务、一份示例观测项目），已开启隐私模式隐藏本机路径：

![主视图：窗口状态板、提交前预检、派工与事件流](docs/screenshots/overview.png)

下半部分展示写一次的信号流、PID 锁存活巡检与附加项目观测：

![下半部分：信号流、PID 锁与附加项目观测](docs/screenshots/detail-lower.png)

界面跟随系统深浅色主题：

![深色主题视图](docs/screenshots/overview-dark.png)

## 与主包的关系

```text
multi-window-orchestrator/   ← 调度内核（assign / ack / deliver / conclude / wait-*）
        │  写入 .mwo/（MWO_STATE）
        ▼
   .mwo/run/  .mwo/dispatch/  .mwo/signals/
        │  只读采集（不写、不执行）
        ▼
mwo-live/                     ← 本监控台（127.0.0.1:<port>）
```

两者完全独立发布；监控台只依赖状态目录的文件协议，不 import 主包代码。只要 `MWO_STATE` 指向同一个目录，就能即插即用。

**仓库互链**：调度内核 [multi-window-orchestrator](https://github.com/jabulid/multi-window-orchestrator)（[设计原理](https://github.com/jabulid/multi-window-orchestrator/blob/main/docs/DESIGN.md)｜[使用方法](https://github.com/jabulid/multi-window-orchestrator/blob/main/docs/USAGE.md)｜[配置指导](https://github.com/jabulid/multi-window-orchestrator/blob/main/docs/CONFIGURATION.md)）⇄ 本监控台 [mwo-live](https://github.com/jabulid/mwo-live)。

## 快速开始

假设两个包放在同一父目录下：

```bash
# 1. 在主包中初始化预设（示例 minimal）
cd ../multi-window-orchestrator
python -m mwo preset --apply minimal --reset-counters

# 2. 启动监控台，指向主包状态目录
cd ../mwo-live
python -m mwo_live --state ../multi-window-orchestrator/.mwo
```

浏览器打开 `http://127.0.0.1:17645/`。

也可以不传参数：在主包工作目录中运行 `python -m mwo_live`（或把启动命令的 `--state` 换成环境变量 `MWO_STATE`），默认读取当前目录下的 `.mwo`。

**Windows 双击**：设置环境变量 `MWO_STATE` 指向主包状态目录后，双击 `mwo-live.vbs` 即可；也可在 `config.json` 的 `state_dir` 中固定该目录。

**单次诊断**（不启动服务，直接输出当前状态 JSON）：

```bash
python -m mwo_live --state <状态目录> --check
```

完整操作流程（含从零跑一轮联动、看板各区域怎么读、日常值守与排错）见 [使用手册](docs/USAGE.md)。

## 一键部署口令

把下面这句话发给你的 AI 编码助手 / Agent 工具，即可自动完成部署并与主包联动：

```text
请把 multi-window-orchestrator 与 mwo-live 两个仓库放到同一工作目录，先读两个仓库的 README.md 和 mwo-live/docs/CONFIGURATION.md，然后分别在两个仓库执行 `python -m unittest discover -s tests -v` 确认自测通过，接着在 multi-window-orchestrator 中执行 `python -m mwo preset --apply standard --reset-counters` 初始化预设，并用 `MWO_STATE=<工作目录>/multi-window-orchestrator/.mwo python -m mwo_live` 以 run_in_background=true 启动只读监控台，最后请求 `http://127.0.0.1:17645/api/state` 校验 preset 与 windows 字段并汇报访问地址；全程只读取状态目录，不修改业务代码、不跳过任何确认门。
```

## 配置速览

`config.json`（示例）：

```json
{
  "refresh_ms": 1000,
  "port": 17645,
  "state_dir": ".mwo",
  "root_dir": "",
  "hide_paths": false,
  "projects": []
}
```

常用环境变量（优先级高于配置文件）：

| 变量 | 作用 | 默认 |
|---|---|---|
| `MWO_STATE` | 主包状态目录 | `./.mwo` |
| `MWO_ROOT` | 主包根目录（用于读预设） | `MWO_STATE` 的父目录 |
| `MWO_LIVE_PORT` | 监听端口 | `17645` |
| `MWO_LIVE_HOST` | 仅允许回环地址 | `127.0.0.1` |
| `MWO_LIVE_CONFIG` | 指定配置文件路径 | 同目录 `config.json` |
| `MWO_LIVE_HIDE_PATHS` | 设为 `1` 隐藏本机路径与检查 URL（截图/分享用） | 取 `config.json` 的 `hide_paths`，默认 `false` |

`projects` 可追加任意数量的附加观测项目，见 [配置指导](docs/CONFIGURATION.md)。

## 只读与安全边界

- 只读状态目录与观测目录，**从不写入任何文件、不执行任何项目代码**；
- 仅监听 `127.0.0.1`（配置非回环地址会被强制纠正），无鉴权、无外部网络访问；
- 附加 HTTP 健康检查仅对 `projects[].checks` 显式填写的 URL 发起 GET，超时 4 秒、后台缓存 25 秒；
- 响应头统一 `Cache-Control: no-store` 与 `X-Content-Type-Options: nosniff`；前端全部文本转义，无 CDN 与外部脚本。

## 运行测试

```bash
python -m unittest discover -s tests -v
```

覆盖空状态、完整状态采集与**状态目录哈希不变**的只读断言、预检判定、回环地址限制与 HTTP 端点。

详细原理见 [设计原理](docs/DESIGN.md)，完整操作流程见 [使用手册](docs/USAGE.md)，配置项与排错见 [配置指导](docs/CONFIGURATION.md)。

## 许可

采用 **AGPL-3.0 + 商业双许可**，详见 [LICENSE](LICENSE) 与 [许可与商业授权](LICENSING.md)。

- **开源使用**：按 [AGPL-3.0](LICENSE) 免费使用、修改与分发（含商业用途）；衍生作品须同样开源，通过网络提供服务时须按第 13 条提供对应源码。
- **商业授权**：需要闭源集成、专有部署或不承担 AGPL 开源义务时，请发邮件至 **benjamin96@sina.com** 单独申请授权，范围与费用另行约定。
- 自愿赞赏不构成商业授权，详见下方「赞赏作者」。

## ☕ 赞赏作者

如果这个看板帮你少盯了几个窗口，不妨请作者喝杯咖啡 ☕。你的每一份支持，都是我持续维护与更新的动力。

![微信赞赏码](docs/donate-wechat.jpg)
