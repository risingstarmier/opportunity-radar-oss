# Opportunity Radar v2.2.0-beta.1

2027-01-02 · 跨平台商业级桌面测试版（Tauri 2 + Rust 宿主 + WebView2/WKWebView + Python/FastAPI sidecar），与 Docker 部署共用同一套业务核心。此版本处于**发布前审核就绪状态（尚未公开发布，不覆盖正式版 v2.1.0）**。上一稳定版参考 `release/v2.1.0`（`37c6a31`），公开稳定版为 [v1.9.0](https://github.com/risingstarmier/opportunity-radar-oss/releases/tag/v1.9.0)。历史记录见 [CHANGELOG](CHANGELOG.md)。

## 本轮完成内容

### 1. Apple HIG 审美规范与双模式视觉精修
- **WCAG AA 自动化对比度闸门**：对浅色与深色两套色板执行 `palette_audit.py` 自动化核验并全项通过；收紧浅色语义色（`--ok #157a40` 4.96:1、`--warn #9a5300` 5.34:1）确保 13px 小字依然达标 AA；新增全局 `:focus-visible` 键盘焦点环与 `prefers-reduced-motion` 动效尊重策略。
- **5 层信息卡片与深色 Spotlight 搜索栏**：重构科研与就业共用的 5 层结果卡片层级（胶囊类型标签、18.5px 高扫读主标题、机构/地点次级行、`tabular-nums` 等宽数字与细边悬停、44px 移动端触控靶区）；深色模式下首屏搜索条改为 macOS Spotlight 风格半透明磨砂深色表面，消除刺眼白块；`阅读桌` 收束至 66ch 黄金行宽与 1.76 中文行高。
- **克制空态与中文化标题治理**：无匹配结果时展示清晰激活筛选条件、**「清除筛选 · 扩大范围」**一键主操作与跨看板切换入口（绝不静默放宽硬条件）；全量本地化 16 条 Hacker News 岗位为自然中文关键词标题，剥离 20 条 MLH 黑客松重复拼接的 `City , State` 地点前缀，修复 `A.Team` 品牌名误译与通用英文回退，优化 `关于机会雷达` 频道分段按钮与 320–390px 移动端筛选条无原生滚动条表现。

### 2. 性能拆包与万级数据压力验证
- **前端路由/弹窗按需拆包**：`frontend/vite.config.ts` 与 `App.tsx` 引入 `React.lazy` + `Suspense`（拆出 11 个次级弹窗/抽屉）及 `manualChunks`（`react-vendor`、`query-vendor`、`icons-vendor`、`search-rules`）。主入口 JS 由 **850.44 kB 降至 179.80 kB**（gzip **277.97 kB → 61.66 kB**，体积缩减 **78.9%**），构建耗时 `1.31–1.45s`，消除 Vite `>500 kB` 大包警告。
- **10,000 条隔离压测**：在独立 SQLite 样本库上完成万级记录基准测试——FTS5 首次索引建库 `2,450.2 ms`，中英文检索 `20.5–381.7 ms`，事件聚类 `events.project(10,000)` 冷启 `3.63s` / 热启 `2.30s`，Python 峰值追踪内存 **`83.1 MiB`**。

### 3. 商业级签名更新协议（Ed25519 + SHA-256 + 自动备份回滚）
- **零外部依赖加密验签**：新增纯标准库 RFC 8032 Ed25519 实现（`src/opportunity_radar/updater.py`）与离线签名工具链（`scripts/release/sign_manifest.py` 支持 `--key-env` 避免私钥出现在进程命令行参数中、`scripts/release/prepare_release.py`）。强制校验可信 HTTPS 白名单、Stable/Beta 频道隔离、SemVer 禁降级与 `min_compatible_version`、流式 SHA-256 + 字节大小核验（篡改自动清理 `.part`），安装前执行 SQLite `PRAGMA wal_checkpoint(TRUNCATE)` 与 SHA-256 校验备份并写入 `updates/last-upgrade.json`；未签名版本安全降级为跳转 GitHub Releases 手动查阅。
- **桌面端交互接入**：`DesktopAbout.tsx` 接入 `/api/v1/desktop/update/{check,download,install}`，展示「Ed25519 签名已校验」徽标、用户显式确认下载与「备份数据并启动安装」流程。

### 4. 跨平台 macOS 宿主、钥匙串与多平台 CI/Release 流水线
- **跨平台 Tauri/Rust 宿主**：重构 `src-tauri/src/main.rs` 为条件编译架构（`windows` / `macos` / Linux 回退），macOS 使用 `~/Library/Application Support/OpportunityRadarBeta`、`RadarService` POSIX sidecar、`tauri://localhost/index.html#error` 回退页与 Dock `RunEvent::Reopen` 窗口唤起，不引入新 Cargo 依赖，`cargo check` 0 警告。
- **macOS 钥匙串防覆盖与 POSIX 生命周期**：`desktop_secrets.py` 在保留 Windows DPAPI（`__or_dpapi_v1__`）的同时新增 macOS Login Keychain 后端（`__or_keychain_v1__`，基于 `/usr/bin/security` 与纯标准库 Encrypt-then-MAC SHA-256 CTR + HMAC-SHA256）；严格区分只读解密（`_keychain_get_key`）与仅在 `errSecItemNotFound (44)` 时创建密钥（移除 `-U` 覆盖参数，防止钥匙串锁定或拒绝授权时覆盖主密钥）；同步将 `system_health.py` 快照恢复校验升级至 `DESKTOP_PROTECTED`；`native_host.py` / `maintenance.py` / `windows_entry.py` 支持 POSIX `fcntl.flock`、`SIGTERM` 优雅退出与 macOS `osascript` 卸载确认。
- **打包脚本与自动化发布流水线**：新增 `scripts/macos/build_macos.sh`（自动采集 Python/npm 与 Rust 第三方许可声明）、`Info.plist.template`、`entitlements.plist`、`.github/workflows/ci.yml`（Ubuntu/Windows/macOS-14）、`.github/workflows/release.yml`（并行构建 Windows x64 `.exe` + macOS Apple Silicon `arm64.dmg` + macOS Intel `x64.dmg` + `SHA256SUMS.txt` + Ed25519 `release-manifest.json` Draft Release），以及 [docs/MACOS-SETUP.md](docs/MACOS-SETUP.md) 与 [docs/RELEASE-GUIDE.md](docs/RELEASE-GUIDE.md)。

### 5. 双雷达互斥、无 Key 优先与既有 P0 能力
- 保留全部 P0 修复：独立 Windows Beta 宿主与托盘管理、去除冗余 `(Windows)` 字样、后端 `radar_scope.py` 互斥判定、就业版详情「分析原文」与无 Key 受控提示、事件聚类拆分持久化、信源启停状态锁步同步、可复现 `build/pack-venv`（支持 CI 自动在线与本地 `-Offline` 离线模式）打包链路；核心检索与推荐排序权重（`search_engine.py` / `search_index.py` / `search_rules.json`）零改动。

## 构建产物（本地验收基线）

| 项目 | 值 |
| --- | --- |
| 分支 / 构建提交 | `desktop/v2.2.0-beta.1` · `8b8198784213`（`build-id.txt` 一致） |
| 安装包相对路径 | `dist/OpportunityRadar-2.2.0-beta.1-x64.exe` |
| 文件大小 | `26,781,526` bytes（约 25.54 MiB / 26.78 MB，含 1,055 个运行载荷文件） |
| SHA-256 | `AE329593DDC88BD0E00702779CD0D70B303A35DF420631F7D1C74744D78001B3` |
| Authenticode 签名 | **NotSigned**（本地无 CA 证书；推送发布时由 GitHub Actions 注入 `WINDOWS_CERT_PFX_B64` 自动签名） |
| 独立数据目录 | Windows `%LOCALAPPDATA%\OpportunityRadarBeta` · macOS `~/Library/Application Support/OpportunityRadarBeta`（不触碰正式版数据目录） |

## 验证记录

| 环境 / 验收项 | 方法 | 结果 |
| --- | --- | --- |
| Windows Python 3.12 | `pytest -q` + 全仓 `ruff check src tests scripts` | **323 passed**（含 RFC 8032 Ed25519 官方测试向量 1/2/3 与 macOS 钥匙串防覆盖回归），全仓 ruff **0 报错** |
| Linux / WSL2 POSIX | 隔离副本 `pytest -q`、`bash -n scripts/macos/build_macos.sh`、`cargo check --target x86_64-pc-windows-gnu --release --locked --offline` | POSIX 用例全通过（3 个 Windows 专用用例跳过）；`build_macos.sh` 语法通过；Rust 交叉编译检查 **0 警告** |
| 前端构建与断言 | `npm --prefix frontend run build`、`node frontend/tests/search.mjs`、`node frontend/tests/recommendations.mjs` | `1.31–1.45s` 构建通过，主 JS **`179.80 kB`**（gzip `61.66 kB`，0 大包警告）；40 组检索与推荐断言全通过 |
| Docker 部署线 | 隔离 `docker build` + 容器端口 `8010` 实测 | 镜像构建通过，`/api/v1/health` 返回 200（`2.2.0-beta.1`），首页 `/` 返回 200 |
| WCAG AA 色板审计 | `palette_audit.py` 自动化核验 Light & Dark 两套色板 | **ALL CHECKS PASSED**（正文及小字语义色均 `≥ 4.66:1`，强调色 `≥ 3.0:1`） |
| 10,000 条规模基准 | 独立 10,000 条记录 SQLite 基准脚本 | FTS5 建库 `2,450.2 ms`、搜索 `20.5–381.7 ms`、事件聚类冷 `3.63s` / 热 `2.30s`、峰值内存 `83.1 MiB` |
| 原生 Beta QA 7 步实测 | `build_beta.ps1 -QA`（`Setup-QA.exe`，`build-id=8b8198784213`）+ 隔离沙盒 7 步全流程 | **7/7 全通过**：1,055 文件核对与无 `(Windows)` 标签、18192 端口冲突回退、单实例锁、WindowGate/DPAPI 无明文泄露、失败备份中止、在线升级自动停服与 SHA-256 备份、真实 `OpportunityRadar.exe` 启动 WebView2 + 优雅退出、静默卸载留数与重装恢复；正式版 v2.1.0 DB SHA-256 全程零变动 |
| 4 断点双模式视觉自检 | 隔离 611 条真实样本，Light & Dark 双模式 × `1280 / 768 / 390 / 320px` 实机浏览器审计并逐张复检截图 | **0 控制台报错、0 网络失败、4 个断点均 0 横向溢出**；验证深色 Spotlight 搜索条、空态一键重置、HN 中文标题/MLH 干净名称、就业详情无 Key 警告、阅读桌 66ch 排版、About 分段控件与移动端无滚动条筛选栏 |

## 客观硬件边界（需在 GitHub Actions 云端或实体 Mac 执行）

- 本轮开发与验收在 Windows 11 + WSL2 Ubuntu-24.04 上完成，**无物理 Apple Mac 硬件，亦无本地 CA 代码签名证书或 Apple Developer ID 证书**。
- 因此：macOS `.app` / `.dmg` 二进制编译、WKWebView 与真机 Dock/Keychain 验证、Apple `notarytool` 公证、Windows CA Authenticode 签名及生产 Ed25519 私钥签名均已在 `scripts/macos/build_macos.sh`、`scripts/release/sign_manifest.py` 与 `.github/workflows/release.yml` 中完整实现并就绪，将在配置对应 GitHub Secrets 并触发发布标签后于 GitHub Actions `macos-14` / `macos-15-intel` / `windows-latest` Runner 自动执行。

## 安装、运行与回退指引

1. **安装前校验（勿覆盖正式版）**：核对 `dist/OpportunityRadar-2.2.0-beta.1-x64.exe` 的 SHA-256 为 `AE329593DDC88BD0E00702779CD0D70B303A35DF420631F7D1C74744D78001B3`。正式版 v2.1.0 数据位于 `%LOCALAPPDATA%\OpportunityRadar`，安装前建议保留独立备份。
2. **安装与首次运行**：双击安装包安装为当前用户「机会雷达 Beta」（独立目录 `%LOCALAPPDATA%\Programs\OpportunityRadarBeta` 与数据目录 `%LOCALAPPDATA%\OpportunityRadarBeta`）。进入「设置 → 关于机会雷达与更新」核对构建号 `8b8198784213`，按需点击「从正式版导入资料」（仅空库只读复制，不改动正式版与密钥）。
3. **卸载与回退到正式版 v2.1.0**：托盘退出 Beta 后在系统「已安装的应用」中卸载「机会雷达 Beta」（默认保留 Beta 数据目录）。正式版 v2.1.0 全程未被改动，可直接继续使用；切勿删除 `%LOCALAPPDATA%\OpportunityRadar`。
4. **发布上线指引**：验收通过后，参考 [docs/RELEASE-GUIDE.md](docs/RELEASE-GUIDE.md) 推送分支并打 `v2.2.0-beta.1` 标签即可触发多平台 Draft Release 构建与签发。
