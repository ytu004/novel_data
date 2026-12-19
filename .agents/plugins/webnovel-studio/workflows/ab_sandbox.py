"""Webnovel Studio v2 Workflow: Parallel A/B Sandbox Drafting & Blind Comparison.

Generates two competing sandbox drafts in 草稿/实验/ (e.g. comparing viewpoint
or player-slang density for CNF-003) and runs an independent blind comparator.

Usage via run_workflow:
  ScriptPath: .agents/plugins/webnovel-studio/workflows/ab_sandbox.py
  Args: {
    "volume": 1,
    "chapter": 1,
    "scene_goal": "第1章开篇场景核心目标",
    "variant_a": {"label": "A-单视角限知", "instruction": "严格第三人称单视角限知，低玩家术语密度"},
    "variant_b": {"label": "B-分场双视角", "instruction": "允许明确分场切视角，中玩家术语密度"}
  }
"""

import json
import subprocess
import sys
from pathlib import Path

root = Path(WORKSPACES[0]) if WORKSPACES else Path.cwd()
volume = int(args.get("volume", 1))
chapter = int(args.get("chapter", 1))
scene_goal = str(args.get("scene_goal", "开篇场景试写"))
word_target = int(args.get("word_target", 2200))
model_tier = args.get("model", "inherit")

var_a = args.get("variant_a") or {"label": "A-single-pov", "instruction": "第三人称单视角限知，低玩家术语密度"}
var_b = args.get("variant_b") or {"label": "B-split-pov", "instruction": "第三人称分场可控双视角，中玩家术语密度"}


def run_cli(*cli_args):
    proc = subprocess.run(
        [sys.executable, str(root / "tools" / "novel.py"), "--root", str(root), "--json", *cli_args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    return json.loads(proc.stdout) if proc.stdout.strip() else {}


phase("1. 初始化双轨沙盒文件与实时简报")
briefing = run_cli("briefing", "-v", str(volume), "-c", str(chapter))
sb_a = run_cli("init-sandbox", "-v", str(volume), "-c", str(chapter), "--label", var_a["label"], "--hypothesis", var_a["instruction"])
sb_b = run_cli("init-sandbox", "-v", str(volume), "-c", str(chapter), "--label", var_b["label"], "--hypothesis", var_b["instruction"])
log(f"沙盒 A: {sb_a.get('path')} | 沙盒 B: {sb_b.get('path')}")

draft_schema = {
    "type": "object",
    "properties": {
        "label": {"type": "string"},
        "path": {"type": "string"},
        "prose": {"type": "string", "description": "完整试写正文（纯正文文本，不含 YAML frontmatter）"},
        "craft_notes": {"type": "string", "description": "简述本版本刻意强化的叙事手感与取舍"},
    },
    "required": ["label", "path", "prose", "craft_notes"],
}

phase("2. 并行独立试写 A/B 两版样章")
variants = [
    (var_a["label"], sb_a["path"], var_a["instruction"]),
    (var_b["label"], sb_b["path"], var_b["instruction"]),
]


def make_writer_prompt(label, rel_path, instruction):
    return (
        f"你是《这个数值合理吗》的实验轨写手（变体 `{label}`）。只返回试写正文，不要直接改写仓库内正式文件。\n"
        f"请先阅读 `创作系统/文风宪法.md` 及相关角色档案，确保遵守角色声线与知识边界。\n\n"
        f"### 试写目标\n- 卷 {volume} 第 {chapter} 章（约 {word_target} 中文字符）\n"
        f"- 场景核心目标：{scene_goal}\n"
        f"- 本版本专属实验约束：{instruction}\n\n"
        f"### 实时动态简报\n{briefing.get('markdown', '')[:5000]}\n\n"
        f"### 要求\n"
        f"1. 前 300 字内进入行动、异常或冲突；\n"
        f"2. 杜绝说明书腔、伪深刻总结句和模板化 AI 味；\n"
        f"3. 严格执行 `{instruction}`，让两版形成真实可对比的风格差异；\n"
        f"4. 在 finish 的 JSON 中填好 label=`{label}`, path=`{rel_path}` 与完整 prose。"
    )


drafts = await parallel(
    variants,
    lambda v: agent(
        make_writer_prompt(v[0], v[1], v[2]),
        schema=draft_schema,
        role=f"沙盒写手 ({v[0]})",
        type_name="research",
        model=model_tier,
    ),
)

# Persist both sandbox drafts safely into 草稿/实验/
metrics_map = {}
for d, v in zip(drafts, variants):
    out_file = root / v[1]
    content = (
        f"---\n"
        f"track: sandbox\n"
        f"volume: {volume}\n"
        f"chapter: {chapter}\n"
        f"variant: \"{v[0]}\"\n"
        f"hypothesis: \"{v[2]}\"\n"
        f"canon: false\n"
        f"---\n\n"
        f"# [试写沙盒 {v[0]}] 卷 {volume} 第 {chapter} 章\n\n"
        f"> 实验变量：{v[2]}\n\n"
        f"{d['prose'].strip()}\n"
    )
    out_file.write_text(content, encoding="utf-8", newline="\n")
    metrics_map[v[0]] = run_cli("analyze", v[1])
    log(f"已写入 {v[1]}（{metrics_map[v[0]].get('cjk_count', 0)} 字）")

phase("3. 独立盲评员横向对比 A/B 手感")
compare_schema = {
    "type": "object",
    "properties": {
        "recommended_variant": {"type": "string"},
        "comparison_dimensions": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "dimension": {"type": "string"},
                    "variant_a_score": {"type": "integer"},
                    "variant_b_score": {"type": "integer"},
                    "analysis": {"type": "string"},
                },
                "required": ["dimension", "variant_a_score", "variant_b_score", "analysis"],
            },
        },
        "hybrid_suggestion": {"type": "string", "description": "若融合两者优点，最值得保留的组合建议"},
    },
    "required": ["recommended_variant", "comparison_dimensions", "hybrid_suggestion"],
}

cmp_prompt = (
    f"你是《这个数值合理吗》的盲评主编。请读取刚刚落盘的两份沙盒试写稿：\n"
    f"- 变体 A（`{var_a['label']}`）：`{sb_a['path']}`（实验变量：{var_a['instruction']}）\n"
    f"- 变体 B（`{var_b['label']}`）：`{sb_b['path']}`（实验变量：{var_b['instruction']}）\n"
    f"并对照 `创作系统/文风宪法.md`，从“前300字代入感、声线辨识度、燃乐与严肃温差、视角控制与信息透明度、移动端连载阅读流畅度”五个维度给出 1-10 分打分、客观对比与定调建议。\n"
    f"量化统计参考：\n```json\n{json.dumps(metrics_map, ensure_ascii=False, indent=2)}\n```"
)

comparison = await agent(
    cmp_prompt,
    schema=compare_schema,
    role="盲评主编 (A/B Comparator)",
    type_name="research",
    model=model_tier,
)

print(
    json.dumps(
        {
            "sandbox_files": {var_a["label"]: sb_a["path"], var_b["label"]: sb_b["path"]},
            "metrics": {
                k: {
                    "cjk_count": v.get("cjk_count"),
                    "dialogue_ratio": v.get("dialogue_ratio"),
                    "avg_paragraph_cjk": v.get("avg_paragraph_cjk"),
                    "style_markers_count": len(v.get("style_markers", [])),
                }
                for k, v in metrics_map.items()
            },
            "comparison": comparison,
        },
        ensure_ascii=False,
        indent=2,
    )
)
