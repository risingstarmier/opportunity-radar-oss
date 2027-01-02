# Opportunity Radar v2.2.0-beta.1

2027-01-02 · 独立 Windows 桌面测试版（Tauri 2 + Rust 宿主 + WebView2 + Python/FastAPI sidecar），与 Docker 部署共用同一套业务核心。此版本为本地隔离测试与验收版，**未签名、未公开发布、不覆盖正式版 v2.1.0**。上一稳定版参考 `release/v2.1.0`（`37c6a31`），公开稳定版为 [v1.9.0](https://github.com/risingstarmier/opportunity-radar-oss/releases/tag/v1.9.0)。历史记录见 [CHANGELOG](CHANGELOG.md)。

## 本轮完成内容

- **独立 Windows Beta 应用宿主**：Tauri 2 / Rust 宿主管理主窗口、系统托盘（打开/立即同步/暂停恢复/版本更新/日志/退出）、单实例锁、动态回环端口与本机 `WindowGate` 一次性票据鉴权；关闭窗口默认隐藏至托盘，可在「关于机会雷达」中切换。移除 Native Beta 快捷方式、已安装应用名称及界面中的冗余 `Windows` 字样。
- **双雷达互斥与资料卡治理**：后端 `radar_scope.py` 统一判定 `research` / `employment` / `pending`（人工指定优先，支持随时改归属）；Hugging Face 招聘明确归入就业版并标为「招聘目录」；科研天文筛选与就业岗位完全隔离；就业卡补齐「远程 / 现场 / 混合办公」与地点的去重；资料卡仅展示有证据的薪资。
- **无 Key 优先与受控原文分析**：未配置 API Key 时默认使用 FTS5/BM25 与双语本地规则检索，可直接点击「查看官网」阅读原文；就业版详情补齐与科研版一致的「分析原文」入口；未配置模型点击「分析原文」时不会触发联网抓取或模型调用，而是在详情页内给出明确提示与「前往配置模型」入口。
- **事件聚类、同步恢复与信源启停**：独立于机会记录的事件时间线与手动拆分（拆分状态跨重启与重新投影持久化，不修改原机会 ID、收藏与申请进度）；失败重试仅命中失败且启用的 `ACTIVE`/`PROBATION` 信源；修复 `PATCH /api/v1/sources/{slug}` 与前端停用/启用切换的状态同步一致性，禁用后隐藏旧卡但不删除数据库与「我的申请」记录。
- **可复现一键构建链路**：完善 `scripts/windows/build_beta.ps1`、`scripts/build_windows.ps1` 与 `scripts/windows/rust_notices.py`，支持原生 Windows 工具链及 WSL2 `Ubuntu-24.04` 离线锁定交叉编译（`x86_64-pc-windows-gnu` + 干净 `build/pack-venv` 运行时依赖 + NSIS），拒绝脏跟踪工作树以保证 `build-id.txt` 与干净提交严格一致。

## 构建产物（本地验收用）

| 项目 | 值 |
| --- | --- |
| 分支 / 构建提交 | `desktop/v2.2.0-beta.1` · `9554e5688227`（`build-id.txt` 一致） |
| 本地安装包路径 | `D:\Opportunity Rader\OR-windows\dist\OpportunityRadar-2.2.0-beta.1-x64.exe`（归档副本见 `D:\Opportunity Rader\OR-review\v2.2.0-beta.1-verified\`） |
| 文件大小 | `26,752,409` bytes（约 25.5 MiB / 26.75 MB，含 1,037 个运行载荷文件） |
| SHA-256 | `DB90B18A8315C73FDCF4A7EF6896ACCD857AFDCF3AB1225C055C826B9DC595B1` |
| Authenticode 签名 | **NotSigned**（仅限本机验收，不得作为正式签名发行版分发） |
| 独立数据目录 | `%LOCALAPPDATA%\OpportunityRadarBeta`（不触碰正式版 `%LOCALAPPDATA%\OpportunityRadar`） |

## 验证记录

| 环境 / 验收项 | 方法 | 结果 |
| --- | --- | --- |
| Windows Python 3.12 | `.\.venv\Scripts\python.exe -m pytest -q` + `ruff check` | **311 passed**（1 Starlette 弃用提示），ruff 0 报错 |
| Linux / WSL2 | 隔离临时副本 `uv sync --frozen --extra dev` + `pytest -q` | **308 passed, 3 skipped**（3 个 Windows DPAPI/socket 专用用例） |
| 前端构建与断言 | `npm --prefix frontend run build`、`node frontend/tests/search.mjs`、`node frontend/tests/recommendations.mjs` | 构建成功（JS 850.44 kB / gzip 277.97 kB），40 组检索与推荐断言全部通过 |
| Docker 部署线 | 隔离构建上下文 `docker build` + 容器启动验证 | 镜像构建通过，`/api/v1/health` 返回 200（`2.2.0-beta.1`），首页 `/` 返回 200 |
| 2.1.0 → Beta 隔离迁移与真实数据回归 | 对正式版 DB 只读复制（`copy_stable`）至隔离目录；全量启用 130 源共 611 条有效机会核查 | 迁移 130 信源 / 671 机会，`app_settings` 为空，重复导入被拒；科研 449 / 就业 142 / 待分类 20 互斥；HF 仅在就业目录（0 串入科研）；科研天文 205 条 0 杂讯；真实正式版 DB 前后 SHA-256 零变动 |
| 真实数据检索抽查（FTS5 vs 全扫一致） | 无 Key 本地 `hybrid_search_opportunities` 核对 16 组口语/精确/硬排除/不可满足查询 | `对撞机中的顶夸克`（1 条 TOP27，26.6 ms）、`想做配音方面的工作`（1 条 ElevenLabs，21.7 ms）、`想找全栈程序员的工作`（8 条全栈岗位，68.2 ms）、`偏产品的研发工程师`（4 条 Linear/Runway，54.0 ms）；硬条件无匹配返回 0 条；多词部分匹配明确标 `exact=False` 与 `missing` |
| 事件聚类与规模延迟 | 611 条真实机会投影 + 3,000 条合成数据（含 100 组跨源配对）压测 | 611 条 232.4 ms；3,000 条首次 311.2 ms、复投 250.2 ms；手动拆分在重开/再投影后保持独立，原 ID 与收藏状态不变 |
| 原生 Beta QA 安装、升级、Tauri 宿主与卸载 | `build_beta.ps1 -QA` + 隔离沙盒 `%LOCALAPPDATA%\OR-Phase4-Sandbox` 7 步全流程实测 | 干净安装与 1,037 文件核对通过，注册表 `DisplayName` 与快捷方式均无 `(Windows)`；18192 端口占用自动回退空闲端口；单实例锁拦截重复启动；WindowGate 鉴权/DPAPI 密封/无明文泄露通过；备份失败安全中止；在线升级自动停服并完成 SHA-256 校验备份；真实 `OpportunityRadar.exe` 启动 WebView2 + sidecar、单实例唤醒与 `stop.request` 优雅退出通过；静默卸载清理程序/注册表/快捷方式且保留 DB/自定义源包/备份；重装正常读取 DPAPI 密钥 |
| 界面视觉与交互检查（无 Key） | 隔离 611 条样本服务，1280×900 桌面与 390×844 移动端浏览器实测 | 科研/天文筛选与清除保持科研归属；就业版详情点击「分析原文」无 Key 时出现行内提示与「前往配置模型」且 0 网络报错；「关于机会雷达」无冗余 Windows 标签；390px 科研与就业看板均无横向溢出，0 控制台/网络报错 |

## 已知限制与下一阶段（P1，未声称完成）

- **更新机制边界**：当前「关于机会雷达」仅提供 Stable/Beta 频道切换、手动查询 GitHub Releases 与跳转发布页，**不含**签名发布清单校验、应用内静默/受控自动下载安装或自动失败回滚更新器。
- **未签名与环境覆盖边界**：Beta 安装包为 `NotSigned`；本次未在全新无环境 Windows VM、真实 iOS/Android 设备或不同系统 DPI 缩放路径上做端到端真机验收，未向真实外部付费模型发请求（仅离线/模拟与无 Key 验证）。
- **前端构建提示**：仍保留 Vite 单 chunk 大包提示（850 kB）与 FastAPI TestClient 弃用警告；大数据量（万级记录）首屏内存与按需加载待下一阶段优化。
- **macOS 阶段**：现有 `src-tauri/src/main.rs` 使用 Windows 专用 API，macOS 适配将在 Windows 验收通过后独立启动。

## 本地验收、运行与回退指引

1. **安装前校验（勿覆盖正式版）**：先在 PowerShell 核对安装包 SHA-256，确认与上表一致：
   ```powershell
   Get-FileHash -Algorithm SHA256 'D:\Opportunity Rader\OR-windows\dist\OpportunityRadar-2.2.0-beta.1-x64.exe'
   ```
   正式版 2.1.0 数据位于 `%LOCALAPPDATA%\OpportunityRadar`，安装前建议手动备份一份副本以防误操作。
2. **安装与首次运行**：双击运行 `OpportunityRadar-2.2.0-beta.1-x64.exe`，按向导安装为当前用户「机会雷达 Beta」（独立目录 `%LOCALAPPDATA%\Programs\OpportunityRadarBeta` 与数据目录 `%LOCALAPPDATA%\OpportunityRadarBeta`）。打开后可在「设置 → 关于机会雷达与更新」点击「从正式版导入资料」（仅在 Beta 空库时只读复制信源与机会，不改动正式版，不导入密钥与设置）。
3. **日常退出与诊断**：关闭窗口默认最小化至托盘；托盘右键可「打开机会雷达 / 立即同步 / 暂停采集 / 版本与更新 / 查看日志 / 退出机会雷达」。「关于机会雷达 → 诊断信息」可核对版本 `2.2.0-beta.1`、构建号 `9554e5688227` 与动态端口。
4. **卸载与回退到正式版 v2.1.0**：
   - 从托盘退出「机会雷达 Beta」，在 Windows「设置 → 应用 → 已安装的应用」卸载「机会雷达 Beta」（或运行 `%LOCALAPPDATA%\Programs\OpportunityRadarBeta\Uninstall.exe`）。卸载默认保留 `%LOCALAPPDATA%\OpportunityRadarBeta` 数据目录。
   - 正式版 v2.1.0 的程序与数据全程未被改动，卸载或退出 Beta 后可直接继续打开原有「机会雷达 (Windows)」正式版。如需彻底清除 Beta 数据，仅删除 `%LOCALAPPDATA%\OpportunityRadarBeta`，**切勿删除** `%LOCALAPPDATA%\OpportunityRadar`。
