"""Webnovel Studio v2 Workflow: Multi-Chapter / Volume Long-Horizon Audit.

Concurrently scans a range of chapters in a volume to detect long-range drift:
forgotten/overdue foreshadowing, repeated chapter cliffhanger structures,
character voice drift, and achievement pacing gaps.

Usage via run_workflow:
  ScriptPath: .agents/plugins/webnovel-studio/workflows/volume_audit.py
  Args: {"volume": 1, "from_chapter": 1, "to_chapter": 10}
"""

import json
import subprocess
import sys
from pathlib import Path

root = Path(WORKSPACES[0]) if WORKSPACES else Path.cwd()
volume = int(args.get("volume", 1))
from_ch = int(args.get("from_chapter", 1))
to_ch = int(args.get("to_chapter", 20))
model_tier = args.get("model", "flash")


def run_cli(*cli_args):
    proc = subprocess.run(
        [sys.executable, str(root / "tools" / "novel.py"), "--root", str(root), "--json", *cli_args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    return json.loads(proc.stdout) if proc.stdout.strip() else {}


phase("1. 扫描卷内已有章节与台账")
chapters = []
for ch in range(from_ch, to_ch + 1):
    p = root / "正文" / f"卷{volume:02d}" / f"第{ch:04d}章.md"
    if p.is_file():
        m = run_cli("analyze", p.relative_to(root).as_posix())
        if not m.get("has_placeholder") and m.get("cjk_count", 0) >= 500:
            chapters.append({"chapter": ch, "path": p.relative_to(root).as_posix(), "metrics": m})

if not chapters:
    log(f"卷 {volume} 第 {from_ch}-{to_ch} 章范围内暂无可审计的已完成正文。")
    print(json.dumps({"volume": volume, "audited_chapters": 0, "message": "暂无已完成正文可做跨章审计"}, ensure_ascii=False, indent=2))
else:
    log(f"发现 {len(chapters)} 章已完成正文，开始并行摘要提取")
    per_chap_schema = {
        "type": "object",
        "properties": {
            "chapter": {"type": "integer"},
            "conflict_structure": {"type": "string", "description": "本章核心冲突结构类型"},
            "ending_hook_type": {"type": "string", "description": "章末钩子类型与内容"},
            "payoff_delivered": {"type": "string", "description": "本章兑现了什么承诺或爽点"},
            "characters_present": {"type": "array", "items": {"type": "string"}},
            "hooks_touched": {"type": "array", "items": {"type": "string"}},
            "notable_risks": {"type": "array", "items": {"type": "string"}},
        },
        "required": ["chapter", "conflict_structure", "ending_hook_type", "payoff_delivered", "characters_present", "hooks_touched", "notable_risks"],
    }

    phase("2. 并行提取单章结构指纹")
    fingerprints = await parallel(
        chapters,
        lambda item: agent(
            f"请只读 `{item['path']}`（卷 {volume} 第 {item['chapter']} 章），提炼该章的冲突结构类型、章末钩子类型、兑现内容、出场角色、触及伏笔及潜在逻辑风险。",
            schema=per_chap_schema,
            role=f"指纹扫描 卷{volume}第{item['chapter']}章",
            type_name="research",
            model=model_tier,
        ),
    )

    phase("3. 跨章长线聚合体检")
    hooks_ledger = run_cli("query-state", "foreshadowing")
    ach_ledger = run_cli("query-state", "achievements")
    agg_schema = {
        "type": "object",
        "properties": {
            "repeated_patterns": {"type": "array", "items": {"type": "string"}, "description": "连续两章结构/钩子雷同清单"},
            "payoff_droughts": {"type": "array", "items": {"type": "string"}, "description": "超过3-5章无兑现的干涸区间"},
            "foreshadowing_gaps": {"type": "array", "items": {"type": "string"}, "description": "遗忘、逾期或未提醒的伏笔"},
            "achievement_pacing": {"type": "string"},
            "priority_actions": {"type": "array", "items": {"type": "string"}},
        },
        "required": ["repeated_patterns", "payoff_droughts", "foreshadowing_gaps", "achievement_pacing", "priority_actions"],
    }

    report = await agent(
        f"你是《这个数值合理吗》的长线总审编辑。请综合以下卷 {volume} 各章结构指纹与全局伏笔/成就台账，排查长篇连载常见暗伤：\n"
        f"1. 连续两章冲突结构或章末钩子高度雷同；\n"
        f"2. 超过 3—5 章缺少近期承诺兑现；\n"
        f"3. 伏笔逾期、只种不提、或提前泄底；\n"
        f"4. 成就推进节奏是否与卷配额脱节。\n\n"
        f"### 各章指纹\n```json\n{json.dumps(fingerprints, ensure_ascii=False, indent=2)}\n```\n\n"
        f"### 伏笔台账\n```json\n{json.dumps(hooks_ledger.get('data', {}), ensure_ascii=False, indent=2)}\n```\n\n"
        f"### 成就台账\n```json\n{json.dumps(ach_ledger.get('data', {}), ensure_ascii=False, indent=2)}\n```",
        schema=agg_schema,
        role=f"卷 {volume} 长线总审",
        type_name="research",
        model="inherit",
    )

    print(json.dumps({"volume": volume, "audited_chapters": len(chapters), "report": report}, ensure_ascii=False, indent=2))
