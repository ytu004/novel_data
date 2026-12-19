#!/usr/bin/env python3
"""Antigravity Lifecycle Hooks handler for Webnovel Studio v2.

Strictly adheres to Antigravity protojson camelCase contracts:
- SessionStart: injects a concise one-line live project dashboard.
- PreToolUse (write_file|edit_file): protects canon manuscripts, prevents deleting
  historical DEC-* decisions, and blocks invalid JSON writes to state/*.json.
- PostToolUse (write_file|edit_file): NEVER overwrites tool output (always returns {});
  silently runs fast diagnostics on edited state/manuscript files and queues a one-shot
  notice in artifactDirectoryPath/scratch/ for the next PreInvocation.
- PreInvocation: consumes and deletes any queued notice once (strictly idempotent).
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPT_DIR.parent.parent.parent.parent
sys.path.insert(0, str(REPO_ROOT / "tools"))

from novel_engine.core import NovelEngine, parse_frontmatter, read_text  # noqa: E402


def _read_stdin_json() -> dict[str, Any]:
    raw = sys.stdin.buffer.read().decode("utf-8", errors="replace").strip()
    if not raw:
        return {}
    try:
        data = json.loads(raw)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _emit(payload: dict[str, Any]) -> None:
    sys.stdout.buffer.write((json.dumps(payload, ensure_ascii=False) + "\n").encode("utf-8"))
    sys.stdout.buffer.flush()


def _notice_file(payload: dict[str, Any]) -> Path | None:
    art_dir = payload.get("artifactDirectoryPath")
    conv_id = payload.get("conversationId") or "default"
    if not art_dir:
        return None
    safe_id = re.sub(r"[^A-Za-z0-9_-]", "_", str(conv_id))[:48]
    return Path(art_dir) / "scratch" / f".novel_hook_notice_{safe_id}.json"


def _normalize_target_path(tool_args: dict[str, Any]) -> Path | None:
    raw = tool_args.get("Path") or tool_args.get("path") or ""
    if not raw:
        return None
    try:
        return Path(raw).resolve()
    except Exception:
        return None


def _is_under(target: Path, folder: Path) -> bool:
    try:
        target.relative_to(folder.resolve())
        return True
    except ValueError:
        return False


def handle_session_start(payload: dict[str, Any]) -> dict[str, Any]:
    try:
        eng = NovelEngine(REPO_ROOT)
        st = eng.get_status()
        cur = st["current"]
        cf = st["conflicts"]
        blocking_ids = [c["id"] for c in cf["open"] if c["severity"] == "blocking"]
        blocking_str = ", ".join(blocking_ids) if blocking_ids else "无"
        msg = (
            f"[Webnovel Studio v2] 当前阶段 `{cur.get('phase')}` | 卷 {cur.get('volume')} "
            f"下一章第 {cur.get('next_chapter')} 章（canon {cur.get('canon_manuscript_count')} 章）| "
            f"未决 blocking 冲突：{blocking_str}。"
            f"请优先使用 `webnovel-studio_engine` MCP 工具查设定与变更台账；试写定调可走 `草稿/实验/` 沙盒轨。"
        )
        return {"injectSteps": [{"systemMessage": {"systemMessage": msg}}]}
    except Exception:
        return {}


def handle_pre_tool(payload: dict[str, Any]) -> dict[str, Any]:
    tc = payload.get("toolCall") or {}
    name = str(tc.get("name", ""))
    args = tc.get("args") or {}
    target = _normalize_target_path(args)
    if target is None or not _is_under(target, REPO_ROOT):
        return {"decision": "allow"}

    # 1. Block malformed JSON written directly to 创作系统/state/*.json
    state_dir = REPO_ROOT / "创作系统" / "state"
    if _is_under(target, state_dir) and target.suffix.lower() == ".json":
        if name == "write_file" and isinstance(args.get("Content"), str):
            try:
                parsed = json.loads(args["Content"])
                if not isinstance(parsed, dict) or "schema_version" not in parsed:
                    return {
                        "decision": "deny",
                        "reason": "状态台账必须是包含 schema_version 的 JSON 对象；建议优先调用 MCP 工具 novel_upsert_state / novel_record_decision。",
                    }
            except json.JSONDecodeError as exc:
                return {
                    "decision": "deny",
                    "reason": f"拦截到非法 JSON 写入 {target.name}（第 {exc.lineno} 行：{exc.msg}），已阻止破坏台账。",
                }

    # 2. Prevent deleting historical DEC-* headings in 创作系统/裁决记录.md
    dec_file = (REPO_ROOT / "创作系统" / "裁决记录.md").resolve()
    if target == dec_file and dec_file.is_file():
        old_ids = set(re.findall(r"(?m)^##\s+(DEC-[0-9-]+)", read_text(dec_file)))
        if name == "write_file" and not args.get("Append"):
            new_text = str(args.get("Content", ""))
            new_ids = set(re.findall(r"(?m)^##\s+(DEC-[0-9-]+)", new_text))
            missing = sorted(old_ids - new_ids)
            if missing:
                return {
                    "decision": "deny",
                    "reason": f"裁决记录只追加不删除历史（检测到拟删除 {', '.join(missing)}）；请新增 DEC-* 并使用 supersedes 指向旧项。",
                }
        elif name == "edit_file":
            edits = args.get("Edits") or [{"Target": args.get("Target", ""), "Replacement": args.get("Replacement", "")}]
            for ed in edits:
                t_ids = set(re.findall(r"##\s+(DEC-[0-9-]+)", str(ed.get("Target", ""))))
                r_ids = set(re.findall(r"##\s+(DEC-[0-9-]+)", str(ed.get("Replacement", ""))))
                removed = sorted(t_ids - r_ids)
                if removed:
                    return {
                        "decision": "deny",
                        "reason": f"禁止删除或篡改历史裁决 {', '.join(removed)}；请追加新 DEC-* 裁决记录。",
                    }

    # 3. Ask confirmation before editing an already sealed canon manuscript
    manuscript_dir = REPO_ROOT / "正文"
    if _is_under(target, manuscript_dir) and target.is_file():
        try:
            meta, _ = parse_frontmatter(read_text(target))
            if meta.get("canon") is True or meta.get("status") == "canon":
                return {
                    "decision": "ask",
                    "reason": f"{target.name} 已封版为 canon 正文，直接修改属于 Retcon，请确认是否继续并同步记录 DEC-* 裁决。",
                }
        except Exception:
            pass

    return {"decision": "allow"}


def handle_post_tool(payload: dict[str, Any]) -> dict[str, Any]:
    if payload.get("error"):
        return {}
    tc = payload.get("toolCall") or {}
    args = tc.get("args") or {}
    target = _normalize_target_path(args)
    nf = _notice_file(payload)
    if target is None or nf is None or not _is_under(target, REPO_ROOT):
        return {}

    notice_lines: list[str] = []
    try:
        eng = NovelEngine(REPO_ROOT)
        # Case A: Edited a state JSON -> run fast project validation
        if _is_under(target, REPO_ROOT / "创作系统" / "state") and target.suffix.lower() == ".json":
            val = eng.validate()
            if not val["ok"]:
                errs = "; ".join(e["message"] for e in val["errors"][:4])
                notice_lines.append(f"[Hooks 自动校验] 刚修改 {target.name} 后发现 {val['error_count']} 个台账错误：{errs}")

        # Case B: Edited a manuscript or sandbox draft -> run fast prose telemetry
        elif (_is_under(target, REPO_ROOT / "正文") or _is_under(target, REPO_ROOT / "草稿")) and target.suffix.lower() == ".md":
            m = eng.analyze_prose(target)
            if not m["has_placeholder"] and m["cjk_count"] >= 300:
                high_markers = [x for x in m["style_markers"] if x["severity"] == "high"]
                parts = [
                    f"纯正文 {m['cjk_count']} 字",
                    f"对话占比 {int(m['dialogue_ratio'] * 100)}%",
                    f"均段 {m['avg_paragraph_cjk']} 字",
                ]
                if high_markers:
                    hm_str = ", ".join(f"{x['pattern']}×{x['count']}(L{x['lines'][0]})" for x in high_markers[:4])
                    parts.append(f"高危套话：{hm_str}")
                if m["short_sentence_bursts"]:
                    parts.append(f"短句雨 {len(m['short_sentence_bursts'])} 处")
                notice_lines.append(f"[Hooks 正文快报] {eng.rel(target)}：{' | '.join(parts)}")
    except Exception:
        return {}

    if notice_lines:
        try:
            nf.parent.mkdir(parents=True, exist_ok=True)
            nf.write_text(json.dumps({"notices": notice_lines}, ensure_ascii=False), encoding="utf-8")
        except Exception:
            pass
    # Always return {} so PostToolUse never overwrites the actual tool result
    return {}


def handle_pre_invocation(payload: dict[str, Any]) -> dict[str, Any]:
    nf = _notice_file(payload)
    if nf is None or not nf.is_file():
        return {}
    try:
        data = json.loads(nf.read_text(encoding="utf-8"))
        nf.unlink(missing_ok=True)
        notices = data.get("notices") or []
        if not notices:
            return {}
        return {
            "injectSteps": [
                {
                    "systemMessage": {
                        "systemMessage": "\n".join(str(x) for x in notices),
                    }
                }
            ]
        }
    except Exception:
        return {}


def main() -> int:
    event = sys.argv[1] if len(sys.argv) > 1 else ""
    payload = _read_stdin_json()
    if event == "session-start":
        _emit(handle_session_start(payload))
    elif event == "pre-tool":
        _emit(handle_pre_tool(payload))
    elif event == "post-tool":
        _emit(handle_post_tool(payload))
    elif event == "pre-invocation":
        _emit(handle_pre_invocation(payload))
    else:
        _emit({})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
