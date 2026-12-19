---
name: webnovel-draft
description: >-
  Draft or rewrite formal Chinese webnovel chapters from an approved chapter
  brief using live briefings and on-demand lore retrieval, preserving voice,
  knowledge boundaries, pacing, and hard constraints. Use for 正式写正文、按批准章纲扩写、续写正式章节或重写正文草稿。
---

# 正式章节写作（v2）

只依据经作者批准的章纲写正式正文；试写探索请使用 `webnovel-sandbox` 技能。

## 1. 写前检查

1. 调用 `novel_briefing(volume, chapter)` 获取实时简报，确认不存在覆盖本章且未解决的 `blocking` 冲突。
2. 检查 `章纲/卷NN/第NNNN章.md`：YAML `status` 必须为 `approved` 且 `批准状态` 非 `pending`（若尚未批准，提醒作者先审章纲，或改走 `webnovel-sandbox` 试写轨）。
3. 通读 `创作系统/文风宪法.md`，并对本章出场角色的原始档案调用 `novel_read_section` 核实外貌、习惯、能力边界与当前知识上限。

## 2. 写作执行准则

- **开场即行动**：前 300 字内直接切入视角人物正在做的事、眼前异常或即时阻力，杜绝大段世界观说明书开篇。
- **场景状态推进**：每个场景必须切实改变至少一项状态（信息、关系、位置、资源、承诺或风险）。
- **知识边界铁律**：角色只能依据自己亲历、听闻或合理推断的信息说话与行动。绝不让 NPC 莫名看懂玩家视角或二周目信息。
- **爽点与温差**：物理无敌与“善意的无敌”是底色，但真正推动社会死结的是人物选择与制度反馈；燃乐吐槽不能替角色消解真实代价。
- **声线区分**：普雷尔松弛务实、观察机制后给判断、少用口头禅；蕾娜直接义气、以“谁干活/谁拿走/谁担责”理解抽象制度、不靠每句堆“俺”。
- **字数与节奏**：目标约 4000 中文字符（允许为场景完整自然浮动）；长解释拆进动作与对话间隙；章末完成“小兑现 + 因果长出的新问题”。

## 3. 写后交接

1. 将正文写入 `正文/卷NN/第NNNN章.md`（保持 `status: draft`、`canon: false`）。
2. 调用 `novel_analyze_prose(path)` 自查字数、段落分布、对话占比与高危套话。
3. **不要在当前同一上下文里自我宣判通过**：向作者展示稿件概要，并建议立刻通过 `webnovel-continuity` 运行**三视角隔离并行盲审工作流**。
