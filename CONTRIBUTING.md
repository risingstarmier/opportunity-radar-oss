# 开发与回退

`main` 只保留通过验证的版本。每项变更写明可复现的问题、处理方式、验证和回退办法。界面变更附桌面与窄屏效果，数据变更附临时库测试。提交前检查 `git diff --cached`，不要提交本机数据库、密钥、浏览器资料或真实申请记录。

## 运行检查

在仓库根目录执行。前端使用 Node.js 22 或其他兼容版本。

```sh
uv sync --locked --extra dev
uv run --locked ruff check src scripts tests
uv run --locked pytest
cd frontend
npm ci
npm run typecheck
npm run build
```

现有 [CI 模板](docs/ci-workflow.yml) 供有工作流写入权限的维护者使用。在项目正式启用前，按上面的命令完成本地检查。发布时同步更新 Python 包、前端清单、两份锁文件和版本记录。

## 提交和回退

从 main 建立主题分支。在 PR 中写明复现步骤、改动范围和测试结果。新增来源时，请说明网址、类型、关键词和最近一次成功解析的日期。不要提交登录凭证或整篇转载。

Use a topic branch and include reproduction steps and test results in your PR. For new sources, document the public URL, collector type, filters and last successful check.

需要对照发布版时运行 `git worktree add --detach ../or-stable v1.5.0`。切换代码不会恢复数据库，请先备份数据，使用独立目录验证。
