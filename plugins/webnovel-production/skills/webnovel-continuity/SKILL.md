---
name: webnovel-continuity
description: Audit Chinese long-form webnovel chapters and outlines for contradictions across canon, chronology, locations, character knowledge, relationships, abilities, quantities, achievements, promises, foreshadowing, and manuscript state. Use for 连续性检查、查吃书、查逻辑漏洞、查数值、查伏笔、批量体检、章节验收或在正文成为 canon 前执行质量门禁。
---

# 连续性审计

把“觉得不对”变成带证据、可修复、能回归验证的问题。

## 顺序

1. 运行 `tools/novel.ps1 validate`，先排除结构和台账错误。
2. 读取当前正文、批准章纲、上一章回顾、未来已锁定承诺，以及 `创作系统/state/` 全部台账。
3. 按八个维度审计：
   - 时间：日期、先后、旅程和冷却是否成立。
   - 空间：人物、物品和势力是否能同时出现在该处。
   - 身份：姓名、外貌、称谓、阵营与生死状态。
   - 知识：每个角色此刻能知道什么。
   - 关系：信任、情绪和立场变化是否有事件支撑。
   - 能力与数值：等级、消耗、距离、人数、金钱、字数和成就配额。
   - 承诺与伏笔：是否误回收、漏提醒、过期、重复种植或提前泄底。
   - 版本状态：章纲、正文、回顾和中央状态是否同步。
4. 运行 `tools/novel.ps1 gate -Volume N -Chapter N` 做确定性门禁。

## 严重度

- P0：破坏底层规则、角色生死、关键因果或导致后文不可写；禁止进入 canon。
- P1：读者大概率察觉的吃书、动机断裂、能力越界或伏笔失效；应在发布前修复。
- P2：称谓、时间措辞、轻微声线或台账遗漏；可批量修复。

每条问题必须包含：严重度、正文证据、事实源证据、为何冲突、最小修复方案、修复会影响的下游文件。不要只给“建议加强逻辑”。

## 修复与回归

- 未获“修复”授权时只报告，不改正文。
- 获得授权后优先改 draft，不为修一处而擅改已裁决 canon。
- 修复后重新运行 validate 和 gate，并复查相邻章节。
- 审计通过且作者接受正文后，调用 `$webnovel-state` 完成状态回写；审计本身不直接宣布 canon。
