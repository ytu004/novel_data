---
name: webnovel-plan
description: >-
  Plan or revise Chinese long-form webnovel volumes, arcs, scenes, and chapter
  briefs for 《这个数值合理吗》 using live MCP briefings and on-demand lore queries.
  Use when designing or updating 拆卷、拆章、章纲、剧情节拍、伏笔种植与回收窗口、成就分配、钩子或改纲。
---

# 长篇规划（v2）

把规划写成可执行、可审计的章纲合同，而不是散文化大纲。善用长上下文与 MCP 按需检索，不凭记忆猜设定。

## 1. 规划前按需装载上下文

优先调用 `webnovel-studio_engine` MCP 工具（或等价命令 `python tools/novel.py`）：

1. 调用 `novel_briefing(volume, chapter)` 获取实时轻量简报（覆盖本章的未决冲突、角色状态与知识边界、活跃伏笔、近期回顾）。
2. 如需查阅超长档案（如 `角色/普雷尔.md`）或特定设定，调用 `novel_read_section(rel_path, heading)` 或 `novel_search(query, scope)` 精准切片，不要盲目猜测设定细节。
3. 如规划卷级/阶段级结构，同时调用 `novel_query_state("achievements")` 与 `novel_query_state("numbers")`。

## 2. 规划合同构造

1. 明确本次规划层级：全书 / 卷 / 阶段 / 章 / 场。
2. 固定上位约束：本卷社会死结、人物弧线阶段、成就配额、待种植/提醒/回收伏笔、世界底层规则（熵增不可根除、物理无敌边界）。
3. 每章只设 **1 个主要叙事任务**（允许 1—2 个副任务），按 `视角人物即时欲望 → 阻力 → 不可逆选择 → 阶段兑现 → 因果衍生新问题` 推进。
4. 显式划分三类边界：
   - **必须发生**：破坏则导致上位结构崩塌的节点；
   - **自由实现**：允许写手在正文阶段寻找更鲜活表演的空间；
   - **禁止泄露**：越级能力、跨角色知识边界、过早揭底的伏笔。
5. 伏笔必须带 `plant_window`、`reminder_window`、`payoff_window` 与 `visibility`；无回收计划的一律记为 `reader promise`。
6. 若存在尚未初始化的章纲，先调用 `novel_init_chapter(volume, chapter)` 生成骨架再填充；规划状态保持 `status: planned`、`批准状态：pending`，等作者明确批准后才改 `approved`。

## 3. 冲突与裁决纪律

- 遇到覆盖本章的 `blocking` 冲突时，列出选项与后续影响请作者拍板，不得暗中替作者定案。
- 若作者在讨论中确认先用试写摸手感，请引导切换至 `webnovel-sandbox` 技能在 `草稿/实验/` 试跑，不强行卡死创作。
- 新增实体（角色/地点/势力/能力/成就/伏笔）先在章纲“状态变更提案”列出拟分配的规范 ID（`CHAR-*` / `LOC-*` / `HOOK-*` / `ACH-*`），封版前不得写进既定 canon。
