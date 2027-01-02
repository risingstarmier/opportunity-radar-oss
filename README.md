<p align="center">
  <img src="frontend/public/icon-192.png" width="84" alt="机会雷达 Opportunity Radar 图标">
</p>

<h1 align="center">机会雷达 · Opportunity Radar</h1>

<p align="center">
  <strong>把散落在全球高校、实验室、企业官网与 RSS 中的科研与求职机会，收进一台属于你自己的本地桌面雷达。</strong><br>
  追踪全奖博士（PhD）、海外暑研、硕士与奖学金、博士后 / RA、AI 实习、校招社招与全球远程岗位 · 零账号 · 无 API Key 也能全功能使用
</p>

<p align="center">
  <a href="https://github.com/risingstarmier/opportunity-radar-oss/releases/tag/v2.2.0-beta.1"><img src="docs/images/badges/beta.svg" alt="最新测试版 v2.2.0-beta.1"></a>
  <a href="https://github.com/risingstarmier/opportunity-radar-oss/releases/tag/v2.1.0"><img src="docs/images/badges/release.svg" alt="稳定版 v2.1.0"></a>
  <a href="LICENSE"><img src="docs/images/badges/license.svg" alt="MIT 许可"></a>
  <a href="pyproject.toml"><img src="docs/images/badges/python.svg" alt="Python 3.11+"></a>
  <a href="frontend/package.json"><img src="docs/images/badges/react.svg" alt="React 19"></a>
</p>

<p align="center">
  <strong><a href="https://github.com/risingstarmier/opportunity-radar-oss/releases/tag/v2.2.0-beta.1">⬇ 下载 Windows / macOS 原生测试版 (v2.2.0-beta.1)</a></strong> ·
  <a href="https://github.com/risingstarmier/opportunity-radar-oss/releases/tag/v2.1.0">下载稳定版 (v2.1.0)</a> ·
  <a href="README.en.md">English README</a> ·
  <a href="https://github.com/risingstarmier/opportunity-radar-oss/releases/download/v1.7.1/opportunity-radar-1.7.1.mp4">27 秒演示视频</a> ·
  <a href="docs/GUIDE.md">使用手册</a> ·
  <a href="CHANGELOG.md">完整更新日志</a>
</p>

---

## 一眼看懂：它帮你解决什么痛点？

申请海外暑研、全奖博士（PhD）、奖学金，或者同步投递 AI 实习与海内外研发岗位时，最消耗精力的往往不是申请本身，而是每天反复刷几十个高校院系页、课题组主页、招聘榜和邮件列表——还常常在截止日期前一天才发现错过。

**机会雷达（Opportunity Radar，简称 OR）** 是一款**本地优先（Local-First）**、完全开源的桌面与自托管情报系统：

| 传统刷信息方式 | 使用机会雷达（OR） |
| --- | --- |
| 几十个书签、公众号、招聘站来回切 | 内置 **15 个来源包、154 条精选入口**（高校/天文台/研究所/ATS 招聘榜/黑客松/开源实习），一键按地区与学科组合订阅 |
| 信息过载、科研和求职混在一锅 | **科研版 / 就业版双雷达严格互斥**，共用同一套来源库、收藏夹与「我的申请」进度管理 |
| 英文公告太长、核心信息散落各处 | **5 层高扫读信息卡片** + 中文关键词速览标题 + 原文直达，第一眼看清机构、资助/薪资、地区与截止日期 |
| 关键词搜索死板、跨语言搜不到 | 内置 **SQLite FTS5 + BM25 + 中英双语规则检索**，不填 API Key 也能搜「对撞机中的顶夸克」「想找全栈程序员的工作」 |
| 云端工具担心隐私与账号绑定 | **100% 本地 SQLite 存储**，桌面版使用 Windows DPAPI / macOS 钥匙串保护密钥，绝不上传个人备注与申请记录 |
| 忘记 DDL、找不到曾看过的链接 | 收藏、状态流转（收藏 → 准备中 → 已投递）、自定义备注、**日历 ICS 导出**、邮件/企微/钉钉/飞书每日简报与 **MCP 接入** |

| 浅色模式 · 科研机会看板 | 深色模式 · Spotlight 磨砂搜索与科研看板 |
| :---: | :---: |
| ![机会雷达 v2.2.0-beta.1 浅色科研看板](docs/images/v220-research-light.png) | ![机会雷达 v2.2.0-beta.1 深色科研看板](docs/images/v220-research-dark.png) |

