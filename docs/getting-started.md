# 安装与更新

[项目首页](../README.md) · [使用指南](GUIDE.md) · [常见问题](troubleshooting.md)

如果这台电脑已装好机会雷达，先打开[本机看板](http://127.0.0.1:8010/)。页面正常显示就可以继续使用。重新解压到新目录可能会打开一个空数据库。

## 选择版本

- [Windows x64 安装版](WINDOWS-SETUP.md) 内置运行环境，双击即可安装。
- [Docker Compose](DOCKER.md) 使用容器构建和运行，无需在宿主机安装开发工具。
- 下方步骤适用于希望运行源码的用户。

## 准备环境

1. 安装 [uv](https://docs.astral.sh/uv/getting-started/installation/) 和 [Node.js 22](https://nodejs.org/)。安装后重新打开终端。uv 管理 Python 环境，npm 随 Node.js 安装。
2. [下载 v1.9.0 源码](https://github.com/risingstarmier/opportunity-radar-oss/archive/refs/tags/v1.9.0.zip)，解压到有写入权限、可以长期保留的文件夹。
3. 找到包含 `pyproject.toml` 和 `scripts` 的目录。下面的命令均在这个目录中运行。

如果习惯用 Git，可以克隆主分支，后续通过 Git 更新。

```sh
git clone https://github.com/risingstarmier/opportunity-radar-oss.git
cd opportunity-radar-oss
```

## 启动

| 环境 | 操作 |
| --- | --- |
| Windows | 双击 `scripts\start-windows.bat`，或在 PowerShell 运行 `.\scripts\start-windows.bat` |
| macOS、Linux | 在终端运行 `bash scripts/start-mac-linux.sh` |
| WSL | 在 Windows 资源管理器双击 `scripts\start-wsl.cmd`（推荐），或在 WSL 终端运行 `bash scripts/start-wsl.sh` 或 `bash scripts/start-mac-linux.sh` |

首次启动需要联网下载依赖并构建页面。等终端提示启动成功，浏览器会打开 [http://127.0.0.1:8010/](http://127.0.0.1:8010/)。关闭浏览器标签不会停止服务。在启动终端按 Ctrl+C 可停止服务和定时任务。

如果看不到页面，检查[服务状态](http://127.0.0.1:8010/api/v1/health)。正常时 `status` 为 `ok`，并显示版本号。若 8010 已被另一个程序占用，可临时设置 `RADAR_PORT`。

```powershell
# Windows PowerShell
$env:RADAR_PORT = "8011"
.\scripts\start-windows.bat
```

```sh
# macOS、Linux、WSL
RADAR_PORT=8011 bash scripts/start-mac-linux.sh
```

这时请访问 [8011 端口](http://127.0.0.1:8011/)。不要让两个运行中的实例共用个人数据库。

## 后台运行与一键打开

不想让终端一直开着时：

- **WSL**：在 Windows 资源管理器双击 `scripts\start-wsl.cmd`，或在 WSL 终端运行 `bash scripts/start-wsl.sh`。脚本会同步依赖、构建页面、注册 systemd 用户服务，并在 Windows 桌面创建「Opportunity Radar」快捷方式；以后双击桌面图标即可打开看板。`RADAR_PORT` 同样适用。
- **打开看板**：运行 `.venv/bin/opp-radar open`（Windows 为 `.venv\Scripts\opp-radar.exe open`）。看板已在运行就直接打开浏览器，否则在后台启动服务，等就绪后再打开；`--no-browser` 只启动并打印地址。日志写入 `data/logs/server.log`。
- **只管理服务**：`.venv/bin/opp-radar service install` 注册并启动 systemd 用户服务（需要 Linux 或启用了 systemd 的 WSL），`service status` 查看状态，`service uninstall` 移除。`--shortcut` 会同时创建 Windows 桌面快捷方式。
- 给 `open` 或 `service install` 加 `--port` 可临时换端口。

## Docker Compose

[Docker 部署、登录和回退](DOCKER.md)

在解压后的项目目录运行以下命令。首次构建需要联网下载依赖。Windows 安装版用户可以跳过本节。

```sh
docker compose up -d --build
docker compose ps
docker compose exec opportunity-radar python -m opportunity_radar.docker_console
```

1. 等服务显示 healthy，打开[本机看板](http://127.0.0.1:8010/)，粘贴最后一条命令显示的管理码。不要分享或截图。每个码只能用一次，5 分钟后失效。再次生成会替换旧码。
2. 登录满 12 小时或重启服务后，刷新页面并重新运行最后一条命令。只从本机访问，保留 Compose 的回环端口绑定。不要向公网发布容器端口。如果 Windows 安装版已占用 8010，可把映射改为 `127.0.0.1:8011:8010`，然后通过 8011 打开。两种部署各有独立数据库。
3. 定时任务默认使用上海时间。如需更改，在项目的 `.env` 中设置 `TZ=Europe/London` 等时区，然后运行 `docker compose up -d`。电脑休眠或服务停止时无法按时采集。
4. 数据和信源包保存在宿主机的 `data/` 和 `config/source-packs/`。Docker 内保存的模型密钥可能以明文存入 SQLite 和快照。限制这两个目录的访问权限，避免提交个人配置。运行 `docker compose stop` 停止服务。

Linux 默认使用 UID 和 GID 1000。非 root 用户可用 `id -u` 与 `id -g` 查看自己的编号，将对应的 `RADAR_UID` 和 `RADAR_GID` 写入 `.env` 后重新创建容器。若旧版留下 root 所有的目录，先停服、备份，确认路径和归属，再让运行账户对上述两个目录及其中的文件可读写。不要开放所有人的写权限。

## 更新并保留数据

1. 在「数据与备份」创建备份，另存自定义来源包。检查是否使用了自定义数据库路径。
2. 停止服务。使用 Git 时，检查 `git status`，工作区干净后执行 `git pull --ff-only`。使用 ZIP 时，解压到新目录，保留原目录以便回退。在默认 SQLite 配置下，停止旧服务后可将原 `data/` 复制到新项目的空数据目录。不要覆盖已有数据。
3. 检查自定义来源包，按需逐个迁入，避免覆盖新版内置配置。用原启动方式重启。Docker 用户需要重新构建。
4. 核对版本、来源、收藏和申请进度，确认无误后再处理旧目录。备份可能包含密钥，请单独保管。

[开始使用](GUIDE.md) · [数据与隐私](privacy.md) · [排查启动问题](troubleshooting.md)
