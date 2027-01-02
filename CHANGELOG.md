# 版本记录

[发布页](https://github.com/risingstarmier/opportunity-radar-oss/releases) · [更新步骤](docs/getting-started.md#更新并保留数据)

## 2.2.0-beta.1 · 2027-01-02（预发布审核版）

- **独立原生桌面应用与跨平台架构**：引入 Tauri 2 + Rust 宿主与 Python/FastAPI sidecar（支持系统托盘、单实例锁、动态回环端口、一次性票据 `WindowGate` 鉴权与移除冗余 `Windows` 标签）；补齐 macOS 跨平台适配（`~/Library/Application Support/OpportunityRadarBeta`、Dock 重开唤醒、Login Keychain 密封后端 `__or_keychain_v1__`、POSIX `fcntl.flock` / `SIGTERM` 与 `.app`/`.dmg` 打包脚本）及 GitHub Actions 多平台 CI / Draft Release 流水线。
- **Apple HIG 视觉精修与 WCAG AA 对比度**：重构 5 层结果卡片层级与深色 Spotlight 风格半透明搜索条；浅/深色色板通过 WCAG AA 自动化对比度核验，补充全局焦点环、减动效支持与 66ch 阅读桌行宽；优化克制空态（显式列出筛选条件与一键「清除筛选 · 扩大范围」）；补齐 Hacker News 岗位中文化标题与 MLH 黑客松名称清理；全断点 `320–1280px` 零横向溢出。
- **双雷达互斥、事件聚类与无 Key 优先**：后端 `radar_scope.py` 统一判定科研/就业/待分类并支持人工改归属；就业详情补齐「分析原文」与无 Key 受控提示；独立事件时间线与跨重启持久化手动拆分；修复信源启停锁步同步与仅重试失败启用源。
- **性能拆包与签名更新协议**：前端 11 个次级弹窗/抽屉按需 `React.lazy` 拆包与 vendor 分块（主入口 JS 850.44 kB → 179.80 kB，-78.9%）；通过 10,000 条记录隔离基准压测（峰值内存 83.1 MiB）。新增纯标准库 RFC 8032 Ed25519 + SHA-256 签名更新协议、离线签名 CLI 与升级前自动校验备份回滚机制。详见 [PROGRESS.md](PROGRESS.md)、[docs/MACOS-SETUP.md](docs/MACOS-SETUP.md) 与 [docs/RELEASE-GUIDE.md](docs/RELEASE-GUIDE.md)。

**English** — Native Tauri 2 + Rust desktop beta with cross-platform Windows/macOS architecture (DPAPI + macOS Login Keychain, POSIX sidecar locks, `.app`/`.dmg` build pipeline, multi-OS GitHub Actions Draft Release), Apple HIG visual & WCAG AA refinement (5-layer cards, dark Spotlight search bar, calm empty states, localized HN/MLH headlines, zero overflow from 320px to 1280px), 78.9% main JS bundle reduction (`179.80 kB`) verified at 10,000 records, and an RFC 8032 Ed25519 + SHA-256 signed update protocol with automatic pre-upgrade backups.

## 2.1.0 · 2027-01-01

- 科研和就业共用一套结果卡片。区分博士与博士后、硕博合招与单一学位、岗位与目录。详情保留资格条件和原文，列表优先显示机构、地点、资助或薪资和时限。
- 引入 SQLite FTS5 增量索引、BM25、中英文检索规则和可选语义检索。AI 筛选限于当前候选范围。没有配置模型时仍可本地搜索。
- 完善移动端高级筛选、推荐顺序、中文速览和星图。保留简约版、双看板、申请管理、Windows 和 Docker。
- 升级前备份数据。回退请用 [v1.9.0](https://github.com/risingstarmier/opportunity-radar-oss/releases/tag/v1.9.0) 及升级前的资料副本。[验证记录](PROGRESS.md)

**English** — Shared research and job cards, mobile filters, incremental FTS5 search, scoped model reranking and optional semantic retrieval. Back up the profile before upgrading. Restore the matching backup if returning to 1.9.0.

> 以下 2.0.x 记录了本次发布包含的本地迭代。

## 2.0.3 · 2027-01-01

移动端卡片横向溢出修复，中文关键词标题覆盖补齐（本地审核版，未发布）。

- 移动端卡片网格改为可收缩轨道（`minmax(0, 1fr)`），卡片与就业卡片标题按钮约束到容器宽度；「原题」次级行单行省略，390px 宽度不再横向溢出或被裁切。
- AI 搜索状态条在 ≤600px 改为纵向堆叠（状态文字占满一行、操作按钮换行排列），修复 390px 下多操作时文字被挤成竖排的问题。
- 申请进度、AI 助理聚焦条、命令面板和星图/时间轴/地图视图统一优先使用 `card.headline`；详情页不再重复显示原文标题，且「原题 ·」行改用次级正文色。
- 修正关键词词典：`dark sector` → 暗区、`fpga` → FPGA，补充 `deal operations` 交易运营与通用 `strategist` 策略师；机构兜底不再把招聘网站或「城市, 州」文本当作雇主，同时保留 `institution == platform` 的真实雇主（如 Anthropic）与会议名（如 ICML）。
- 新增对应回归测试，并为 2.0.0–2.0.2 补齐版本记录。

**English** — 2.0.3 fixes mobile horizontal overflow for Chinese keyword headlines (shrinkable grid tracks, constrained original-title line and job card button), stacks the AI search status bar on ≤600px, rolls `card.headline` into applications, assistant focus, command palette and map/timeline/star views, de-duplicates the original title in details, and corrects dictionary/fallback terms (keeping real employers whose `institution == platform`) with regression tests.

## 2.0.2 · 2027-01-01

中文关键词速览标题（本地审核版，未发布）。

- 新增 `card_headlines.py`，从原文标题提取可核对的「方向 · 岗位／项目类型」中文关键词标题，作为可选字段 `card.headline`、`headline_kind`、`headline_keywords` 返回；原有字段、索引和排序输入不变。
- 科研/就业卡片、详情与简约阅读优先显示中文主标题，并在下方以「原题 ·」保留原文；来源本身为中文的标题优先保留。

**English** — 2.0.2 adds concise Chinese keyword headlines (`card.headline`) extracted from source titles, shown on research/employment cards, details and the reading view with the original title beneath.

## 2.0.1 · 2027-01-01

卡片展示层修复（本地审核版，未发布）。

- 新增展示层 `card.title`、`card.intro` 与类型字段，卡片、详情和简约阅读统一使用；`zh_title` 与推荐输入保持不变。
- 已有中文标题/摘要与专业术语对照优先；术语不忠实或残缺时回退原文，不用逐词机译作为主标题。

**English** — 2.0.1 introduces a presentation-only card layer (`card.title`, `card.intro`) with faithful localization that falls back to the source rather than guessing a translation.

## 2.0.0 · 2027-01-01

发现与中文卡片收尾（本地审核版，未发布）。

- 修复四组口语检索（配音、顶夸克、全栈、产品研发），扩充双语术语与查询规则，区分职位 URL 中有意义的参数。
- 双看板独立筛选并扩大读取候选上限；资料卡片优先显示已验证的中文标题与摘要，支持可选本机英译中模型。

**English** — 2.0.0 finalizes discovery, colloquial-query fixes and Chinese card presentation for the local review line.

## 1.9.0 · 2026-12-31

- Windows x64 新增 [Setup.exe](https://github.com/risingstarmier/opportunity-radar-oss/releases/download/v1.9.0/Setup.exe)，内置运行环境。支持桌面启动、单实例、端口冲突自动切换和控制中心退出。
- 安装程序与个人数据分离。升级前校验备份，卸载默认保留数据。Windows 使用当前账户的 DPAPI 保护应用设置。
- Docker 修复新目录写入和宿主机管理权限，增加一次性管理码。默认使用上海时区，可用 TZ 修改。
- AI 找源在断线、权限不足或调用受限时提供明确提示。

**English** — A self-contained Windows x64 installer adds desktop launch, upgrade backups and account-bound settings protection. Docker now supports one-time console sign-in, configurable file ownership and time zone. Source discovery reports provider failures more clearly.

[Windows](docs/WINDOWS-SETUP.md) · [Docker](docs/DOCKER.md) · [v1.8.0](https://github.com/risingstarmier/opportunity-radar-oss/releases/tag/v1.8.0)

## 1.8.0 · 2026-12-31

不占终端的打开方式：后台服务、一键打开与 WSL 桌面快捷方式。

- 新增 `opp-radar open`：看板已在运行就直接打开浏览器；否则在后台启动服务，等就绪后再打开。日志写入 `data/logs/server.log`，`--no-browser` 只启动并打印地址。
- 新增 `opp-radar service install / status / uninstall`：注册、查看和移除 systemd 用户服务（Linux 与启用 systemd 的 WSL）；`service install --shortcut` 会同时在 Windows 桌面创建快捷方式。
- 新增 WSL 一键启动 `scripts\start-wsl.cmd` 与 `scripts/start-wsl.sh`：同步依赖、构建页面、注册系统服务并打开看板；首次运行后可在桌面双击图标直接打开。
- `opp-radar open` 在 WSL 下通过 Windows 互操作打开默认浏览器，无需 X 服务器。
- 文档补充「后台运行与一键打开」说明。

[安装与升级](https://github.com/risingstarmier/opportunity-radar-oss/blob/v1.8.0/docs/getting-started.md)

**English** — Version 1.8.0 adds `opp-radar open` (start the server in the background if needed, then open the dashboard), `opp-radar service install/status/uninstall` for a `systemd --user` service, and a one-click WSL launcher (`scripts/start-wsl.cmd` / `scripts/start-wsl.sh`) with an optional Windows desktop shortcut. On WSL the browser is opened through Windows interop.

## 1.7.1 · 2026-12-31

桌面端在左侧切换设置，手机端从分类列表进入。常用偏好、模型服务与数据维护各归一组。

- 「日常使用」集中管理偏好与同步、简报与通知、手机访问。
- 「智能服务」提供 AI 模型和语音设置。「系统」包含应用集成、数据与备份。
- 切换设置分类时保留当前窗口中的输入。关闭窗口前，请在对应页面保存。支持键盘导航、Esc 关闭和深色模式。
- [中文主页](https://github.com/risingstarmier/opportunity-radar-oss/blob/v1.7.1/README.md)和 [English README](https://github.com/risingstarmier/opportunity-radar-oss/blob/v1.7.1/README.en.md) 增加了场景示例、订阅流程、部署与隐私说明。

[观看 27 秒竖屏演示](https://github.com/risingstarmier/opportunity-radar-oss/releases/download/v1.7.1/opportunity-radar-1.7.1.mp4) · [安装与升级](https://github.com/risingstarmier/opportunity-radar-oss/blob/v1.7.1/docs/getting-started.md)

**English** — Version 1.7.1 reorganizes desktop and mobile settings, adds keyboard navigation and updates the bilingual setup and workflow guides. Back up your local database before upgrading. The MP4 shows the Chinese interface with sample data.

## 1.7.0 · 2026-12-31

科研与就业可以分开浏览，收藏和申请进度在两边共享。

- 在「来源 → 初始组合」按 10 个热门城市、7 个大区、全国与线上、港澳台和海外地区挑选网站。每个地区都可以编辑领域和名单。
- 新增广州、成都、武汉、西安和哈尔滨的高校与院所招聘入口。15 个来源包共 154 条配置。[查看来源检查](https://github.com/risingstarmier/opportunity-radar-oss/blob/v1.7.0/docs/sources.md)。
- 分批浏览推荐，打开详情核对申请要求、薪酬或资助，记录申请进展。手机端支持底部导航和详情切换。
- 更新前请先备份数据。仅补充网站时选择「只保留未添加的网站」，保留手动设置。不要将服务直接暴露到公网。

[安装与更新](https://github.com/risingstarmier/opportunity-radar-oss/blob/v1.7.0/docs/getting-started.md) · [English guide](https://github.com/risingstarmier/opportunity-radar-oss/blob/v1.7.0/README.en.md)

## 1.6.0 · 2026-12-30

### 同步、提炼与刷新提速

- **并行同步来源**：启用多个信源时并行抓取（默认 8 路，可用 `OPPORTUNITY_RADAR_SYNC_WORKERS` 调整），数据库写入、跨源去重与热度重算仍在主线程串行执行，抓取过程中来源配置的变更会安全回写；完整同步耗时从约 100–116 秒降至约 14–21 秒。
- **并发 AI 提炼**：普通批次从 8 条提高到 10 条并并发调用模型（默认 3 路，可用 `OPPORTUNITY_RADAR_ENRICH_WORKERS` 调整），按批量提高输出上限；遇到截断或非法 JSON 自动拆半重试，进度条按完成批次更新。
- **后台刷新与进度提示**：看板「刷新来源」改为后台任务，接口立即返回并在进度卡片展示同步与提炼阶段；重复触发会被拦截，完成后自动刷新列表与来源状态。`POST /api/v1/opportunities/refresh` 默认仍为同步模式，`?background=true` 开启后台模式。
- **连接复用与轻量缓存**：HTTP 抓取复用共享 keep-alive 连接池并移除每请求的 `Connection: close`；DNS 校验结果缓存 60 秒；对支持 ETag / Last-Modified 的来源自动发送条件请求，收到 304 时复用上次内容。

## 1.5.1 · 2026-12-29

### 搜索、助理与语音升级

- **双层混合与 AI 语义搜索**：简约版、完整版、全局命令台、CLI 与 MCP 统一升级为中英双语概念与地理层级检索（如搜「欧洲 全奖博士」「法国」「天文」自动关联对应国家、机构与英文术语），支持排除词（「不含英国」「不要自费」）与「未截止」过滤；已配置模型密钥时自动启用 AI 语义理解与相关性重排。
- **多轮连续问答与快捷动作**：修复助理中文分词切裂双字国名的问题；在严格隔离个人备注与隐私背景的前提下保留当前会话多轮上下文与指代承接，支持从回复中一键收藏引用项目、在看板筛选命中结果或跳转查找新来源。
- **口语语音对话与自然音色**：语音搜索自动剥离「呃、帮我找一下…」等口头冗余词；助理新增「语音对话」免手点连续问答模式与独立口语播报摘要；浏览器语音自动优选系统自然神经中文音色并按句分段朗读，修复长文本中途截断问题。

### 修复与兼容性

- 修复本地 Ollama 等回环地址在开启系统代理（HTTP_PROXY / TUN）时连接失败的问题；将 DeepSeek 默认预选模型修正为官方 `deepseek-chat`。
- 修复离线移动快照包含已去重停用记录的问题、配对手机端调用智能搜索与语音简报的权限白名单，以及 Windows 默认非 UTF-8 编码下的启动构建校验与深色模式主按钮对比度。

## 1.5.0 · 2026-12-29

首个公开发行版。以下更早版本记录项目开源前的开发过程。

### 新增

- 简约版集中显示项目列表、申请条件和进度。切换到完整版后可以使用高级筛选、星图和日历导出。
- 来源分为「我的来源」「添加来源」「初始组合」和「来源包」。安装前可查看网站名单并逐项调整。
- 手机端支持在线浏览、配对后修改进度，以及离线 HTML 和静态站点导出。快捷链接支持查看说明和剪藏。
- 搜索支持语音输入。早报时间默认预填 08:00，提供 QQ 邮箱、企业微信、钉钉和飞书的配置说明。

### 修复与限制

- 修正 CERN 和 Nature Careers 的解析方式，停用 9 条失效的目录链接。同步目录时跳过已过期的标准日期。[来源检查](docs/sources.md)
- 限制只读访客访问管理接口，隐藏不可用操作。修复未构建前端时安装清单无法读取的问题。
- Docker 桥接下宿主机可能只有只读权限。首次配置建议使用原生脚本。Windows 和 WSL Ubuntu 已验证启动，macOS 和手机真机尚未验证。

## 1.4.0 · 2026-12-29

### 使用变化

- 首次启动会检查依赖，构建完成且服务就绪后再打开浏览器。更新代码后沿用同一个启动脚本。
- 简化看板、来源、偏好、常见问题和问号提示。规则推荐不再根据名次分配评价标签。
- 同步失败时显示失败数量。修正新同步记录的起止时间，历史时间戳不做推算。定时任务记录上次尝试与成功日期。

### 数据和兼容性

- 导出跟踪日历时，零条仍返回空日历。仅导出明确且未过期的日期。API 需要显式指定 `scope=all` 或 `include_notes=true` 才能扩大范围或附加备注。
- 清理未跟进的机会保留收藏、申请进度、隐藏状态和备注。重置前需要成功备份。恢复出厂仍会清除申请记录。
- 模型默认不附加个人背景、备注、偏好记忆和最近对话。如需连续上下文，可在「我的偏好」开启。分享配置不再导出个人背景和备注。MCP 项目详情不再返回私人备注。
- Python、API、前端和锁文件使用统一版本号。升级前请保存本机备份。回到旧版本会恢复旧版的导出和隐私行为。

## 1.3 系列 · 2026-12-29

- 1.3.2 增加组件帮助和演示视频。
- 1.3.1 改进界面异常处理、响应头和通知输入校验。
- 1.3 支持多个地区与方向组合。

## 1.0 至 1.2 · 2026-12-29

- 1.2 扩展物理、计算机与国内就业来源。
- 1.1 增加简报、通知、RSS、MCP 和快捷搜索。
- 1.0 增加研究方向分类、备份、恢复与来源诊断。

## 0.1 至 0.8 · 2026-12-28 至 29

从 PAKIS 拆分为独立项目。陆续增加网页监控、摘要、申请跟踪、日历、语音和招聘系统接入。
