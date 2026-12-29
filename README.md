# 机会雷达 · Opportunity Radar

[English](README.en.md) · [安装指南](docs/getting-started.md) · [来源清单](docs/sources.md) · [95 秒上手视频](https://github.com/risingstarmier/opportunity-radar-oss/releases/download/v1.5.0/opportunity-radar.mp4)

找暑研时，你可能在实验室主页看到招募，在另一个网站找到资助说明，最后把截止日期记在手机上。机会雷达把这些线索放进一个可以搜索、收藏和跟进的本地看板。

[![点击下载 95 秒中文上手演示](docs/images/tutorial.png)](https://github.com/risingstarmier/opportunity-radar-oss/releases/download/v1.5.0/opportunity-radar.mp4)

## 第一次用，先找一个项目

1. **选来源。** 选择地区和方向，展开名单，留下想关注的网站。内置来源以天文、物理、计算机和 AI 为主。也可以粘贴招聘列表、实验室主页或 RSS 地址。
2. **核对条件。** 在「发现」搜索学校或关键词。看完资助和截止日期，点击「查看官网」核对当期要求。需要登录的网站可以放进「快捷链接」。
3. **跟进申请。** 收藏后，在「申请」里把进度改为「准备中」或「已投递」。需要按平台筛选、查看星图或导出日历时，切到「完整版」。两种视图共用数据。

## 在电脑上启动

安装 [uv](https://docs.astral.sh/uv/getting-started/installation/) 和 [Node.js 22](https://nodejs.org/)，[下载源码](https://github.com/risingstarmier/opportunity-radar-oss/archive/refs/heads/main.zip)并解压。

| 系统 | 在项目目录中操作 |
| --- | --- |
| Windows | 双击 `scripts\start-windows.bat` |
| macOS、Linux、WSL | 在终端运行 `bash scripts/start-mac-linux.sh` |

第一次启动需要联网下载依赖。保持终端打开，访问 [本机看板](http://127.0.0.1:8010/)。按 Ctrl+C 停止。浏览、收藏和手动管理来源无需模型密钥。界面以中文为主。

## 手机上怎么看

在电脑点「手机」，按提示配置可信网络访问。访客默认只读。要在手机上改进度，请先在电脑设置口令并配对。电脑不常开机时，可以提前导出离线网页，离线副本不会自动更新。

## 使用边界

- 来源包包含实时接口、页面监控和人工整理的项目目录。能打开网页不代表正在招生。资助、资格和日期以原文为准。
- 数据默认保存在本机。模型、语音和通知可能将内容发给所选服务。数据库与备份可能含密钥，请勿上传。详见[隐私说明](docs/privacy.md)。
- 这是个人工具。请勿直接暴露到公网。Docker 桥接访问可能只读，首次配置建议使用上面的原生脚本。

[使用指南](docs/GUIDE.md) · [安全反馈](SECURITY.md)

## 开发与反馈

[项目结构](docs/ARCHITECTURE.md) · [参与开发](CONTRIBUTING.md) · [自动化安装](INSTALL_FOR_AI.md) · [常见问题](docs/troubleshooting.md) · [MIT 许可](LICENSE)

遇到问题可以[提交 Issue](https://github.com/risingstarmier/opportunity-radar-oss/issues)，也可以[联系作者](mailto:risingstarmier1019@gmail.com)。反馈时请附系统、版本和复现步骤，隐去密钥与个人信息。

邮箱：[risingstarmier1019@gmail.com](mailto:risingstarmier1019@gmail.com)

互联网精神即是开源精神。希望大家都能寻找到自己心仪的机会。
