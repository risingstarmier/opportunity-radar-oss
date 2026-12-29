# 开发导览

一个 FastAPI 进程同时提供网页、REST API 和定时任务。React 页面通过 HTTP 请求读取数据，命令行与 MCP 直接复用 Python 业务模块。默认数据库是本机 SQLite。

```mermaid
flowchart LR
    A[订阅与网页] --> B[采集和去重]
    B --> C[(本地数据库)]
    C --> D[筛选与排序]
    D --> E[看板与申请记录]
    D --> F[简报与日历]
    C -. 按配置生成摘要 .-> G[模型服务]
    G -. 结果 .-> C
```

## 从哪里开始读

| 任务 | 入口 | 主要约束 |
| --- | --- | --- |
| 修改网页 | `frontend/src/App.tsx`、`components/`、`api.ts`、`types.ts` | React 19、TypeScript、TanStack Query。调整响应字段时同步更新类型 |
| 新增来源 | `config/source-packs/`、`collectors/`、`ingestion/probe.py` | 提供可回放的最小样本，分别验证零结果和解析失败 |
| 处理更新 | `ingestion/sync.py`、`normalization.py`、`heat.py` | 记录起止时间、来源错误和新增数量。相同内容重复同步不应丢失用户状态 |
| 查询与分析 | `api/main.py`、`advisor.py`、`enrichment.py`、`assistant.py` | 规则评分与可选模型分开。发给模型的偏好通过 `settings.model_profile` 读取 |
| 申请与导出 | `models.py`、`calendar_export.py`、`rss_export.py` | 收藏、进度和备注位于机会记录。批量导出不得扩大请求范围 |
| 本地维护 | `db.py`、`system_health.py`、`recipes.py` | SQLite WAL 和滚动备份。重置前检验备份，配置导出与整库备份分开 |
| 手机访问与快照 | `mobile_access.py`、`components/MobileAccessPanel.tsx` | 本地生成 SVG 二维码，区分回环与代理请求，导出的静态快照不得包含任何密钥或私人备注 |
| 简报与外部连接 | `scheduler.py`、`notify.py`、`daily_report.py`、`cli.py`、`mcp_server.py` | 定时任务依赖常驻进程。多进程实例不能共享内存锁 |

未标前缀的 Python 路径相对于 `src/opportunity_radar/`。开发服务由 Vite 代理 `/api` 到 8010。生产页面位于 `frontend/dist/`，启动器在创建 API 服务前构建资源。

## 数据边界

默认库为 `data/opportunity_radar.db`，可通过 `OPPORTUNITY_RADAR_DATABASE_URL` 指定其他数据库。切换测试分支前使用独立数据库，不要让多个服务共享正式数据。配置文件中的来源包与数据库备份分开保存。Docker 运行目录通过 `OPPORTUNITY_RADAR_ROOT` 指定。

打开页面可能补跑同步。自动任务根据本地时间执行。最近尝试日期与成功日期分别记录，投递失败后先检查渠道再决定是否手动重试。详见[隐私说明](privacy.md)。

## 当前限制

看板默认加载前 250 条，快捷搜索只查已加载项目。匹配分是排序依据。日期字段并不总是标准格式，不能据此断言所有项目都在开放申请。测试和分支策略见[开发约定](../CONTRIBUTING.md)。
