# Opportunity Radar · v2.0.3 移动端溢出修复与中文标题覆盖收尾

**2027-01-01：在 v2.0.2 审核基础上，按 GPT 使用的 Apple HIG 设计系统修复 390px 移动端横向溢出回归（P1），并完成中文标题展示覆盖、词典/兜底修正、AI 搜索状态条挤压、版本记录与 lint 清理（P2）。本地审核版本，未推送、未发布、不覆盖正式安装。**

## 恢复 / 验收
- 工作区 `D:/Opportunity Rader/OR-windows`，分支 `fix/v2.0.3-p1-p2`，本地检查点 `headline-203-review`；基线 v2.0.2 = `fd4ee7f` / `headline-202-review`。
- 审核资料 `D:/Opportunity Rader/OR-review/v2.0.3/`：本说明、`browser-check.cjs` + `browser-check.log`、1320/390 像素截图、`pytest-full.log`、`headline-tests.log`、`ruff-full.log`、`expanded-headline-audit-v2.0.3.json`、`headline-diff-v2.0.3.json`、`stable-headline-audit-v2.0.3.json`、源码审核 ZIP 与 `SHA256SUMS.txt`。
- 预览复现：使用 v2.0.2 审核配置的隔离快照数据库（`OR-review/v2.0.2/OpportunityRadar/data/opportunity_radar.db` 拷贝到临时目录，未使用个人数据库/Key/笔记）；Linux 侧以 `PYTHONPATH=<src> OPPORTUNITY_RADAR_ROOT=<root> OPPORTUNITY_RADAR_DESKTOP_HOME=<profile> python -m uvicorn opportunity_radar.api.main:app --port 18203` 启动，健康检查确认 `2.0.3`。自动同步与自动驾驶未开启，QA 临时收藏记录已还原。
- 此前 18185–18189 预览端口均不可达；正式安装 `or-release17`（:8010，1.8.0）与公开仓库未改动。

## 学到的 Apple 设计审美（GPT 在 OR 前端沿用的 HIG 体系）
- **单源设计 token**：`frontend/src/styles.css` 顶部集中定义日/夜两套变量（浅色画布 `#f5f5f7`、纯白卡片、`--muted #6e6e73`、`--text-secondary #424245`、Apple 蓝 `--accent #0071e3`、`--radius 18px`、柔和阴影与 `--ease`）；各组件 CSS 只引用变量，不各自造色。
- **Apple HIG 视觉语法**：毛玻璃吸顶顶栏（`saturate(180%) blur(22px)`）、分段胶囊控件（顶栏导航、Top-N 档位）、Squircle 比例圆角卡片、柔和多层环境阴影、Apple 蓝几何星标、弹簧入场动效。
- **层级与可读性**：主标题用 `--text`，说明用 `--text-secondary`，来源/元信息用 `--muted`；卡片先给一眼可读的主信息，再给从属的原文核对行。
- **自适应布局**：窄屏不是把桌面布局硬塞进小视口，而是让轨道/子项可收缩（`minmax(0, 1fr)`、`min-width: 0`）、状态与操作在紧凑宽度纵向堆叠、保留整卡可点与 `focus-visible` 轮廓。

本轮只修缺陷，不重做视觉风格：全部沿用既有 token 与组件语言，没有新增硬编码颜色或新组件风格。

## P1：390px 横向溢出回归
根因：v2.0.2 新增的 `.card-original-title { white-space: nowrap }` 让卡片主标题的最小内容宽度超过视口；移动端 `.bento-grid` / `.emp-grid` 使用 `1fr`（等价 `minmax(auto, 1fr)`）且 `.bento-card` 未设 `min-width: 0`，快照库 `.job-open` 按钮也未约束宽度，`html, body { overflow-x: clip }` 又把溢出静默裁切。
- `frontend/src/styles.css`：≤720px `.bento-grid` / `.bento-grid.dense-4` 与 ≤900px `.emp-grid` 改为 `minmax(0, 1fr)`；`.bento-card` 增加 `min-width: 0`；`.card-original-title` 增加 `max-width: 100%`（保留单行省略）。
- `frontend/src/components/boards.css`：`.job-open` 增加 `display: block; width: 100%; max-width: 100%`，就业卡片标题按钮不再撑宽卡片。
- `frontend/src/components/reading.css`：`.reading-row:not(.btn)` 增加 `grid-template-columns: minmax(0, 1fr)`，简约阅读行同样可收缩。
- `frontend/src/styles.css`：补齐文件末尾换行。

