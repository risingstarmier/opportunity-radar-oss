# 启动机会雷达

先访问 [本机看板](http://127.0.0.1:8010/)。如果已经可以打开，请直接阅读[使用指南](GUIDE.md)。一台电脑通常只需一份工作目录，不必在 Windows 和 WSL 各安装一次。

## 下载

在 GitHub 仓库中选择 **Code → Download ZIP**，解压到可以长期保留的目录。也可使用 Git 克隆。以下命令在含有 `pyproject.toml` 的目录中运行。

## 选择启动方式

### Windows

1. 安装 [uv](https://docs.astral.sh/uv/getting-started/installation/) 和 [Node.js LTS](https://nodejs.org/)。安装后关闭旧的终端窗口。
2. 双击 `scripts\start-windows.bat`。第一次会下载依赖、构建页面并启动服务。
3. 保持终端打开。使用结束后，在终端按 Ctrl+C 停止服务。

### macOS、Linux 或 WSL

安装同样的两个工具。在终端中运行以下命令。

```sh
bash scripts/start-mac-linux.sh
```

在 WSL 中，若浏览器没有自动打开，在 Windows 访问 [本机看板](http://127.0.0.1:8010/)。手动启动的服务随终端退出而停止。已有后台服务时，请用原来的服务管理方式启动和停止。

### Docker Compose

> 桥接网络下服务可能把宿主机识别为只读访客。首次设置和日常管理建议使用原生脚本。

已安装 Docker Compose 的用户可直接启动，无需在主机另装 uv 或 Node.js。

```sh
docker compose up -d --build
docker compose ps
```

服务就绪后访问 [本机看板](http://127.0.0.1:8010/)。停止时使用 `docker compose stop`。数据和来源包分别保存在主机的 `data/` 和 `config/source-packs/`，运行容器的用户需要写入权限。

## 如何判断启动成功

[健康检查](http://127.0.0.1:8010/api/v1/health) 返回 `status` 为 `ok`，首页能显示看板或首次设置。默认服务仅监听本机。打开页面后可跳过模型设置。

## 更新

进入「数据与备份」创建备份，另存手动添加的来源包。停止服务，再更新同一目录的代码。使用 Git 的用户先检查 `git status`，工作区干净时可运行 `git pull --ff-only`。重新运行原脚本，依赖或页面源码有变化时会自动重建。Docker 用户重新运行上面的构建命令。

[开始使用](GUIDE.md) · [启动失败时怎么办](troubleshooting.md)
