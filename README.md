# 这个数值合理吗

这是一个面向 350—400 万字长篇连载的网文生产仓库。现有世界观、角色与十卷大纲保留为创作资产；`创作系统/`、`章纲/`、`正文/` 和项目插件负责把这些资产变成可持续生产、可审计的章节。

## 入口

- 项目总控：`创作系统/项目总控.md`
- 写作规则：`AGENTS.md`
- 文风基线：`创作系统/文风宪法.md`
- 当前状态：`创作系统/state/story-state.json`
- 已知冲突：`创作系统/state/conflicts.json`
- 项目插件：`plugins/webnovel-production/`

## 常用命令

```powershell
powershell -ExecutionPolicy Bypass -File tools/novel.ps1 status
powershell -ExecutionPolicy Bypass -File tools/novel.ps1 validate
powershell -ExecutionPolicy Bypass -File tools/novel.ps1 init-chapter -Volume 1 -Chapter 1
powershell -ExecutionPolicy Bypass -File tools/novel.ps1 context -Volume 1 -Chapter 1
powershell -ExecutionPolicy Bypass -File tools/novel.ps1 gate -Volume 1 -Chapter 1
```

`validate` 检查项目结构和台账；`gate` 是单章进入 canon 前的严格门禁。当前仍有卷 1 体量与叙事视角待裁决，因此环境可用，但第一章暂不应封版。