| 深色模式 · 就业机会看板 | 深色模式 · 66ch 沉浸式阅读桌 | 移动端 390px 自适应体验 |
| :---: | :---: | :---: |
| ![就业机会看板](docs/images/v220-employment-dark.png) | ![沉浸式阅读桌](docs/images/v220-reading-dark.png) | ![移动端看板](docs/images/v220-mobile-light.png) |

---

## `v2.2.0-beta.1` 有哪些重磅升级？

> **面向普通用户的一句话总结**：从 `v2.2.0-beta.1` 起，机会雷达进化为**双击即开的独立原生桌面应用**，全面重塑浅/深双色视觉体验，页面加载体积暴瘦近 80%，并正式具备跨平台 macOS 架构与商业级加密签名更新能力。**Beta 版使用独立目录安装，绝不覆盖正式版 v2.1.0 数据。**

- **独立原生桌面应用（Tauri 2 + Rust 宿主）**：告别旧版控制窗+跳转浏览器模式，双击即开原生窗口（约 1.5 秒冷启），支持系统托盘后台常驻、单实例防重开、端口冲突自动回退与本机一次性票据 `WindowGate` 鉴权。
- **Apple HIG 审美重塑与 WCAG AA 对比度达标**：重构 5 层信息卡片层级与深色模式 Spotlight 风格半透明搜索条；浅/深双色板全项通过 WCAG AA 自动化对比度核验；阅读桌收束至 66ch 黄金行宽与 1.76 中文行高；全设备 `320px–1280px` 零横向溢出。
- **双雷达互斥与更克制的交互体验**：后端 `radar_scope.py` 统一判定科研 / 就业 / 待分类并支持人工一键改归属；就业详情补齐与科研一致的「分析原文」入口（无 Key 时明确提示、不误耗额度）；无结果空态清晰展示生效条件并提供「清除筛选 · 扩大范围」一键重置；Hacker News 岗位自动提炼自然中文标题，MLH 黑客松自动清理重复地名前缀。
- **78.9% 体积瘦身与万级数据实测**：前端 11 个次级弹窗/抽屉按需 `React.lazy` 懒加载 + 依赖分块，主入口 JS 从 `850.44 kB` 降至 **`179.80 kB`**（gzip `61.66 kB`）；在 10,000 条记录隔离压测中，FTS5 检索仅需 `20–380 ms`，Python 峰值内存仅 **`83.1 MiB`**。
- **商业级 Ed25519 签名更新协议**：纯标准库 RFC 8032 Ed25519 验签 + HTTPS 可信域名白名单 + 流式 SHA-256 核验 + 安装前自动执行 SQLite WAL 落盘与数据校验备份，确保每一次升级都安全可回滚。
- **跨平台 macOS 架构与云端自动构建**：重构跨平台 Rust 宿主（支持 macOS Dock 重开唤醒）、macOS Login Keychain 防覆盖加密后端与 POSIX 生命周期，配套 GitHub Actions 三平台 CI 与 Windows / macOS（Apple Silicon `arm64` + Intel `x64`）自动化发布流水线。

---

## 3 分钟上手：选择你的安装方式

浏览、筛选、本地双语搜索、收藏、申请进度追踪、事件时间线与规则日报**全程无需注册账号，也无需填写任何 API Key**。仅在你主动启用 AI 摘要/原文分析/向量检索时，才会按需调用你自行配置的模型服务（支持 DeepSeek、OpenAI 兼容接口或完全免费的本地 Ollama）。

