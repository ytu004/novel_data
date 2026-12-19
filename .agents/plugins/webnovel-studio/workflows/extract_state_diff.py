"""Webnovel Studio v2 Workflow: Post-Draft State Diff Extractor.

Reads a completed chapter draft and all current state ledgers in an isolated
context, returning a structured proposal ready for human approval and atomic
application via MCP (novel_upsert_state / novel_accept_chapter).

Usage via run_workflow:
  ScriptPath: .agents/plugins/webnovel-studio/workflows/extract_state_diff.py
  Args: {"volume": 1, "chapter": 1}
"""

import json
import subprocess
import sys
from pathlib import Path

root = Path(WORKSPACES[0]) if WORKSPACES else Path.cwd()
volume = int(args.get("volume", 1))
chapter = int(args.get("chapter", 1))
model_tier = args.get("model", "inherit")
draft_rel = str(args.get("file_path") or f"正文/卷{volume:02d}/第{chapter:04d}章.md")


def run_cli(*cli_args):
    proc = subprocess.run(
        [sys.executable, str(root / "tools" / "novel.py"), "--root", str(root), "--json", *cli_args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    return json.loads(proc.stdout) if proc.stdout.strip() else {}


phase("1. 收集当前状态台账基线")
chars = run_cli("query-state", "characters")
hooks = run_cli("query-state", "foreshadowing")
achievements = run_cli("query-state", "achievements")
timeline = run_cli("query-state", "timeline")
log(f"准备从 {draft_rel} 抽取与现有台账的增量状态差异")

diff_schema = {
    "type": "object",
    "properties": {
        "recap_events": {
            "type": "array",
            "items": {"type": "string"},
            "description": "纯事实事件列表（不做文学评价，按先后顺序）",
        },
        "state_changes_summary": {
            "type": "object",
            "properties": {
                "location": {"type": "string"},
                "relationships": {"type": "string"},
                "knowledge": {"type": "string"},
                "resources": {"type": "string"},
            },
            "required": ["location", "relationships", "knowledge", "resources"],
        },
        "foreshadowing_notes": {
            "type": "object",
            "properties": {
                "planted": {"type": "string"},
                "reminded": {"type": "string"},
                "resolved": {"type": "string"},
                "reader_promise": {"type": "string"},
            },
            "required": ["planted", "reminded", "resolved", "reader_promise"],
        },
        "next_chapter_handoff": {"type": "array", "items": {"type": "string"}},
        "character_upserts": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "id": {"type": "string"},
                    "name": {"type": "string"},
                    "life_status": {"type": "string"},
                    "location": {"type": "string"},
                    "knowledge_boundary": {"type": "string"},
                    "reason": {"type": "string"},
                },
                "required": ["id", "name", "reason"],
            },
        },
        "hook_upserts": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "id": {"type": "string"},
                    "status": {"type": "string"},
                    "summary": {"type": "string"},
                    "plant_window": {"type": "string"},
                    "payoff_window": {"type": "string"},
                    "reason": {"type": "string"},
                },
                "required": ["id", "status", "reason"],
            },
        },
        "timeline_events_to_add": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "id": {"type": "string"},
                    "volume": {"type": "integer"},
                    "chapter": {"type": "integer"},
                    "summary": {"type": "string"},
                },
                "required": ["id", "volume", "chapter", "summary"],
            },
        },
        "unregistered_entities_flagged": {
            "type": "array",
            "items": {"type": "string"},
            "description": "正文中新出现但尚未分配稳定 ID 的人物/地点/能力/物品",
        },
    },
    "required": [
        "recap_events",
        "state_changes_summary",
        "foreshadowing_notes",
        "next_chapter_handoff",
        "character_upserts",
        "hook_upserts",
        "timeline_events_to_add",
        "unregistered_entities_flagged",
    ],
}

phase("2. 独立状态抽取员解析正文增量")
prompt = (
    f"你是《这个数值合理吗》的状态台账抽取员（只读，不修改文件）。\n"
    f"请完整阅读 `{draft_rel}`，对照以下现有台账，仅基于本章**已经明确发生**的事实抽取状态变更提案：\n\n"
    f"### 现有角色台账\n```json\n{json.dumps(chars.get('data', {}), ensure_ascii=False, indent=2)}\n```\n\n"
    f"### 现有伏笔台账\n```json\n{json.dumps(hooks.get('data', {}), ensure_ascii=False, indent=2)}\n```\n\n"
    f"### 现有时间线\n```json\n{json.dumps(timeline.get('data', {}), ensure_ascii=False, indent=2)}\n```\n\n"
    f"### 现有成就台账\n```json\n{json.dumps(achievements.get('data', {}), ensure_ascii=False, indent=2)}\n```\n\n"
    "要求：\n"
    "1. 只记录本章切实发生的变化，绝不把大纲计划当成既定事实；\n"
    "2. 角色知识边界更新必须精确区分“亲历/听闻/推断”；\n"
    "3. 新时间线事件用 `EVT-V01C0001-01` 风格稳定 ID；\n"
    "4. 如正文临时出现了未登记的新能力/新势力/重要新人物，务必放进 `unregistered_entities_flagged` 提醒作者审核。"
)

proposal = await agent(
    prompt,
    schema=diff_schema,
    role="状态增量抽取员 (State Extractor)",
    type_name="research",
    model=model_tier,
)

log("状态变更提案抽取完成，待作者确认后调用 MCP 原子落盘。")
print(json.dumps(proposal, ensure_ascii=False, indent=2))
