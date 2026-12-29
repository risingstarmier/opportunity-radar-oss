# 参与开发 · Contributing

[项目首页](README.md) · [架构与目录](docs/ARCHITECTURE.md) · [安全反馈](SECURITY.md)

欢迎修正文档、维护来源和改进界面。中英文均可。开始前请查看[已有问题](https://github.com/risingstarmier/opportunity-radar-oss/issues)，避免重复工作。

## 提交问题

| 类型 | 需要的信息 |
| --- | --- |
| 安装或功能异常 | 操作系统、版本、启动方式、最短复现步骤和脱敏后的错误摘要 |
| 来源失效或解析错误 | 来源包名称、公开网址、最近同步时间、关键词和一条对照记录 |
| 功能建议 | 想完成的任务、当前做法、遇到的困难和期望结果 |

安全问题请通过 [SECURITY.md](SECURITY.md) 中的邮箱私下报告。不要上传数据库、备份、配对码、含令牌的网址或真实申请材料。

## 在独立目录开发

从自己的 Fork 克隆项目，从 `main` 创建主题分支。使用独立工作目录和示例数据，确认环境变量 `OPPORTUNITY_RADAR_DATABASE_URL` 没有指向日常使用的数据库。启动测试实例前，检查环境中是否配置了真实密钥和通知渠道。

```sh
git switch -c fix/source-preview
uv sync --locked --extra dev
cd frontend
npm ci
cd ..
```

使用 [启动脚本](docs/getting-started.md) 可预览生产构建。开发前端时，Vite 会将 API 请求转发到本机 8010。启动前先确认该端口运行的是测试实例。

## 验证变更

在仓库根目录执行与改动相关的检查。Python 需要 3.11 或更高版本，前端推荐 Node.js 22。

```sh
uv run --locked ruff check src scripts tests
uv run --locked pytest
cd frontend
npm run typecheck
npm run build
```

- **来源**　配置保存在 [config/source-packs](config/source-packs)。为新来源指定唯一的 `slug`，说明采集方式、过滤条件和最近一次成功解析的日期。用最小样本覆盖正常结果、空结果和解析失败。
- **界面**　说明入口与操作步骤。涉及响应式布局时，附桌面和窄屏截图，使用示例数据。
- **数据**　用临时库验证迁移、重复同步和回退，确认收藏、申请状态和备注得以保留。
- **文档**　检查相对链接和插图。首页内容变化时同步更新 [English README](README.en.md)。

## 发起 Pull Request

使用 `git diff --cached` 检查暂存内容。提交说明应涵盖改动原因、验证结果和未测试的范围。涉及配置或数据时，请写明升级与回退方式。

需要对照发布版时，可用 `git worktree add --detach ../or-stable v1.5.0` 检出独立目录。代码回退不会恢复数据库。发布新版本时，同步更新首页的源码下载链接、演示链接和 [版本标识](docs/images/badges/release.svg)。仓库内的 [CI 配置示例](docs/ci-workflow.yml) 仅供参考。

## English summary

Issues and pull requests are welcome in English or Chinese. Fork the repository, branch from `main` and develop against a separate database. Run the relevant checks above and describe what you tested. Source changes should include a public URL, collector settings and a minimal reproducible example. Use sample data for UI screenshots. Keep credentials, backups, pairing links and personal records out of public submissions. [Report security issues privately](SECURITY.md).
