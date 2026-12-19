---
name: webnovel-continuity
description: >-
  Audit Chinese long-form webnovel chapters or whole volumes using isolated
  multi-agent parallel blind review workflows plus deterministic MCP gate
  checks. Use for 连续性审计、三视角盲审、查吃书、查知识边界、查数值与伏笔、整卷体检或封版前门禁验收。
---

# 隔离多视角连续性审计（v2）

**核心原则：写手不能在同一个上下文里自己审自己。** 审计必须由没有写作记忆的独立 Agent + 确定性引擎门禁共同完成，并把所有问题变成带行号证据与最小修复方案的清单。

## 1. 单章三视角隔离并行盲审（标准流程）

优先调用 `run_workflow` 执行内置盲审编排脚本：

- 脚本路径：`.agents/plugins/webnovel-studio/workflows/blind_review.py`
- `Args` 示例：`{"volume": 1, "chapter": 1}`（如需审计沙盒草稿，可加 `"file_path": "草稿/实验/..."`, `"mode": "sandbox"`）

该工作流自动完成：
1. 调用 Python 核心引擎做确定性体检（`validate`、`gate`、`analyze_prose`、`briefing`）；
2. 并行拉起 3 个**上下文完全隔离**的独立评审员，按严格 JSON Schema 输出带行号证据的评审结果：
   - **考据审计员（Continuity Auditor）**：核查时间、空间、身份、角色知识边界、关系因果、能力与数值上限、伏笔/成就一致性；
   - **毒舌文风编辑（Prose & Voice Critic）**：核查 `文风宪法.md` 贴合度、角色去名声线辨识度、结构级 AI 味与说教腔；
   - **连载读者体验官（Reader Proxy）**：检验前 300 字抓力、燃乐/严肃温差、爽点兑现度与章末追读钩子；
3. 自动合并去重为 P0 / P1 / P2 行动清单，并将审计报告落盘到 `创作系统/审计/卷NN-第NNNN章.md`。

## 2. 跨章 / 整卷长线批量体检

每完成 10—30 章或整卷收尾前，调用 `run_workflow` 运行：
- 脚本路径：`.agents/plugins/webnovel-studio/workflows/volume_audit.py`
- `Args` 示例：`{"volume": 1, "from_chapter": 1, "to_chapter": 20}`
用于并发排查伏笔逾期、连续两章冲突结构雷同、成就进度漂移与跨章人物状态断层。

## 3. 严重度分级与修复纪律

- **P0（阻断封版）**：违背底层规则（如抹除熵增）、角色生死/时间空间硬悖论、严重越界知识剧透、导致后文不可写。
- **P1（发布前必修）**：动机断裂、能力越级、伏笔错植/漏提醒、角色 OOC、明显破坏阅读代入的 AI 套话。
- **P2（可择机润色）**：称谓微差、局部节奏微调、轻微台账补录。

纪律：
- 未获作者“执行修复”明确授权前只出报告，不擅自改正文；
- 优先修复 draft，严禁为迁就新草稿静默修改已封版 canon；
- P0/P1 修复完成后，把正文 frontmatter 更新为 `status: audited`，并重新运行 `novel_gate(volume, chapter)` 验证通过。
