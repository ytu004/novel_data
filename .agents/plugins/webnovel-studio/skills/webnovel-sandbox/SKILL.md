---
name: webnovel-sandbox
description: >-
  Run low-friction experimental drafting and parallel A/B style/viewpoint
  comparisons in 草稿/实验/ without being blocked by canon gates or polluting
  ledgers. Use for 试写、开篇测试、视角对比、文风摸底、A/B 双版本试写或未裁决前先写一段看看手感。
---

# 双轨试写与 A/B 风格实验（v2）

当设定或叙事视角尚未完全裁决（如 `CNF-003`），或作者想在拍板前先看“写出来什么味道”时，启动本沙盒轨。沙盒草稿物理隔离在 `草稿/实验/`，**永不污染正式正文与状态台账**。

## 1. 单版本快速试写

1. 调用 `novel_init_sandbox(volume, chapter, label, viewpoint, hypothesis)` 创建实验文件（如 `草稿/实验/卷01-第0001章-v1-limited.md`）。
2. 调用 `novel_briefing(volume, chapter)` 与相关角色设定切片（注意沙盒不因 `blocking` 冲突停工，只把冲突当成当前实验的自变量）。
3. 写出 1500—4000 字试写样章，调用 `novel_gate(volume, chapter, mode="sandbox", file_path=...)` 获取量化节奏与文风体检数据。

## 2. A/B 并行对照实验（推荐用于关键定调）

当作者在两种视角、两种开场或两种玩家术语密度之间犹豫时，直接用 `run_workflow` 运行并行试写对比脚本：

- 脚本路径：`.agents/plugins/webnovel-studio/workflows/ab_sandbox.py`
- 传入参数 `Args`：
  ```json
  {
    "volume": 1,
    "chapter": 1,
    "scene_goal": "简述本段试写要完成的核心场景与事件",
    "variant_a": {"label": "A-单视角限知", "instruction": "严格单第三人称限知，低玩家术语密度"},
    "variant_b": {"label": "B-分场双视角", "instruction": "允许明确分场切视角，中玩家术语密度"}
  }
  ```
- 工作流会并行生成 A/B 两版试写文件并拉起独立盲评员对比优劣，输出客观比较矩阵供作者直接拍板。

## 3. 从沙盒晋升到正式轨

作者选定手感与规则后：
1. 调用 `webnovel-state` 将确认的视角/风格规则记入 `DEC-*` 裁决并更新 `创作系统/文风宪法.md`；
2. 再通过 `webnovel-plan` 锁定正式章纲，将采用段落整合或重写进 `正文/卷NN/第NNNN章.md`。禁止把沙盒文件直接改名当 canon。
