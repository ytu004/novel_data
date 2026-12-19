---
name: webnovel-edit
description: >-
  Edit Chinese webnovel prose with minimal factual drift to sharpen narrative
  pacing, strengthen character voices, and eliminate structural AI-writing
  patterns. Use for 精修、润色、降 AI 味、对白打磨、节奏调整或删说明腔。
---

# 深度网文精修（v2）

编辑文字与节奏，不偷偷改写剧情事实。连续性 P0 问题未解决前，先走 `webnovel-continuity`。

## 1. 精修前准备

1. 调用 `novel_analyze_prose(path)` 获取量化坐标：纯正文中文字数、平均段长、超长段清单、对话占比、连续短句雨位置、AI 套话精确行号。
2. 阅读 `创作系统/文风宪法.md` 以及按需参考卡 [声线锚点与结构级 AI 味清单](./references/voice-and-antipatterns.md)。
3. 如有 `创作系统/审计/卷NN-第NNNN章.md`，吸收其中“毒舌文风编辑”与“读者体验官”的 P1/P2 建议。

## 2. 两遍精准编辑

### 第一遍：叙事与结构精修
1. 压缩开场预热，确保前 300 字进入动作、目标或异常。
2. 拆解超过 200 字的“设定说明砖块段”，把信息分散藏进动作反馈与对话博弈。
3. 消灭“作者旁白总结中心思想”——删掉结尾拔高句、哲理感悟句、制度评论文，让后果本身说话。
4. 检查燃乐与严肃的温差转换：笑点不消解代价，高潮靠因果密度和不可逆选择提速，不靠感叹号与短句雨硬凑。

### 第二遍：声线与语言精修
1. **去名盲测**：遮住对话归属名，逐句检查普雷尔、蕾娜及其他角色是否仍能一眼分辨。
2. 精准清理 `novel_analyze_prose` 标出的套话与机械排比（区分有意节奏重复与无意 AI 复读）。
3. 保留人类写作的粗粝感、句长起伏和角色说半截话的自然停顿，避免把每个句子都打磨成均匀工整的“译制腔/播音腔”。

## 3. 红线与复检

- 不得改动事件先后、人物知识边界、硬数值、伏笔含义与能力结果；若发现必须改事实才能通顺之处，标注 P1 反馈给作者。
- 精修完成后再次运行 `novel_analyze_prose(path)`，向作者附上极简改稿 diff 摘要：改了哪些结构问题、保留了哪些刻意粗粝处、指标前后对比。
