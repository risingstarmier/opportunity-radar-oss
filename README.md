<p align="center">
  <img src="frontend/public/icon-192.png" width="76" alt="">
</p>

<h1 align="center">机会雷达</h1>

<p align="center">在本地追踪暑研、奖学金、研究生项目和招聘信息。</p>

<p align="center">
  <a href="https://github.com/risingstarmier/opportunity-radar-oss/releases/latest"><img alt="Release v1.7.0" src="docs/images/badges/release.svg"></a>
  <a href="LICENSE"><img alt="MIT License" src="docs/images/badges/license.svg"></a>
  <a href="pyproject.toml"><img alt="Python 3.11+" src="docs/images/badges/python.svg"></a>
  <a href="frontend/package.json"><img alt="React 19" src="docs/images/badges/react.svg"></a>
</p>

<p align="center">
  <a href="README.en.md">English</a> ·
  <a href="docs/getting-started.md">安装指南</a> ·
  <a href="docs/GUIDE.md">使用指南</a> ·
  <a href="https://github.com/risingstarmier/opportunity-radar-oss/releases/download/v1.5.0/opportunity-radar.mp4">95 秒演示</a> ·
  <a href="CHANGELOG.md">版本记录</a>
</p>

**Opportunity Radar** 把分散在高校、实验室和招聘网站的公告汇集到一处。按机构或地点搜索，对照申请条件与资助范围，再把感兴趣的项目加入申请清单。基础功能无需模型密钥。

![简约版的发现页，左侧按相关性排列项目，右侧显示冲绳科研实习的条件、资助和官网入口](docs/images/discovery.png)

## 快速开始

1. 安装 [uv](https://docs.astral.sh/uv/getting-started/installation/) 和 [Node.js 22](https://nodejs.org/)，然后[下载稳定版源码](https://github.com/risingstarmier/opportunity-radar-oss/archive/refs/tags/v1.7.0.zip)并解压。
2. 在解压后的项目目录启动服务。Windows 双击 `scripts\start-windows.bat`。macOS、Linux 或 WSL 在终端运行 `bash scripts/start-mac-linux.sh`。
3. 首次启动会联网安装依赖。保持终端打开，访问[本机看板](http://127.0.0.1:8010/)。使用结束后按 Ctrl+C 停止服务。

首次使用可以跳过模型设置。建议先选一个地区和一个方向，展开网站名单，确认后添加。[其他安装方式与更新步骤](docs/getting-started.md)

## 从发现到申请

| 任务 | 在哪里操作 |
| --- | --- |
| 关注网站 | 在「来源」选择初始组合或来源包。也可以粘贴 RSS、招聘列表或实验室主页。需要登录的页面保存到「快捷链接」。 |
| 核对要求 | 在「发现」搜索项目，查看资格、资助和日期。点击「查看官网」确认当期公告。 |
| 跟进进度 | 收藏后，在「申请」里标记「准备中」或「已投递」。切到「完整版」可筛选、看星图、导出截止日历。 |
| 定时查看 | 在「设置 → 推送与定时」配置早报。定时任务需要电脑保持唤醒，服务持续运行。 |

| 按地区和方向选网站 | 按主题安装来源包 |
| :---: | :---: |
| [![按地区和方向选网站](docs/images/regions17.jpg)](docs/images/regions17.jpg) | [![按主题安装来源包](docs/images/packs17.jpg)](docs/images/packs17.jpg) |

| 在完整版筛选、导出日历 | 在星图按来源浏览 |
| :---: | :---: |
| [![在完整版筛选、导出日历](docs/images/board.png)](docs/images/board.png) | [![在星图按来源浏览](docs/images/stars.png)](docs/images/stars.png) |

科研版和就业版共用收藏与申请记录，分别保存推荐偏好和来源筛选。科研版默认选中天文和人工智能，就业版默认选中就业与实习、人工智能。

打开 **来源 → 初始组合**，选择城市或大区，再按地区调整领域。可从 15 个包的 154 条配置中挑选网站，或新建自己的组合。只想补充来源时，点「只保留未添加的网站」。部分配置共用网址，详见[来源检查](docs/sources.md)。

### 手机上查看

在电脑点击「手机」，选择可信网络访问或导出离线网页。访客默认只读。要修改进度，先在电脑上设置口令并配对。离线副本保留导出时的内容。

| 项目详情 | 申请进度 | 离线阅读 |
| :---: | :---: | :---: |
| ![项目详情](docs/images/detail.png) | ![申请进度](docs/images/applications.png) | ![离线阅读](docs/images/offline.png) |

以上截图使用示例数据。星图用扩充的模拟数据展示多条记录，手机画面来自窄屏浏览器。

## 数据与隐私

本项目面向个人使用，默认仅监听本机。请勿直接暴露到公网。数据库和备份可能含有密钥。开启远程模型、语音或消息推送后，相关内容可能发送给所选服务。

[数据与隐私](docs/privacy.md) · [报告安全问题](SECURITY.md) · [备份与恢复](docs/GUIDE.md#备份与恢复)

## 开发与反馈

[项目结构](docs/ARCHITECTURE.md) · [参与开发](CONTRIBUTING.md) · [自动化安装](INSTALL_FOR_AI.md) · [常见问题](docs/troubleshooting.md) · [MIT 许可](LICENSE)

遇到问题可以[提交 Issue](https://github.com/risingstarmier/opportunity-radar-oss/issues)，也可以[联系作者](mailto:risingstarmier1019@gmail.com)。反馈时请附系统、版本和复现步骤，隐去密钥与个人信息。

邮箱：[risingstarmier1019@gmail.com](mailto:risingstarmier1019@gmail.com)

互联网精神即是开源精神。希望大家都能寻找到自己心仪的机会。
