# 自动化安装与接入

先确认使用者希望安装、查询还是修改已有配置。已有工作目录时优先复用，避免为同一个人建立第二套数据。

1. 检查工作目录、`git status -sb`、`uv --version`、`node --version` 和 `npm --version`。缺少依赖时参照[启动指南](docs/getting-started.md)。已使用 Docker 的环境请沿用原部署方式。
2. 访问 `http://127.0.0.1:8010/api/v1/health`，检查是否已经运行。没有实例时，在仓库根目录运行 `uv run --locked python scripts/start.py`。无人值守时设置环境变量 `RADAR_NO_BROWSER=1`。
3. 核验健康接口的状态、版本和首页。首次运行可由使用者选择地区和方向，无需粘贴密钥。若只需列出来源包，运行 `uv run --locked opp-radar packs`。
4. 如果使用者需要 MCP，在目标客户端使用以下配置。把目录替换成运行 uv 的环境中可访问的绝对路径。保留已有的其他服务器配置。

```json
{
  "mcpServers": {
    "opportunity-radar": {
      "command": "uv",
      "args": ["--directory", "/path/to/opportunity-radar", "run", "--locked", "opp-radar", "mcp"]
    }
  }
}
```

MCP 使用标准输入输出。Windows 客户端使用 WSL 安装时，可将命令设为 `wsl.exe`，参数从 `-d`、发行版名、`--`、`uv` 开始，接上面的参数。确保 uv 可由该环境启动。

## 操作边界

- 查看机会时可用 `uv run --locked opp-radar search "实习" --limit 10`。本地 API 文档位于 `http://127.0.0.1:8010/docs`。
- 模型、语音、通知和个人资料授权默认由使用者配置。不要在聊天、脚本、提交或命令行中暴露密钥。
- 发送通知、替换来源、恢复备份或改动其他客户端配置之前，确认任务范围。升级或重置前先验证可用备份。
- 结束时说明目录、版本、访问地址、验证结果和未执行的可选步骤。
