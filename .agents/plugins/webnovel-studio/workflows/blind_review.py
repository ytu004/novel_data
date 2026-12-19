"""Webnovel Studio v2 Workflow: Three-Perspective Isolated Blind Review.

Usage via run_workflow:
  ScriptPath: .agents/plugins/webnovel-studio/workflows/blind_review.py
  Args: {"volume": 1, "chapter": 1}
  Optional Args: {"mode": "canon"|"sandbox", "file_path": "草稿/实验/...", "model": "inherit"}
"""

import datetime as dt
import json
import subprocess
import sys
from pathlib import Path

root = Path(WORKSPACES[0]) if WORKSPACES else Path.cwd()
volume = int(args.get("volume", 1))
chapter = int(args.get("chapter", 1))
mode = str(args.get("mode", "canon"))
model_tier = args.get("model", "inherit")
target_rel = str(args.get("file_path") or f"正文/卷{volume:02d}/第{chapter:04d}章.md")
target_path = root / target_rel


def run_cli(*cli_args):
    proc = subprocess.run(
        [sys.executable, str(root / "tools" / "novel.py"), "--root", str(root), "--json", *cli_args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if proc.stdout.strip():
        try:
            return json.loads(proc.stdout)
        except json.JSONDecodeError:
            return {"raw_stdout": proc.stdout, "returncode": proc.returncode}
    return {"error": proc.stderr.strip(), "returncode": proc.returncode}


phase("1. 确定性门禁与量化体检")
if not target_path.is_file():
    raise FileNotFoundError(f"找不到待审计正文：{target_rel}")

gate_cmd = ["gate", "-v", str(volume), "-c", str(chapter), "--mode", mode]
if mode == "sandbox":
    gate_cmd.extend(["--file", target_rel])

gate_res = run_cli(*gate_cmd)
prose_metrics = run_cli("analyze", target_rel)
briefing = run_cli("briefing", "-v", str(volume), "-c", str(chapter))
log(f"目标文件：{target_rel} | 纯正文 {prose_metrics.get('cjk_count', 0)} 字 | 门禁通过：{gate_res.get('passed')}")

finding_schema = {
    "type": "object",
    "properties": {
        "reviewer": {"type": "string"},
        "verdict": {"type": "string", "enum": ["pass", "needs_revision", "block"]},
        "summary": {"type": "string"},
        "issues": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "severity": {"type": "string", "enum": ["P0", "P1", "P2"]},
                    "dimension": {"type": "string"},
                    "manuscript_evidence": {"type": "string"},
                    "source_evidence": {"type": "string"},
                    "explanation": {"type": "string"},
                    "minimal_fix": {"type": "string"},
                },
                "required": ["severity", "dimension", "manuscript_evidence", "explanation", "minimal_fix"],
            },
        },
        "highlights": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["reviewer", "verdict", "summary", "issues", "highlights"],
}

shared_header = (
    f"你正在对长篇中文小说《这个数值合理吗》的 `{target_rel}`（卷 {volume} 第 {chapter} 章，模式 `{mode}`）进行**完全独立上下文盲审**。\n"
    f"你没有参与该章写作，请务必客观苛刻，绝不放水，只做只读审阅，不要修改任何文件。\n"
    f"请用读取工具直接阅读 `{target_rel}` 全文，以及下方简报指向的相关事实源。\n\n"
    f"### 量化体检指标\n```json\n{json.dumps(prose_metrics, ensure_ascii=False, indent=2)}\n```\n\n"
    f"### 实时动态简报\n{briefing.get('markdown', '')[:6000]}\n"
)

review_specs = [
    (
        "考据审计员 (Continuity)",
        shared_header
        + "\n### 你的专属职责\n"
        "严格按八个硬维度审计，并对照 `AGENTS.md`、`世界观/核心规则.md`、`世界观/力量体系.md`、出场角色档案及批准章纲：\n"
        "1. 时间先后与冷却；2. 空间移动合理性；3. 身份/外貌/称谓/生死；4. **角色知识边界（严查 NPC 越界知道玩家/二周目/未获知信息）**；"
        "5. 关系与动机因果；6. 能力与数值边界（物理无敌不等于全能，熵增不可根除）；7. 伏笔种植/提醒/回收与防提前泄底；8. 社会议题是否违规变成作者说教。\n"
        "每条问题必须给出正文原句/行号证据、冲突的事实源路径、冲突原因与最小修复方案。",
    ),
    (
        "毒舌文风编辑 (Prose & Voice)",
        shared_header
        + "\n### 你的专属职责\n"
        "请读取 `创作系统/文风宪法.md` 和 `.agents/plugins/webnovel-studio/skills/webnovel-edit/references/voice-and-antipatterns.md`，从文学与连载专业编辑视角严审：\n"
        "1. **去名声线盲测**：遮住说话人名字，普雷尔、蕾娜及其他角色对白是否区分清晰、不脸谱化；\n"
        "2. **结构级 AI 味**：情绪标签代替具体动作、伪深刻升华尾句、连续排比/“不是……而是……”、对白强行科普（As You Know, Bob）、段长句长过度均匀；\n"
        "3. 视角稳定性与叙述距离是否漂移；\n"
        "4. 燃乐吐槽是否不当消解了人物真实代价。\n"
        "每条问题必须引用具体原句并给出可落地的改写方向，同时列出 2—3 处确实写得好的亮点防止精修误删。",
    ),
    (
        "连载读者体验官 (Reader Proxy)",
        shared_header
        + "\n### 你的专属职责\n"
        "忘掉繁琐的工程文档，把自己当成在手机上追更《这个数值合理吗》的资深网文读者，纯粹以阅读体验打分与挑刺：\n"
        "1. **前 300 字抓力**：开篇有没有第一时间进入异常/欲望/冲突，还是在慢吞吞铺背景？\n"
        "2. **爽点与情绪温差**：普雷尔“无敌但善良/玩家松弛感”的反差有没有立住？严肃或刀子处有没有收紧情绪？\n"
        "3. **信息密度与卡顿点**：哪几段读起来发闷、拖沓、像设定说明书？\n"
        "4. **兑现与断章钩子**：本章有没有小兑现？结尾的新问题是不是从本章选择自然长出来的，能不能勾起追下一章的欲望？",
    ),
]

