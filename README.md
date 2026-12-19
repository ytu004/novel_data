# 这个数值合理吗

这是一个面向 350—400 万字长篇连载的网文生产仓库，已升级至 **Webnovel Studio v2（Antigravity 原生架构）**。现有世界观、角色与十卷大纲保留为创作资产；`创作系统/`、`tools/` 与 `.agents/plugins/webnovel-studio/` 共同组成可审计、低摩擦、多 Agent 协作的长篇生产系统。

## 入口

- 项目规则：`AGENTS.md`
- 项目总控：`创作系统/项目总控.md`
- 文风基线：`创作系统/文风宪法.md`
- 裁决记录：`创作系统/裁决记录.md`
- 当前状态：`创作系统/state/story-state.json`（自动速查见 `创作系统/索引/状态自动速查.md`）
- 已知冲突：`创作系统/state/conflicts.json`
- 原生插件：`.agents/plugins/webnovel-studio/`（含 6 项技能、本地 MCP Server、Hooks 护栏与 4 个并行编排工作流）

## 常用命令（Python CLI / 兼容 PowerShell 入口）

```powershell
# 查看项目仪表盘与未决冲突
python tools/novel.py status

# 全库结构、Schema、配额与悬空引用校验
python tools/novel.py validate

# 生成实时轻量写作简报（不复制大设定原文）
python tools/novel.py briefing -v 1 -c 1

# 在全库检索设定/伏笔，或按目录切片读取超长档案
python tools/novel.py search "骑士五德"
python tools/novel.py section 角色/普雷尔.md

# 初始化正式章节 / 创建零阻断试写沙盒
python tools/novel.py init-chapter -v 1 -c 1
python tools/novel.py init-sandbox -v 1 -c 1 --label A-single-pov

# 量化正文体检 / 运行封版门禁 / 自动刷新派生索引
python tools/novel.py analyze 正文/卷01/第0001章.md
python tools/novel.py gate -v 1 -c 1
python tools/novel.py sync-indexes
```

原 `tools/novel.ps1` 保留为兼容入口，自动转发至 `tools/novel.py`。在 Antigravity 会话中，Agent 会优先通过本地 MCP 工具（`webnovel-studio_engine`）与 `run_workflow` 并行编排工作流协同作业。
