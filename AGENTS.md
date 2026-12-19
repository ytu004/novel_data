# 《这个数值合理吗》项目规则

## 项目性质

这是长篇中文网络小说生产仓库，不是单章文档集合。默认目标是约 350—400 万字、10 卷、81 个成就的长期连载；任何局部创作都必须服从跨卷连续性、伏笔回收、数值边界和稳定文风。

默认使用简体中文沟通和写作，文件统一为 UTF-8，路径与专名沿用仓库现有中文写法。

## 事实优先级

出现冲突时按以下顺序判断当前有效事实：

1. `创作系统/裁决记录.md` 中未被后续裁决取代的明确决定。
2. 已接受为 canon 的正文与 `创作系统/state/` 中同步完成的章节后状态。
3. `世界观/`、`角色/` 中的正式设定档案。
4. 标为 approved 的全书、卷、阶段和章节规划；层级越高只约束目标，越低只约束实现。
5. draft/sandbox 正文与未批准章纲。
6. 讨论笔记、备选方案、参考原型和带“待设计/建议/可能”的内容。

低优先级文件不得静默覆盖高优先级事实。无法裁决时在 `创作系统/state/conflicts.json` 新增 `CNF-*`，清楚写出选项、影响范围和阻断章节。

## 原生插件能力（Webnovel Studio v2）

本项目已全面升级至 Antigravity 原生项目插件 `.agents/plugins/webnovel-studio/`：

- **六个职责技能**（自动按需披露）：
  - `webnovel-plan`：全书、卷、阶段、章纲、钩子、伏笔和成就安排。
  - `webnovel-draft`：从批准章纲与实时简报写正式章节正文。
  - `webnovel-sandbox`：在 `草稿/实验/` 运行零阻断试写与 A/B 风格/视角对照实验。
  - `webnovel-continuity`：驱动隔离多视角盲审工作流与确定性门禁审计。
  - `webnovel-edit`：量化体检后在不改事实前提下做叙事节奏、角色声线与结构级降 AI 味精修。
  - `webnovel-state`：通过原子工具记录裁决、抽取状态提案、封版章节与处理 Retcon。
- **本地 MCP 引擎（`webnovel-studio_engine`）与 CLI（`tools/novel.py`）**：
  - 查设定与台账优先调用 `novel_briefing`、`novel_search`、`novel_read_section`、`novel_query_state`，不再盲目把数万字设定整篇塞入上下文。
  - 变更裁决与 JSON 台账优先调用 `novel_record_decision`、`novel_upsert_state`、`novel_accept_chapter`，避免手改 JSON 导致结构或索引漂移。
- **多 Agent 编排工作流（`workflows/`）**：
  - 写手不得在同一个上下文里自审放水；正式章节审计通过 `run_workflow` 运行 `blind_review.py`（考据审计员 + 毒舌文风编辑 + 连载读者体验官并行盲审）。
  - 封版前通过 `extract_state_diff.py` 自动抽取增量状态变更提案，由作者审核确认后一键入账。
- **生命周期 Hooks 护栏（`hooks.json`）**：
  - 自动守护已封版 `canon` 正文、拦截删除历史 `DEC-*` 裁决、阻断非法 JSON 写入，并在修改状态/正文后静默提供轻量校验与字数套话快报。

## 双轨章节生产流水线

### 轨 A：探索试写轨（Sandbox，零阻断）
- 存放于 `草稿/实验/`，标记 `track: sandbox`、`canon: false`。
- 允许在未决冲突锁定前测试视角、声线、开篇抓力或运行 `ab_sandbox.py` 并行 A/B 对比；绝不回写任何正式台账，也不能直接改名冒充 canon。

### 轨 B：正式连载轨（Canon，严格门禁）
章节状态只能单向前进：

`idea → planned → approved → draft → audited → accepted → canon`

标准顺序：

1. 用 `webnovel-plan` 产出章纲（`章纲/卷NN/第NNNN章.md`），由作者批准。
2. 调用 `novel_briefing`（或 `python tools/novel.py briefing -v N -c M`）获取实时动态简报，并按需切片读取相关原始档案。
3. 用 `webnovel-draft` 写入 `正文/卷NN/第NNNN章.md`（`status: draft`）。
4. 用 `webnovel-continuity` 运行三视角隔离并行盲审工作流 `blind_review.py`，修复 P0/P1。
5. 用 `webnovel-edit` 结合 `novel_analyze_prose` 做最小事实改动的声线与结构精修。
6. 再次运行 `novel_gate`（或 `python tools/novel.py gate -v N -c M`）确认通过门禁。
7. 作者明确接受后，用 `webnovel-state` 运行 `extract_state_diff.py` 抽取状态增量提案，经作者确认后通过 `novel_accept_chapter` 原子封版为 canon 并自动派生速查索引。

禁止跳过章纲批准直接把试写文本写成 canon。禁止先改状态、后补正文。

## 写作硬约束

- 世界底层熵增不能被任何既有力量根除；普雷尔的无敌主要是数值/物理层面。
- 角色只能依据亲历、获知或可合理推断的信息行动。
- 新能力、新种族、新组织、新硬数值必须进入状态提案；不能为解决当前场景临时出现。
- 伏笔必须有种植、提醒和回收窗口。没有回收计划的悬念标为 reader promise，不冒充伏笔。
- 社会和历史议题通过人物利益、制度反馈和具体代价呈现，避免作者旁白替读者下结论；群体内部必须存在差异。
- 现有设定含“原型参考”时，提炼功能与气质，不复制受版权保护作品的独特表达、台词或桥段。

## 改动纪律

- 未被要求修订时，保留现有世界观、角色和大纲原文；诊断与修复分开。
- canon 变更必须通过原子工具同时更新裁决、对应 JSON 台账与自动派生索引，并同步原始事实源。
- 不删除旧裁决；用新 `DEC-*` 的 `supersedes` 关系保留历史。
- 每次结构或状态改动后运行 `novel_validate`（或 `python tools/novel.py validate`）。
- 正文文件使用 `正文/卷NN/第NNNN章.md`，章纲使用 `章纲/卷NN/第NNNN章.md`，试写实验稿使用 `草稿/实验/`。
