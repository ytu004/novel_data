---
name: webnovel-state
description: >-
  Maintain the authoritative project state, canon decisions, ledgers, recaps,
  and auto-derived indexes via atomic MCP tools and state-diff extraction
  workflows. Use for 记录裁决、解决冲突、更新台账、写后抽取状态提案、章节封版 canon 或处理 Retcon。
---

# 原子化设定与状态管理（v2）

**核心原则：禁止手改 JSON 破坏结构，所有状态写操作优先走 MCP 原子工具；禁止先改状态、后补正文。**

## 1. 事实优先级与稳定 ID

严格遵守 `AGENTS.md` 六级事实优先级。所有新实体必须使用规范前缀且不可复用：
`CHAR-*`（角色）、`LOC-*`（地点）、`FAC-*`（势力）、`ITEM-*`（物品）、`ABIL-*`（能力）、`EVT-*`（事件）、`HOOK-*`（伏笔）、`ACH-*`（成就）、`DEC-*`（裁决）、`CNF-*`（冲突）。

## 2. 裁决与冲突处理

需要作者拍板的分歧写入 `conflicts.json`（调用 `novel_upsert_state("conflicts", ...)`）。作者明确决策后，调用：
- `novel_record_decision(title, decision, reason, impact, dec_type, supersedes, resolves_conflicts)`
该工具会在同一事务内：追加 `创作系统/裁决记录.md`（不删除旧裁决）、关闭关联 `CNF-*`、更新 `story-state.json` 并自动刷新 `创作系统/索引/状态自动速查.md`。如涉及设定文档原文（如 `文风宪法.md` / `体量设计.md`），随后同步更新原始事实源并调用 `novel_validate()`。

## 3. 写后自动抽取状态提案 → 章节封版

章节通过盲审且作者明确接受后，按以下自动化流程封版（大幅减少人工填表）：

1. 运行状态抽取工作流（`run_workflow`）：
   - 脚本路径：`.agents/plugins/webnovel-studio/workflows/extract_state_diff.py`
   - `Args`：`{"volume": N, "chapter": M}`
   - 独立 Agent 会读取正文与现行台账，输出结构化的**状态变更提案**（事件摘要、角色状态/知识变更、伏笔变化、时间线事件、成就变化与纯事实回顾草案）。
2. 将抽取出的变更提案清晰呈现给作者审核确认。
3. 作者点头后，依次执行原子写入：
   - 对变更的角色/伏笔/时间线/成就条目调用 `novel_upsert_state(...)`；
   - 确认 `novel_gate(volume, chapter, mode="canon")` 通过后，调用 `novel_accept_chapter(..., human_confirmed=True)` 完成一键封版（标记 `canon: true`、落盘纯事实回顾、推进 `story-state.json` 指针、刷新自动速查索引）。
4. 最后调用 `novel_validate()` 确认全库零错误。

## 4. Retcon 纪律

修改已封版 canon 正文（`Hooks` 会弹出确认提醒）时，必须先用 `novel_record_decision` 追加新 `DEC-*` 并用 `supersedes` 关联旧决定，写明是否回改已封版章节及波及范围，再更新受影响台账与索引。