| 使用场景 | 推荐版本与获取方式 | 说明文档 |
| --- | --- | --- |
| **Windows 10/11（体验最新原生桌面版）** | **[下载 `OpportunityRadar-2.2.0-beta.1-x64.exe`](https://github.com/risingstarmier/opportunity-radar-oss/releases/tag/v2.2.0-beta.1)**（独立目录，不覆盖正式版） | [Windows 桌面指南](docs/WINDOWS-SETUP.md) |
| **Windows 10/11（保守稳定版）** | **[下载 `Setup.exe` (v2.1.0)](https://github.com/risingstarmier/opportunity-radar-oss/releases/download/v2.1.0/Setup.exe)** | [校验与回退说明](docs/WINDOWS-SETUP.md) |
| **macOS（Apple Silicon M1–M4 / Intel）** | 前往 **[v2.2.0-beta.1 发布页](https://github.com/risingstarmier/opportunity-radar-oss/releases/tag/v2.2.0-beta.1)** 获取 `.dmg`，或从源码一键构建 | [macOS 安装与权限指南](docs/MACOS-SETUP.md) |
| **Docker Compose（NAS / 服务器 / Linux）** | 拉取仓库后一行 `docker compose up -d --build` 启动（端口 `8010`） | [Docker 部署与管理码](docs/DOCKER.md) |
| **源码运行 / 二次开发** | 安装 `uv` 与 `Node.js 22`，运行对应平台启动脚本 | [源码安装与开发指南](docs/getting-started.md) |

### 方式一：Windows / macOS 原生桌面版（零命令行）

- **Windows**：下载并双击 `OpportunityRadar-2.2.0-beta.1-x64.exe`，无需安装 Python、Node.js、Docker 或 WSL。首次打开后可在「设置 → 关于机会雷达」中一键「从正式版导入资料」（只读复制，不改动原有 v2.1.0 数据与密钥）。
  > 提示：个人开源项目目前未购买商业 CA 签名证书，Windows SmartScreen 或 macOS Gatekeeper 首次打开时可能出现未知开发者提示；安装前可对照发布页 `SHA256SUMS.txt` 核对文件指纹。
- **macOS**：下载对应芯片版本的 `.dmg`（`arm64` 适用于 M1/M2/M3/M4，`x64` 适用于 Intel Mac），将应用拖入 `Applications` 即可。详见 [docs/MACOS-SETUP.md](docs/MACOS-SETUP.md)。

### 方式二：Docker Compose（适合长期后台值守）

```sh
git clone https://github.com/risingstarmier/opportunity-radar-oss.git
cd opportunity-radar-oss
docker compose up -d --build
docker compose ps
docker compose exec opportunity-radar python -m opportunity_radar.docker_console
```

服务显示 `healthy` 后运行最后一行获取一次性管理码，在浏览器访问 [http://127.0.0.1:8010/](http://127.0.0.1:8010/)。

### 方式三：从源码启动（Windows / macOS / Linux / WSL 2）

```sh
git clone https://github.com/risingstarmier/opportunity-radar-oss.git
cd opportunity-radar-oss
```

| 系统 | 一键启动命令 |
| --- | --- |
| Windows | 双击 `scripts\start-windows.bat`，或执行 `.\scripts\start-windows.bat` |
| macOS / Linux | `bash scripts/start-mac-linux.sh` |
| WSL 2 | 双击 `scripts\start-wsl.cmd`（自动同步依赖、注册后台服务并创建桌面快捷方式），或运行 `bash scripts/start-wsl.sh` |
| 后台免终端启动 | `.venv/bin/opp-radar open`（支持 `.venv/bin/opp-radar service install` 注册 `systemd --user`） |

---

## 你在找什么机会？按目标直接上手

| 你的目标 | 从哪里开始 | 点开原文重点核对 |
| --- | --- | --- |
| **海外暑研 / 交换项目 / 科研实习** | 科研版 → `暑研 / 实习`，按学科或国家筛选 | 年级限制、起止时间、机票与生活津贴 |
| **全奖博士（PhD）/ 硕士 / 奖学金** | 科研版 → `博士 / 硕士`，结合地区与资助筛选 | 学费减免、年薪/津贴额度、国际生资格 |
| **博士后（Postdoc）/ RA / 实验室岗位** | 订阅目标院系招聘页、导师主页与科研院所公告 | 合同周期、研究方向匹配度与推荐信要求 |
| **AI 实习 / 校招 / 社招 / 全球远程** | 就业版 → `实习 / 招聘`，按公司、地区或工作方式筛选 | 远程/混合/现场要求、薪资币种与工签条件 |
| **黑客松 / 开源带薪实习 / 国际会议** | 关注 MLH、LFX、GSoC、顶会列表或手动添加官网 | 报名截止窗口、差旅补助与参赛资格 |

---

## 核心功能全景

### 1. 按地区与学科搭建专属信源库

在 **「来源 → 初始组合」** 中，你可以像拼乐高一样按热门城市、大区、港澳台及海外地区，为每个地区独立勾选关注的领域（例如：北京选人工智能、上海选系统架构、欧洲与英国选天体物理），内置 **15 个来源包、154 条配置、129 个入口网址**，也支持直接粘贴任何学院公告页、RSS/Atom、Greenhouse / Lever / Ashby 招聘页进行自动探测。

| 按地区自由组合 | 按主题浏览内置来源包 |
| :---: | :---: |
| [![地区与领域组合](docs/images/regions17.jpg)](docs/images/regions17.jpg) | [![内置来源包](docs/images/packs17.jpg)](docs/images/packs17.jpg) |

### 2. 无 Key 双语混合搜索 + 可选 AI 深度分析

- **零费用本地检索**：`SQLite FTS5 + BM25 + 中英双语同义词与规则引擎`，支持直接输入自然口语（如 `欧洲 全奖博士 不含英国`、`对撞机中的顶夸克`、`想找全栈程序员的工作`），部分匹配会透明提示缺失条件，绝不悄悄篡改你的硬要求。
- **按需 AI 增强**：配置 DeepSeek / 兼容 API / 本地 Ollama 后，可在详情抽屉点击 **「分析原文」** 提取申请条件、红旗提示与行动清单，或呼出侧边栏 **AI 助理** 进行多轮问答与语音对话。

### 3. 事件时间线、收藏进度、日历导出与生态集成

- **跨源事件聚类与手动拆分**：多个平台同时转发同一岗位/项目时自动归并展示时间线，也支持一键手动拆分并跨重启持久化，原机会 ID 与申请备注不受影响。
- **申请闭环与多端触达**：支持 `已收藏 → 准备中 → 已投递` 进度管理、一键导出 **ICS 日历提醒**、**QQ 邮箱 / 企业微信 / 钉钉 / 飞书** 定时每日简报、局域网 PIN 配对**手机访问**与离线 HTML 快照。
- **开放协议**：内置 **RSS 输出**、**ICS 日历订阅** 与 **MCP（Model Context Protocol）Server**，可直接接入 Claude Desktop、Cursor、Antigravity 等 AI 客户端协同检索。

---

## 系统架构与技术栈

- **桌面宿主层**：Tauri 2 + Rust（原生窗口、系统托盘、单实例锁、动态回环端口、`WindowGate` 一次性票据会话隔离）
- **后端核心层**：Python 3.12 + FastAPI + SQLAlchemy + SQLite（WAL 模式 + FTS5 增量索引 + APScheduler 后台调度 + 纯标准库 RFC 8032 Ed25519 更新验签）
- **前端交互层**：React 19 + TypeScript + Vite 6（`React.lazy` 懒加载分包）+ TanStack Query + Apple HIG 双模式 CSS 令牌体系

```mermaid
flowchart LR
  A["公开网站 / RSS / ATS / 课题组"] --> B["并行采集 · 规范化 · 去重"]
  B --> C[("本地 SQLite + FTS5\nDPAPI / macOS Keychain 加密")]
  C --> D["双雷达互斥 · 事件聚类\n混合检索 · 推荐引擎"]
  D --> E["Tauri 2 原生桌面端\nWindows / macOS / Web / 手机"]
  C --> F["每日简报 · ICS 日历\nRSS · MCP Server"]
  C -. "用户主动触发（可选）" .-> G["DeepSeek / OpenAI 兼容 / 本地 Ollama"]
  G -. "原文分析 · 摘要" .-> C
```

---

## 隐私边界与常见问题

- **数据存在哪里？** 全部留在你的本机磁盘：Windows Beta 位于 `%LOCALAPPDATA%\OpportunityRadarBeta`，macOS Beta 位于 `~/Library/Application Support/OpportunityRadarBeta`，Docker / 源码模式位于 `data/opportunity_radar.db`。
- **API 密钥安全吗？** 桌面版在 Windows 上通过当前账户 **DPAPI** 密封，在 macOS 上通过 **Login Keychain**（Encrypt-then-MAC，只读解密不覆盖主密钥）保护，磁盘无明文密码泄露。
- **可以离线使用吗？** 已同步的所有机会、搜索索引、收藏与申请备注完全支持断网查阅；仅在同步新网页、调用远程模型或推送外部通知时需要网络。
- **怎么参与贡献或反馈问题？** 欢迎提交 [GitHub Issue](https://github.com/risingstarmier/opportunity-radar-oss/issues) 或 PR！相关文档：[架构说明](docs/ARCHITECTURE.md) · [发布与签名指南](docs/RELEASE-GUIDE.md) · [macOS 指南](docs/MACOS-SETUP.md) · [隐私说明](docs/privacy.md) · [安全策略](SECURITY.md) · [故障排查](docs/troubleshooting.md) · [参与贡献](CONTRIBUTING.md) · [MIT 许可](LICENSE)。

---

<p align="center">
  如果机会雷达帮你少错过了一个全奖 PhD、暑研或心仪的 Offer，欢迎点一颗 ⭐ <strong>Star</strong> 支持项目！<br>
  联系作者：<a href="mailto:risingstarmier1019@gmail.com">risingstarmier1019@gmail.com</a> · 互联网精神即是开源精神。
</p>
