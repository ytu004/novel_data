#!/usr/bin/env python3
"""Webnovel Studio v2 CLI — structured tooling for 《这个数值合理吗》."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

# Ensure sibling package is importable regardless of cwd
sys.path.insert(0, str(Path(__file__).resolve().parent))
from novel_engine import EngineError, NovelEngine  # noqa: E402


def _emit(data: Any, as_json: bool) -> None:
    if as_json:
        print(json.dumps(data, ensure_ascii=False, indent=2))
        return
    if isinstance(data, str):
        print(data)
        return
    print(json.dumps(data, ensure_ascii=False, indent=2))


def _print_status(st: dict[str, Any]) -> None:
    cur = st["current"]
    cnt = st["counts"]
    cf = st["conflicts"]
    print(f"项目：{st['project'].get('working_title')}（Webnovel Studio v{st['engine_version']}）")
    print(f"阶段：{cur.get('phase')} | 当前：卷 {cur.get('volume')}，下一章 {cur.get('next_chapter')}，已封版 canon {cur.get('canon_manuscript_count')} 章")
    print(
        f"资产：{cnt['markdown_files']} 个 Markdown | {cnt['briefs']} 个章纲 | "
        f"{cnt['manuscripts']} 个正文 | {cnt['sandbox_drafts']} 个试写沙盒 | "
        f"{cnt['characters']} 角色 | {cnt['hooks_total']} 伏笔 | 成就 {cnt['achievements_designed']}/{cnt['achievements_target']}"
    )
    print(f"冲突：{cf['open_count']} 个 open，其中 {cf['blocking_count']} 个 blocking")
    for item in cf["open"]:
        print(f"  {item['id']} [{item['severity']}] {item['subject']}")


def _print_validate(res: dict[str, Any]) -> None:
    print(f"结构校验：{res['required_files']} 个必需文件，{res['required_dirs']} 个必需目录")
    for w in res["warnings"]:
        print(f"WARN  [{w['code']}] {w['message']}")
    for e in res["errors"]:
        print(f"ERROR [{e['code']}] {e['message']}")
    if res["ok"]:
        print(f"PASS  项目结构、Schema 与引用校验通过（{res['warning_count']} 个待处理警告）。")
    else:
        print(f"FAIL  发现 {res['error_count']} 个错误、{res['warning_count']} 个警告。")


def _print_gate(res: dict[str, Any]) -> None:
    for w in res["warnings"]:
        print(f"WARN  [{w['code']}] {w['message']}")
    for e in res["errors"]:
        print(f"ERROR [{e['code']}] {e['message']}")
    m = res.get("metrics")
    if m:
        print(
            f"METRIC 纯正文 {m['cjk_count']} 字 | {m['paragraph_count']} 段（均 {m['avg_paragraph_cjk']} / 最大 {m['max_paragraph_cjk']}）"
            f" | 对话占比 {int(m['dialogue_ratio'] * 100)}% | 标记 {len(m['style_markers'])} 类"
        )
    if res["passed"]:
        print(f"PASS  [{res['mode']}] 通过确定性门禁。")
    else:
        print(f"FAIL  [{res['mode']}] 未通过确定性门禁（{len(res['errors'])} 个阻断项）。")


def build_parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--json", action="store_true", dest="as_json", default=argparse.SUPPRESS, help="输出结构化 JSON")

    p = argparse.ArgumentParser(prog="novel", description="Webnovel Studio v2 CLI", parents=[common])
    p.add_argument("--root", default=None, help="仓库根目录（默认自动向上探测）")
    p.set_defaults(as_json=False)
    sub = p.add_subparsers(dest="command")

    sub.add_parser("status", parents=[common], help="查看项目进度与冲突概览")
    sub.add_parser("validate", parents=[common], help="运行完整结构、Schema 与引用完整性校验")
    sub.add_parser("sync-indexes", parents=[common], help="从 JSON 台账重新派生自动速查索引")

    for name in ("briefing", "context"):
        sp = sub.add_parser(name, parents=[common], help="生成轻量动态写作简报（兼容原 context 命令）")
        sp.add_argument("-v", "--volume", type=int, default=1)
        sp.add_argument("-c", "--chapter", type=int, default=1)
        sp.add_argument("--write", action="store_true", help="同时写入 创作系统/上下文包/")
        sp.add_argument("--out", default=None, help="自定义输出文件路径")

    sp_init = sub.add_parser("init-chapter", parents=[common], help="初始化正式章纲与正文模板")
    sp_init.add_argument("-v", "--volume", type=int, default=1)
    sp_init.add_argument("-c", "--chapter", type=int, default=1)

    sp_sb = sub.add_parser("init-sandbox", parents=[common], help="创建非 canon 试写沙盒草稿")
    sp_sb.add_argument("-v", "--volume", type=int, default=1)
    sp_sb.add_argument("-c", "--chapter", type=int, default=1)
    sp_sb.add_argument("--label", default="exp-a")
    sp_sb.add_argument("--viewpoint", default="待测试")
    sp_sb.add_argument("--hypothesis", default="测试视角、节奏与声线")

    sp_gate = sub.add_parser("gate", parents=[common], help="运行单章确定性门禁")
    sp_gate.add_argument("-v", "--volume", type=int, default=1)
    sp_gate.add_argument("-c", "--chapter", type=int, default=1)
    sp_gate.add_argument("--mode", choices=["canon", "sandbox"], default="canon")
    sp_gate.add_argument("--file", default=None, help="sandbox 模式下指定草稿路径")

    sp_ana = sub.add_parser("analyze", parents=[common], help="量化分析正文节奏、字数、对话占比与 AI 套话")
    sp_ana.add_argument("file", help="正文文件路径（相对仓库根或绝对路径）")

    sp_search = sub.add_parser("search", parents=[common], help="全库按需检索设定、角色、伏笔与正文")
    sp_search.add_argument("query", help="关键词（支持空格分词）")
    sp_search.add_argument("--scope", choices=["all", "world", "characters", "outlines", "briefs", "manuscripts", "sandbox", "system"], default="all")
    sp_search.add_argument("--limit", type=int, default=20)

    sp_sec = sub.add_parser("section", parents=[common], help="查看大设定文件目录或按标题/行号精准切片读取")
    sp_sec.add_argument("file", help="相对仓库根的路径")
    sp_sec.add_argument("--heading", default=None)
    sp_sec.add_argument("--start", type=int, default=None)
    sp_sec.add_argument("--end", type=int, default=None)

    sp_state = sub.add_parser("query-state", parents=[common], help="读取或过滤指定状态台账")
    sp_state.add_argument("ledger", choices=["story-state", "conflicts", "characters", "foreshadowing", "achievements", "numbers", "timeline", "decisions"])
    sp_state.add_argument("--filter", dest="filter_text", default=None)

    sp_dec = sub.add_parser("decision", parents=[common], help="原子追加一条 DEC-* 裁决并同步台账")
    sp_dec.add_argument("--title", required=True)
    sp_dec.add_argument("--decision", required=True)
    sp_dec.add_argument("--reason", required=True)
    sp_dec.add_argument("--impact", required=True)
    sp_dec.add_argument("--type", dest="dec_type", default="设定裁决")
    sp_dec.add_argument("--supersedes", default="无")
    sp_dec.add_argument("--resolves", nargs="*", default=None, help="同时关闭的 CNF-* ID 列表")
    sp_dec.add_argument("--id", dest="decision_id", default=None)

    return p


def main(argv: list[str] | None = None) -> int:
    # Force UTF-8 stdout on Windows PowerShell / cmd
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")

    parser = build_parser()
    args = parser.parse_args(argv)
    cmd = args.command or "status"

    try:
        eng = NovelEngine(args.root)
        if cmd == "status":
            res = eng.get_status()
            if args.as_json:
                _emit(res, True)
            else:
                _print_status(res)
            return 0

        if cmd == "validate":
            res = eng.validate()
            if args.as_json:
                _emit(res, True)
            else:
                _print_validate(res)
            return 0 if res["ok"] else 1

        if cmd == "sync-indexes":
            res = eng.sync_indexes()
            _emit(res, args.as_json)
            return 0

        if cmd in ("briefing", "context"):
            should_write = args.write or cmd == "context" or bool(args.out)
            res = eng.build_briefing(args.volume, args.chapter, write_file=should_write, out_path=args.out)
            if args.as_json:
                _emit(res, True)
            elif should_write:
                print(f"CREATED {res['saved_to']} ({res['size_chars']} chars)")
                if res["blocking_conflicts"]:
                    print(f"WARN    覆盖本章的 blocking 冲突：{', '.join(res['blocking_conflicts'])}")
            else:
                print(res["markdown"])
            return 0

        if cmd == "init-chapter":
            res = eng.init_chapter(args.volume, args.chapter)
            _emit(res, args.as_json)
            return 0

        if cmd == "init-sandbox":
            res = eng.init_sandbox(args.volume, args.chapter, label=args.label, hypothesis=args.hypothesis, viewpoint=args.viewpoint)
            _emit(res, args.as_json)
            return 0

        if cmd == "gate":
            res = eng.check_gate(args.volume, args.chapter, mode=args.mode, file_path=args.file)
            if args.as_json:
                _emit(res, True)
            else:
                _print_gate(res)
            return 0 if res["passed"] else 1

        if cmd == "analyze":
            res = eng.analyze_prose(args.file)
            _emit(res, args.as_json)
            return 0

        if cmd == "search":
            res = eng.search_lore(args.query, scope=args.scope, limit=args.limit)
            _emit(res, args.as_json)
            return 0

        if cmd == "section":
            res = eng.read_section(args.file, heading=args.heading, start_line=args.start, end_line=args.end)
            _emit(res, args.as_json)
            return 0

        if cmd == "query-state":
            res = eng.query_state(args.ledger, filter_text=args.filter_text)
            _emit(res, args.as_json)
            return 0

        if cmd == "decision":
            res = eng.record_decision(
                title=args.title,
                decision=args.decision,
                reason=args.reason,
                impact=args.impact,
                dec_type=args.dec_type,
                supersedes=args.supersedes,
                resolves_conflicts=args.resolves,
                decision_id=args.decision_id,
            )
            _emit(res, args.as_json)
            return 0

        parser.print_help()
        return 0
    except EngineError as exc:
        if args.as_json:
            print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False))
        else:
            print(f"ERROR {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
