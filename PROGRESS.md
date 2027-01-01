# Opportunity Radar · v2.0.1 卡片专项修复

**2027-01-01：用户反馈 v2.0.0 中文卡片翻译生硬、展示不够直观，授权专项修复，要求保留原检索引擎与推荐算法。当前本地验收完成，等待用户审核；不推送、不发布、不覆盖稳定版安装器。**

## 当前版本与验收入口

- 工作区 `D:/Opportunity Rader/OR-windows`，分支 `fix/v2.0.1-card-presentation`。本地检查点 `card-201-review`。原 v2.0.0 检查点 `discovery-200-review`/6039129 保留；旧 v1.11.0 为 `semantic-111-review`/e0a97bb。
- 最新修复版科研：http://127.0.0.1:18187/?mode=research ；就业：http://127.0.0.1:18187/?mode=jobs 。简约版：http://127.0.0.1:18187/?mode=jobs&view=reading 。旧版 18188、18189 服务未停止。不要在同一数据库上并行启动两套进程。
- 审核目录 `D:/Opportunity Rader/OR-review/v2.0.1`。含源码审核 ZIP、校验文件、PROGRESS.md、632 条对比结果、测试日志、浏览器 1320/390 像素截图。数据库和模型只在本地隔离预览目录，不进入 Git/源码 ZIP。
- 预览基于原 v2.0.0 632 条公开信源评测快照 `prefill.bak`，未复制日常用户数据库或私密笔记；自动同步与 autopilot 已关闭，未使用真实密钥。重启先确认端口空闲，在项目根目录内执行（仅影响当前窗口）：

```powershell
$env:LOCALAPPDATA = (Resolve-Path '../OR-review/v2.0.1').Path
$env:OPPORTUNITY_RADAR_SEMANTIC_DIR = (Resolve-Path '../OR-review/v1.11.0/model').Path
$env:OPPORTUNITY_RADAR_TRANSLATION_DIR = (Resolve-Path '../OR-review/v2.0.0/translator').Path
.venv\Scripts\python.exe -m opportunity_radar.windows_native --port 18187
```

## 专项修复

1. 新建展示层 `card.title`、`card.intro`、`card.title_kind`、`card.intro_kind`，前端科研、就业、详情、简约阅读使用这些字段。原有 `zh_title`、`zh_oneliner`、原字段、索引、语义向量和推荐输入保持不变，避免阅读展示影响排序。兼容旧 API 的可选字段。
2. 已存在的 LLM 中文标题/摘要优先。现有「分析原文」和增量提炼入口仍可按已配置的模型使用，不新增自动付费调用。未配置模型时优先用专业术语对照、不改变原始事实的本机机译；可疑译文（遗漏数字、专业关键术语错误、部分中英混杂）回退原文，并标明机译/原文来源。原文不被覆盖，没有声称全文翻译或人工审核。
3. 修正例：ELT Deputy Programme Scientist → ELT 项目副科学家；Geometry and Quantum Fields → 几何与量子场；Postdoc in high-energy particle and nuclear physics → 高能粒子与核物理 · 博士后。ESO 项目 A/B 保留项目编号、原始无薪信息和日期。
4. 摘要优先现有中文内容或有依据的具体职责/科研内容，避免重复拼接机构/地区/工作方式。仅采集到企业宣传介绍的记录明确提示岗位职责及资格需查看原文；不会捏造岗位内容。对不可靠的机器摘要保留原始英文摘录，不把能显示汉字当作质量达标。
5. 恢复 v1.11.0 卡片的信息层级：标题、机构/地区、资助/薪资及期限、摘要、操作；详情先关键信息再原文折叠，保留旧版原始事实/字段，切换科研、就业、简约阅读不割裂。原文标题可在详情中核对，标题悬浮保留原文。

## 验收

- 632 条同一公开快照的原 `zh_title`、`zh_oneliner` 与 v2.0.0 已保存快照 **632/632 一致**。Git diff 核对 search_engine.py、search_rules.json、semantic.py、recommendations.ts、smartSearch.ts、searchPolicy.ts、Discovery.tsx 与 6039129 完全一致。本次没有重新宣称全网检索准确率或复跑 56/16 组全部真实信源基准；上一版指标见旧 PROGRESS.md。
- 新展示标题：262 条术语对照、275 条本机机译、95 条保留原文。摘要：153 条本机机译、39 条来源摘要、324 条原文摘要、103 条明确提示详情需核实、13 条无可靠摘要。630 条展示摘要与旧版不同。统计反映展示方式，不等于翻译全部正确；英语原文兜底是有意保留，尤其在专业名词或详情缺失时。
- Windows 最终 276 项通过；Linux 273 项通过、3 项 Windows 专用跳过。现有 Starlette 弃用提示。前端 40 组查询全部通过、推荐检查通过、TypeScript/Vite 生产构建通过，主包 835.59 kB 仍有 Vite 分块提示。
- Chrome 1320/390 像素，科研「对撞机中的顶夸克」与就业「想做配音方面的工作」实际搜索和卡片（就业切到卡片布局）、详情、先事实后原文、展开原文全通过。截图及 browser-check.log 已存。18187 健康接口返回 2.0.1。真实手机、付费 LLM、真实推送、Windows 新安装器、Docker 镜像重新构建未本轮验证；Linux 源码回归通过，未修改 Docker 配置。
- 以 `cards-audit.log`、`card-comparison.json`、`audit_cards.py`、`browser-check.py`、`windows-final.log`、`linux-final.log`、`frontend-*.log` 为验收证据。实际审查优先人工判断专业翻译准确、摘要能否区分不同机会、字段是否准确，不能单凭中文数量验收。

## 回退和下一步

保留 v2.0.0 原源码检查点与评测资料。若回退，使用 `git worktree add --detach ../OR-200-review discovery-200-review` 在独立目录恢复代码，数据另行备份；旧源码不自动回滚数据库。正式发行前再独立完成 EXE、Docker 镜像验收及签名评估。用户未确认前不进入后续阶段、不推 GitHub。

**本阶段已停止开发，等待用户验收。**
