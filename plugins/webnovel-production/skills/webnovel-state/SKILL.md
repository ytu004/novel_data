---
name: webnovel-state
description: Maintain the project-wide source of truth for a Chinese long-form webnovel, including canon decisions, character state, timeline, locations, abilities, quantities, achievements, foreshadowing, chapter status, summaries, and conflict resolution. Use when adding or changing settings, accepting a chapter as canon, updating ledgers, resolving contradictions, recording retcons, or preparing reliable context for future writing.
---

# 设定与状态管理

把每次设定变更当成一次小型数据库迁移：先提案，再裁决，再同步，再验证。

## 事实优先级

按 `AGENTS.md` 定义的优先级处理冲突。计划不覆盖已发表事实，讨论笔记不覆盖明确裁决。不能判断时新增 `CNF-*`，不得选择更方便写的版本冒充 canon。

## 稳定 ID

使用以下前缀：角色 `CHAR-*`、地点 `LOC-*`、势力 `FAC-*`、物品 `ITEM-*`、能力 `ABIL-*`、事件 `EVT-*`、伏笔 `HOOK-*`、成就 `ACH-*`、裁决 `DEC-*`、冲突 `CNF-*`。ID 一旦引用不得复用或改义。

## 变更事务

1. 写清旧事实、新事实、原因、首个生效章节和受影响文件。
2. 搜索所有旧事实引用，区分“历史状态”与“过时表述”。
3. 需要作者选择时，将选项写入 `conflicts.json`；作者决定后先追加 `创作系统/裁决记录.md`。
4. 同一事务内更新原始设定文档、对应 JSON 台账和速查索引。不要只修其中一份。
5. 运行 `tools/novel.ps1 validate`。若是章节封版，再运行对应 `gate`。

## 章节封版

仅在“批准章纲 → 正文完成 → 连续性审计通过 → 作者接受”全部满足后：

1. 将正文状态从 draft 改为 canon。
2. 写章节回顾，内容只含已发生事实，不做文学评价。
3. 更新角色位置、情绪、知识、关系和资源。
4. 更新事件、成就、伏笔的 planted/reminded/resolved 状态。
5. 更新 `story-state.json` 的最后 canon 章节和下一章指针。
6. 再次验证，确保正文文件和状态指针一致。

## Retcon

不删除旧裁决。追加新 `DEC-*`，明确 supersedes 关系与生效范围；已发布章节是否回改必须单独记录。保证未来上下文只能得到一个当前有效答案。