## P2：标题覆盖、去重、词典、AI 状态条、版本记录
- **标题覆盖补齐**：`Applications.tsx`、`AssistantDrawer.tsx`、`CommandPalette.tsx`、`OpportunityFireflies.tsx`（星座/时间轴/世界地图/中国地图/详情标题）统一优先 `card.headline`，与科研/就业卡片、详情、简约阅读一致。
- **详情去重与对比度**：`CardOriginal.tsx` 在关键词标题已于详情顶部显示「原题 ·」时不再于「查看原文」重复原文标题；无摘要/摘录时直接省略冗余折叠块。`.sheet-original-title` 改用 `--text-secondary`，保持从属但更清晰。
- **AI 搜索状态条**：`OpportunityBoard.tsx` 首个状态块改用 `.board-ai-search-main`；`styles.css` 中桌面保持弹性行，≤600px 纵向堆叠并允许文字换行，修复 390px 下「美国 博士 2027」等多操作状态下文字被挤成 4px 宽竖排的问题。
- **词典与兜底**（`src/opportunity_radar/card_headlines.py`）：`dark sector` → 暗区；`fpga` → FPGA；补充 `deal operations` → 交易运营、通用 `strategist` → 策略师；`_short_org` 不再把与 `location`/`platform` 相同的字符串或「城市, 州[, 国]」形态当作雇主；`re.I` 统一 `re.IGNORECASE`，清理 `tuple()` 多余包装。
- **Python 清理**（`src/opportunity_radar/card_language.py`）：`re.I` → `re.IGNORECASE`，合并 SIM102 嵌套 `if`；展示逻辑与排序输入未变。
- **测试**：`tests/test_card_headlines.py` 新增词典/通用策略师与机构兜底回归测试（共 6 项，文件内全部通过）。
- **版本与记录**：`CHANGELOG.md` 补齐 2.0.0–2.0.3（标明 2.0.x 为本地审核版未发布）；版本号统一升至 `2.0.3`（`pyproject.toml`、`__init__.py`、`frontend/package.json`、`package-lock.json`、`scripts/check_windows_exe.py`、`setup.nsi`、`check_setup.ps1`、`uv.lock`）。

## 验证
- 后端：`pytest tests` 279 passed、3 skipped、1 warning（基线 277 passed + 新增 2 项）；`test_card_headlines.py` + `test_card_presentation.py` 12 passed。
- 静态：`tsc -b` 通过；`tests/search.mjs` 40 queries, 0 failures；`tests/recommendations.mjs` 通过；`vite build` 成功（仅既有 Starlette 弃用提示与主包 >500kB 分块提示）。
- Ruff：改动文件 `card_headlines.py`、`card_language.py`、`test_card_headlines.py` 全部通过；全量 `src scripts tests` 剩余 4 条均为基线 `fd4ee7f` 已存在的未改动文件（`bundle_workspace.py` TRY004 ×2、`test_employment_board_ui.py` RUF012 ×2），与基线输出一致。
- 标题审计：632 条扩展快照 632/632 保留旧版排序输入（`present_card` 展示层），245 完整标题 / 387 关键词提炼不变；相对 v2.0.2 仅 9 条有意变化（FPGA、暗区 ×2、策略师 ×4、去处平台/地点兜底 ×2、交易运营）。稳定 524 条快照同样 524/524 有中文标题，相对 v2.0.2 6 条有意变化。
- 浏览器实测（Windows Chrome headless，1320/390）：科研、就业、简约阅读、星图时间轴、命令面板、我的申请（临时收藏后还原）、AI 搜索状态条全部通过；页面 `scrollWidth == viewport`，可见元素零越界，卡片/「原题」行/详情抽屉无横向溢出；详情与简约阅读原文不重复；390px AI 状态条主区域 312×39px（修复前为 4px 宽、233px 高竖排）。详见 `browser-check.log`。
- 视觉复核：独立多模态 visual-critic 检查 17 张 1320/390 截图，结论 PASS（0 阻断、0 界面应修）；390 全部截图宽 390px、卡片右缘约 x=377、页面背景完整可见；AI 状态条两行换行且两个操作同行；原题行约 13px `#6e6e73`、对比度约 5.1:1，详情不重复原文。保留既有小瑕疵（筛选胶囊右缘硬切、元信息分隔符悬空、时间轴底部裁切、命令面板桌面键盘提示等，均非本轮引入）；简约阅读沿用自身 `.reader` 版式（非 Apple 外壳），在本轮截图与断言中已确认无溢出且「原题」可达。
- 独立代码复核：reviewer 子 Agent 对账 21 个改动文件，初评 PASS_WITH_ISSUES；唯一 MAJOR 为 `institution == platform` 一律剔除会误伤 Anthropic、ICML 等真实雇主，已在交付前收窄为「已知招聘站或含 careers/jobs/招聘 词样的平台」并补测试（Anthropic、ICML 保留；Nature Careers、São Paulo, BR 剔除）；随后复跑 279 passed / 3 skipped、12 项标题测试、ruff 改动文件全过、两库审计 diff 仍为 9/6 条且无雇主误伤。其余 MINOR（CHANGELOG 漏列 AI 状态条、测试文件末尾换行）已补。

## 已知边界与未做项
- 未重新构建 Windows Setup.exe / NSIS 安装器 / Docker 镜像，未运行 Windows 专用安装校验脚本；仅本地源码、前端构建与 Linux 预览验证。
- 未复跑真实信源性能基准与真实付费 LLM/翻译调用；预览数据库为 v2.0.2 审核快照拷贝，仅用于界面验收。
- 2.0.3 为本地审核版本；未 `git push`、未发布 GitHub Release、未替换正式安装 `or-release17`。所有改动待用户审核后再决定是否推送/发布。
- 已知未纳入本轮：`.filter-fold` 展开后的排序/密度按钮行在 390px 仍为 `nowrap` 并被裁切（`beta3.css` 既有规则，v2.0.2 之前即存在；折叠态正常），本轮未改其结构。