phase("2. 三视角并行隔离盲审")
reviews = await parallel(
    review_specs,
    lambda item: agent(
        item[1],
        schema=finding_schema,
        role=item[0],
        type_name="research",
        model=model_tier,
    ),
)

phase("3. 汇总报告并落盘")
all_issues = []
for rev in reviews:
    for iss in rev.get("issues", []):
        entry = dict(iss)
        entry["reviewer"] = rev.get("reviewer")
        all_issues.append(entry)

order = {"P0": 0, "P1": 1, "P2": 2}
all_issues.sort(key=lambda x: order.get(x.get("severity", "P2"), 9))

p0_count = sum(1 for x in all_issues if x.get("severity") == "P0")
p1_count = sum(1 for x in all_issues if x.get("severity") == "P1")
p2_count = sum(1 for x in all_issues if x.get("severity") == "P2")

report_lines = [
    f"# 卷 {volume} 第 {chapter} 章三视角独立盲审报告",
    "",
    f"- 审计对象：`{target_rel}`（模式：`{mode}`）",
    f"- 审计时间：{dt.datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
    f"- 确定性门禁：{'PASS' if gate_res.get('passed') else 'FAIL'}（错误 {len(gate_res.get('errors', []))} / 警告 {len(gate_res.get('warnings', []))}）",
    f"- 正文指标：纯正文 {prose_metrics.get('cjk_count', 0)} 字 | {prose_metrics.get('paragraph_count', 0)} 段（均 {prose_metrics.get('avg_paragraph_cjk', 0)} 字）| 对话占比 {int(prose_metrics.get('dialogue_ratio', 0) * 100)}%",
    f"- 盲审问题汇总：**P0 × {p0_count} | P1 × {p1_count} | P2 × {p2_count}**",
    "",
    "## 一、确定性门禁发现",
    "",
]
if not gate_res.get("errors") and not gate_res.get("warnings"):
    report_lines.append("- 无确定性门禁异常。")
else:
    for err in gate_res.get("errors", []):
        report_lines.append(f"- **ERROR** `[{err.get('code')}]` {err.get('message')}")
    for warn in gate_res.get("warnings", []):
        report_lines.append(f"- **WARN** `[{warn.get('code')}]` {warn.get('message')}")

report_lines.extend(["", "## 二、三位独立盲审员结论", ""])
for rev in reviews:
    report_lines.append(f"### {rev.get('reviewer')} — `{rev.get('verdict')}`")
    report_lines.append(f"- 总评：{rev.get('summary')}")
    if rev.get("highlights"):
        report_lines.append("- 建议保留亮点：" + "；".join(rev["highlights"]))
    report_lines.append("")

report_lines.extend(["## 三、按严重度排序的修复清单", ""])
if not all_issues:
    report_lines.append("- 三位盲审员均未发现阻断或明显问题。")
else:
    for idx, iss in enumerate(all_issues, start=1):
        report_lines.append(f"### {idx}. [{iss['severity']}] {iss['dimension']}（来源：{iss['reviewer']}）")
        report_lines.append(f"- 正文证据：{iss.get('manuscript_evidence', '无')}")
        if iss.get("source_evidence"):
            report_lines.append(f"- 事实源证据：{iss['source_evidence']}")
        report_lines.append(f"- 问题说明：{iss.get('explanation', '')}")
        report_lines.append(f"- 最小修复方案：{iss.get('minimal_fix', '')}")
        report_lines.append("")

audit_dir = root / "创作系统" / "审计"
audit_dir.mkdir(parents=True, exist_ok=True)
suffix = "" if mode == "canon" else f"-{Path(target_rel).stem}"
audit_file = audit_dir / (f"卷{volume:02d}-第{chapter:04d}章.md" if mode == "canon" else f"沙盒-{Path(target_rel).stem}.md")
audit_file.write_text("\n".join(report_lines), encoding="utf-8", newline="\n")
log(f"盲审报告已落盘：{audit_file.relative_to(root).as_posix()}")

print(
    json.dumps(
        {
            "audit_report": audit_file.relative_to(root).as_posix(),
            "gate_passed": gate_res.get("passed"),
            "counts": {"P0": p0_count, "P1": p1_count, "P2": p2_count},
            "verdicts": [{r["reviewer"]: r["verdict"]} for r in reviews],
        },
        ensure_ascii=False,
        indent=2,
    )
)
