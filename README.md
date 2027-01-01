<p align="center"><img src="frontend/public/icon-192.png" width="76" alt="机会雷达图标"></p>

# 机会雷达 Opportunity Radar

**机会雷达（OR）是一款开源的科研机会搜索、招聘信息订阅和申请进度管理工具。** 在自己的电脑上订阅高校、实验室和企业的公开招聘页，查找暑研、全奖博士、奖学金、科研助理、实习与全职岗位。找到合适的机会后，可以对照条件、收藏原文、记录申请进度，再把截止日期导入日历。

[下载 Windows 安装包](https://github.com/risingstarmier/opportunity-radar-oss/releases/download/v2.1.0/Setup.exe) · [English README](README.en.md) · [下载最新版](https://github.com/risingstarmier/opportunity-radar-oss/releases/latest) · [观看 27 秒演示](https://github.com/risingstarmier/opportunity-radar-oss/releases/download/v1.7.1/opportunity-radar-1.7.1.mp4) · [安装指南](docs/getting-started.md) · [使用手册](docs/GUIDE.md) · [更新记录](CHANGELOG.md)

[![稳定版 2.1.0](docs/images/badges/release.svg)](https://github.com/risingstarmier/opportunity-radar-oss/releases/tag/v2.1.0) [![MIT](docs/images/badges/license.svg)](LICENSE) [![Python 3.11+](docs/images/badges/python.svg)](pyproject.toml) [![React 19](docs/images/badges/react.svg)](frontend/package.json)

**2.1.0**　试着搜「对撞机中的顶夸克」或「想找全栈程序员的工作」。默认在已同步的机会中检索。具体岗位优先展示，来源目录单独标记。点击标题查看原文与完整条件，再决定要不要收藏。

![科研看板按课题方向、机会类型和地区整理科研岗位与暑研项目](docs/images/research210.png)

### 搜索怎样工作

- 本地检索结合 SQLite FTS5、BM25 和中英文同义词。地区、阶段、资助与工作方式参与筛选。部分匹配会提示缺少的条件。结果取决于已启用的信源和最近同步情况。
- 看板上的 AI 筛选需要配置模型。主动发起后，查询和当前筛选范围内的候选信息会发给所选服务商。可选的云端向量检索是独立设置，启用后也会发送文本。在线服务可能产生费用。
- 标题可能由关键词提炼。报名截止和会议时间分别展示，目录页需逐项核实开放时间。申请前请核对原文。

## 你在找什么机会？

| 目标 | 建议从这里开始 | 打开原文后核对 |
| --- | --- | --- |
| 暑期科研、交换项目、科研实习 | 科研版 → 暑研 / 实习，搜索学科或学校 | 年级、到岗时间、差旅和住宿补贴 |
| 全奖硕士、博士招生、奖学金 | 科研版 → 学位项目，结合地区、资助筛选 | 学费减免、生活津贴、国际生资格和单独申请要求 |
| 博士后、研究助理、实验室职位 | 关注院系招聘页、导师主页和研究所公告 | 合同期限、研究方向、推荐信和材料投递方式 |
| AI 实习、校招、社招、远程工作 | 就业版 → 实习或招聘，按公司、城市或工作方式筛选 | 现场要求、薪资币种、合同性质和工作许可 |
| 开源项目、创业计划、会议资助 | 添加项目官网或订阅，搜索项目名称 | 报名窗口、申请资格和资助范围 |

比如你既想申请海外天文暑研，又在看上海的机器学习实习。可以在科研版关注天文台和课题组，在就业版筛选上海的岗位。两边分别记住推荐偏好，共用来源库和「我的申请」。切换看板后，已经收藏的项目和写下的备注仍在原处。

![就业看板浏览实习和招聘岗位，按地区、工作方式与薪资筛选](docs/images/jobs210.png)

## 选择安装方式

机会雷达运行在电脑上，手机可以在授权后查看。浏览、筛选、收藏和规则日报无需 API Key。使用在线模型时，费用由你选择的服务商收取。

| 使用场景 | 下载与启动 | 使用说明 |
| --- | --- | --- |
| Windows 64 位电脑 | **[下载 Setup.exe](https://github.com/risingstarmier/opportunity-radar-oss/releases/download/v2.1.0/Setup.exe)**，双击安装 | [图标、数据、升级与卸载](docs/WINDOWS-SETUP.md) |
| 已有 Docker Compose | [下载源码 ZIP](https://github.com/risingstarmier/opportunity-radar-oss/releases/download/v2.1.0/opportunity-radar-2.1.0.zip)，解压后在项目目录运行下方命令 | [登录、时区与备份](docs/DOCKER.md) |
| macOS、Linux、WSL 或参与开发 | [下载源码 ZIP](https://github.com/risingstarmier/opportunity-radar-oss/releases/download/v2.1.0/opportunity-radar-2.1.0.zip)，使用启动脚本 | [源码安装](docs/getting-started.md) |

### Windows 安装版

双击安装向导，完成后打开桌面上的「机会雷达 (Windows)」。控制中心会启动本机服务并打开默认浏览器。无需安装 WSL、Docker、Python 或 Node.js，也无需输入命令。

安装包尚未签名，Windows 可能提示未知发布者。[核对 SHA-256](https://github.com/risingstarmier/opportunity-radar-oss/releases/download/v2.1.0/SHA256SUMS.txt) · [回退到 v1.9.0](https://github.com/risingstarmier/opportunity-radar-oss/releases/tag/v1.9.0)

### Docker Compose

```sh
docker compose up -d --build
docker compose ps
docker compose exec opportunity-radar python -m opportunity_radar.docker_console
```

等服务显示 healthy 后执行最后一行，在[本机看板](http://127.0.0.1:8010/)输入一次性管理码。Windows 和 Docker 使用独立数据库。已有用户请先备份，保留原来的目录。

### 从源码启动

1. 安装 [uv](https://docs.astral.sh/uv/getting-started/installation/) 和 [Node.js 22](https://nodejs.org/)，重新打开终端。首次运行需联网下载依赖并构建页面。
2. [下载 v2.1.0 源码压缩包](https://github.com/risingstarmier/opportunity-radar-oss/releases/download/v2.1.0/opportunity-radar-2.1.0.zip)，解压到可长期保留的目录，找到包含 `pyproject.toml` 的文件夹。
3. 按下表启动。看到服务就绪后，访问 [本机看板](http://127.0.0.1:8010/)。无需注册 OR 账号，浏览、筛选与收藏无需模型密钥。

| 系统 | 启动方法 |
| --- | --- |
| Windows | 双击 `scripts\start-windows.bat`，或在 PowerShell 执行 `.\scripts\start-windows.bat` |
| macOS / Linux | 在项目目录执行 `bash scripts/start-mac-linux.sh` |
| WSL 2 | 在 Windows 资源管理器双击 `scripts\start-wsl.cmd`：同步依赖、注册后台服务、创建桌面快捷方式并打开看板；也可在 WSL 终端运行 `bash scripts/start-wsl.sh` |

熟悉 Git 的用户也可以克隆项目，随后运行对应系统的启动脚本。

```sh
git clone https://github.com/risingstarmier/opportunity-radar-oss.git
cd opportunity-radar-oss
```

保持服务运行才能定时同步。关闭浏览器不会停止服务，在启动终端按 Ctrl+C 可以退出。已有安装请先看[更新并保留数据](docs/getting-started.md#更新并保留数据)。新目录默认使用新的数据库。

不想一直开着终端时，在项目目录运行 `.venv/bin/opp-radar open`：看板已在运行就直接打开浏览器，否则在后台启动服务后再打开。`.venv/bin/opp-radar service install` 可以注册 systemd 用户服务，详见[后台运行与一键打开](docs/getting-started.md#后台运行与一键打开)。

## 第一次使用，先建一份自己的来源名单

1. **选地区。** 在「来源 → 初始组合」选择热门城市、大区、全国与线上、港澳台或海外地区。选中具体城市会取消「中国大陆（全部）」。跨地区来源可单独勾选。
2. **选领域。** 每个地区可以关注不同领域。比如北京选人工智能、武汉选物理、英国与爱尔兰选天文。可在「编辑名单」增减网站或添加自定义领域。
3. **核对网站。** 同一个来源出现在多个组合里只选一次。只想补充新网站时，点「只保留未添加的网站」。重新应用内置配置可能覆盖手动修改并启用已暂停的来源。
4. **添加并同步。** 回到「我的来源」核对同步时间和结果。某个网站为空时，先看原文、关键词和发布日期，再决定是否修改或暂停。
5. **保存常用组合。** 「新建组合」适合长期维护跨地区名单。临时勾选保存在当前浏览器中，切换设备时需要重新检查。

| 按地区组合 | 按主题浏览来源包 |
| --- | --- |
| [![北京、上海、广州、深圳分别选择关注领域](docs/images/regions17.jpg)](docs/images/regions17.jpg) | [![按高校院所、天文物理、计算机和 AI 分类的来源包](docs/images/packs17.jpg)](docs/images/packs17.jpg) |

### 可以订阅哪些网站？

内置 **15 个来源包、154 条配置、129 个不同入口网址**。同一网站可以使用不同查询条件。覆盖高校、科研院所、天文台、科技企业、招聘平台、奖学金目录和开源活动。来源按机构或覆盖范围归类，具体岗位可能位于其他城市。

| 你手头有什么 | 如何添加 |
| --- | --- |
| 学院公告、招聘列表、RSS / Atom 订阅 | 在「添加来源」粘贴网址，先识别并检查预览 |
| 导师主页、项目说明页 | 有「单页更新」选项时可追踪内容变化 |
| Greenhouse、Lever、Ashby 等企业招聘页 | 优先检查内置来源包，或使用公开招聘页识别功能 |
| 登录后才能看的平台、微信群或社交媒体消息 | 将页面保存为快捷链接，或手动贴入单条机会。请遵守平台规则 |
| 自己整理的配置文件 | 使用来源配置导入，确认网址和规则后同步。完整数据迁移应另做数据库备份 |

上次入口检查中，121 个网址返回 HTTP 200。另有 5 个访问受限和 3 个响应异常。网页能打开不能保证解析成功、招聘仍开放或适合申请。[查看逐项检查方法与结果](docs/sources.md) · [浏览来源配置](config/source-packs/)

## 从搜索到提交申请

- **搜索。** 按 Ctrl+K 或 ⌘K 打开全局搜索。试试「欧洲 全奖博士」「上海 AI 实习」「天文 暑研」。看板内的搜索框适合在当前结果中继续缩小范围。
- **比较。** 简约版适合连续阅读，完整版提供卡片、平台、资助和地图等视图。推荐排序供浏览参考，不能预测录用概率。可按批次换一组，也可直接筛选。
- **核实。** 打开详情，查看来源、资格、资助或薪酬，点「查看官网」核对原文。滚动申请可能提前结束，日期待核实的机会请自行确认。
- **跟进。** 点击书签收藏，在「我的申请」记录准备中、已投递等状态。把下一步写进备注，例如「周五前请导师确认推荐信」。实际投递在原网站完成。
- **提醒。** 导出 ICS 文件到日历。没有明确日期的记录会被跳过，已下载的文件不会随官网变更自动更新。

| 简约版阅读 | 按来源浏览星图 |
| --- | --- |
| ![简约版项目列表与详情对照](docs/images/discovery.png) | ![星图按来源展示机会分布](docs/images/stars.png) |

## 设置、每日简报与手机访问

桌面端使用左侧分类，手机端先选分类再进入详情。修改后按当前页面的保存按钮。深色模式开关位于设置列表底部。

![机会雷达设置，日常使用、智能服务和系统三组入口](docs/images/desktop171.jpg)

| 设置 | 用法 |
| --- | --- |
| 偏好与同步 | 填写申请阶段和方向，调整地区、降低优先级的词和打开时的刷新间隔 |
| 简报与通知 | 选择 QQ 邮箱、企业微信、钉钉、飞书或其他渠道。核对收件人后测试，再启用每日简报。默认时间为服务所在地 08:00 |
| 手机访问 | 在可信网络内按提示配对。访客默认只读。离线网页保留导出时的内容 |
| AI 模型 | 可选接入 DeepSeek、兼容服务或本地 Ollama。先测试连接，再按需生成摘要、提取条件和提问 |
| 语音 | 设置语音输入与朗读，试用前确认浏览器麦克风权限。浏览器语音可能调用网络服务 |
| 应用集成 | 复制 RSS、日历订阅地址或 MCP 配置，连接阅读器、日历和支持 MCP 的工具 |
| 数据与备份 | 查看运行状态，升级、换机或批量清理前先备份 |

| 查看详情 | 跟进申请 | 离线阅读 |
| --- | --- | --- |
| ![手机查看项目详情](docs/images/detail.png) | ![手机查看申请进度](docs/images/applications.png) | ![手机端离线快照](docs/images/offline.png) |

截图和视频使用演示数据，手机画面来自窄屏浏览器。星图包含模拟记录。演示中的岗位、数字和薪资仅用于说明操作。

## 数据、隐私与常见问题

**可以完全离线使用吗？** 已保存的信息可以在本机查看。源码首次构建、抓取网站、在线模型与消息推送需要相应的网络连接。电脑休眠或服务停止时，定时任务无法按时运行。

**数据在哪里？** Windows 安装版的数据在 `%LOCALAPPDATA%\OpportunityRadar\data`。源码和 Docker 默认数据库为 `data/opportunity_radar.db`。个人偏好、备注、申请记录和服务密钥可能随数据库一起备份。请妥善保管备份、配对码和导出文件，不要将它们上传到公开仓库。

**哪些内容可能发给外部服务？** 同步会访问选中的网站。启用远程模型时，提问、公告和筛选条件可能发给服务商。请检查备注和历史对话授权。第三方模型、语音和通知服务可能收费。

**手机可以在外面访问吗？** 默认仅监听本机。先在可信网络使用配对和口令，外出阅读可导出离线快照。只读访客仍可能看到项目与进度，请勿直接暴露到公网。

**为什么没有结果？** 清除搜索与筛选，确认来源已启用并查看同步结果。部分网站限制自动访问或改变页面结构，可暂用快捷链接。更多情况见[故障排查](docs/troubleshooting.md)。

## 技术栈与二次开发

Python 3.11+、FastAPI、SQLAlchemy 和 SQLite 负责采集、存储、查询与定时任务。前端采用 React 19、TypeScript、Vite 和 TanStack Query。命令行、REST API 和 MCP 共用核心业务模块。支持原生脚本和 [Docker Compose](docs/getting-started.md#docker-compose)。



```mermaid
flowchart LR
  A[公开网站与订阅] --> B[采集与去重]
  B --> C[(本机 SQLite)]
  C --> D[科研与就业看板]
  D --> E[收藏与申请]
  C --> F[简报与日历]
  C -. 按需 .-> G[模型服务]
  G -. 摘要 .-> C
```

[数据与隐私](docs/privacy.md) · [报告安全问题](SECURITY.md) · [备份与恢复](docs/GUIDE.md#备份与恢复)

## 开发与反馈

[项目结构](docs/ARCHITECTURE.md) · [参与开发](CONTRIBUTING.md) · [自动化安装](INSTALL_FOR_AI.md) · [常见问题](docs/troubleshooting.md) · [MIT 许可](LICENSE)

遇到问题可以[提交 Issue](https://github.com/risingstarmier/opportunity-radar-oss/issues)，也可以[联系作者](mailto:risingstarmier1019@gmail.com)。反馈时请附系统、版本和复现步骤，隐去密钥与个人信息。

邮箱：[risingstarmier1019@gmail.com](mailto:risingstarmier1019@gmail.com)

互联网精神即是开源精神。希望大家都能寻找到自己心仪的机会。
