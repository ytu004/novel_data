#!/usr/bin/env python3
"""Webnovel Studio v2 Local MCP Server (pure Python 3.10+ stdlib, JSON-RPC 2.0 over stdio).

Exposes atomic, validated tools and read-only resources for 《这个数值合理吗》 so LLMs
query lore on demand and mutate ledgers safely without hand-editing raw JSON.
"""

from __future__ import annotations

import json
import sys
import traceback
from pathlib import Path
from typing import Any

# Resolve repository root from .agents/plugins/webnovel-studio/scripts/novel_mcp.py
SCRIPT_DIR = Path(__file__).resolve().parent
REPO_ROOT_GUESS = SCRIPT_DIR.parent.parent.parent.parent
sys.path.insert(0, str(REPO_ROOT_GUESS / "tools"))

from novel_engine import EngineError, NovelEngine  # noqa: E402

SERVER_INFO = {
    "name": "webnovel-studio-engine",
    "version": "2.0.0",
}
PROTOCOL_VERSION = "2024-11-05"

TOOLS: list[dict[str, Any]] = [
    {
        "name": "novel_status",
        "description": "获取小说项目实时仪表盘：当前阶段、卷/章进度、资产统计、未决冲突列表与成就/伏笔计数。",
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    {
        "name": "novel_validate",
        "description": "运行完整确定性校验：目录结构、JSON Schema、成就配额与体量算术、稳定 ID 唯一性、悬空文件路径引用与 canon 计数一致性。",
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    {
        "name": "novel_briefing",
        "description": "实时生成某章的轻量动态写作简报（覆盖冲突、角色知识边界、活跃伏笔、近期回顾、章纲与权威事实源路径指针），取代陈旧的大上下文包。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "volume": {"type": "integer", "minimum": 1, "description": "卷号（如 1）"},
                "chapter": {"type": "integer", "minimum": 1, "description": "章号（如 1）"},
                "write_file": {"type": "boolean", "default": False, "description": "是否同时落盘到 创作系统/上下文包/"},
            },
            "required": ["volume", "chapter"],
            "additionalProperties": False,
        },
    },
    {
        "name": "novel_search",
        "description": "在世界观、角色、大纲、章纲、正文或创作系统中按关键词毫秒级检索片段与精确行号（支持多词与 FTS5 回退）。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "搜索关键词（空格分隔多词）"},
                "scope": {
                    "type": "string",
                    "enum": ["all", "world", "characters", "outlines", "briefs", "manuscripts", "sandbox", "system"],
                    "default": "all",
                },
                "limit": {"type": "integer", "minimum": 1, "maximum": 50, "default": 20},
            },
            "required": ["query"],
            "additionalProperties": False,
        },
    },
    {
        "name": "novel_read_section",
        "description": "查看超长设定档案（如 角色/普雷尔.md）的标题目录，或按标题名/行号范围精准切片读取，避免把数万字档案整篇塞入上下文。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "rel_path": {"type": "string", "description": "相对仓库根目录的路径，如 角色/普雷尔.md"},
                "heading": {"type": "string", "description": "可选：按标题子串匹配读取该整节"},
                "start_line": {"type": "integer", "minimum": 1, "description": "可选：起始行号（1-based）"},
                "end_line": {"type": "integer", "minimum": 1, "description": "可选：结束行号（1-based）"},
            },
            "required": ["rel_path"],
            "additionalProperties": False,
        },
    },
    {
        "name": "novel_query_state",
        "description": "查询指定事实台账（story-state / conflicts / characters / foreshadowing / achievements / numbers / timeline / decisions），支持关键词过滤。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "ledger": {
                    "type": "string",
                    "enum": ["story-state", "conflicts", "characters", "foreshadowing", "achievements", "numbers", "timeline", "decisions"],
                },
                "filter_text": {"type": "string", "description": "可选过滤子串"},
            },
            "required": ["ledger"],
            "additionalProperties": False,
        },
    },
    {
        "name": "novel_init_chapter",
        "description": "按标准模板初始化指定卷/章的章纲与正文空文件（若已存在则跳过不覆盖）。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "volume": {"type": "integer", "minimum": 1},
                "chapter": {"type": "integer", "minimum": 1},
            },
            "required": ["volume", "chapter"],
            "additionalProperties": False,
        },
    },
    {
        "name": "novel_init_sandbox",
        "description": "在 草稿/实验/ 下创建非 canon 试写沙盒文件，支持零阻力测试视角、节奏与 A/B 风格对比，永不污染正式台账。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "volume": {"type": "integer", "minimum": 1},
                "chapter": {"type": "integer", "minimum": 1},
                "label": {"type": "string", "default": "exp-a", "description": "变体标签，如 v1-third-limited / v2-dual-pov"},
                "viewpoint": {"type": "string", "default": "待测试"},
                "hypothesis": {"type": "string", "default": "测试视角、节奏与声线"},
            },
            "required": ["volume", "chapter"],
            "additionalProperties": False,
        },
    },
    {
        "name": "novel_analyze_prose",
        "description": "量化体检正文或沙盒草稿：纯正文中文字数、段落长度分布、对话占比、连续短句雨、结构级 AI 味与高频套话精确行号。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "相对仓库根的正文路径，如 正文/卷01/第0001章.md"},
            },
            "required": ["path"],
            "additionalProperties": False,
        },
    },
    {
        "name": "novel_gate",
        "description": "运行单章确定性质量门禁。canon 模式严格校验冲突、章纲批准、正文状态、字数与盲审报告；sandbox 模式仅做草稿体检不阻断。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "volume": {"type": "integer", "minimum": 1},
                "chapter": {"type": "integer", "minimum": 1},
                "mode": {"type": "string", "enum": ["canon", "sandbox"], "default": "canon"},
                "file_path": {"type": "string", "description": "sandbox 模式下指定草稿路径"},
            },
            "required": ["volume", "chapter"],
            "additionalProperties": False,
        },
    },
    {
        "name": "novel_record_decision",
        "description": "原子追加一条 DEC-* 裁决到 创作系统/裁决记录.md，可选同步关闭对应的 CNF-* 冲突、更新 story-state 并自动派生速查索引。仅在作者明确拍板后调用。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "title": {"type": "string"},
                "decision": {"type": "string"},
                "reason": {"type": "string"},
                "impact": {"type": "string"},
                "dec_type": {"type": "string", "default": "设定裁决"},
                "supersedes": {"type": "string", "default": "无"},
                "resolves_conflicts": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "随本次裁决一并关闭的 CNF-* 列表",
                },
                "decision_id": {"type": "string", "description": "可选自定义 DEC-YYYYMMDD-NNN；省略则自动编号"},
            },
            "required": ["title", "decision", "reason", "impact"],
            "additionalProperties": False,
        },
    },
    {
        "name": "novel_upsert_state",
        "description": "原子新增或更新单条台账记录（characters / foreshadowing / achievements / timeline / conflicts），强制校验稳定 ID 前缀并自动同步派生索引。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "ledger": {
                    "type": "string",
                    "enum": ["characters", "foreshadowing", "achievements", "timeline", "conflicts"],
                },
                "entry": {
                    "type": "object",
                    "description": "带规范 id（如 CHAR-*/HOOK-*/ACH-*/EVT-*/CNF-*）的 JSON 对象",
                },
            },
            "required": ["ledger", "entry"],
            "additionalProperties": False,
        },
    },
    {
        "name": "novel_accept_chapter",
        "description": "章节封版原子事务：在通过 gate 且作者明确接受（human_confirmed=true）后，标记正文 canon=true、生成纯事实章节回顾、推进 story-state 指针并同步索引。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "volume": {"type": "integer", "minimum": 1},
                "chapter": {"type": "integer", "minimum": 1},
                "recap_events": {"type": "array", "items": {"type": "string"}},
                "state_changes": {
                    "type": "object",
                    "properties": {
                        "location": {"type": "string"},
                        "relationships": {"type": "string"},
                        "knowledge": {"type": "string"},
                        "resources": {"type": "string"},
                    },
                },
                "foreshadowing_notes": {
                    "type": "object",
                    "properties": {
                        "planted": {"type": "string"},
                        "reminded": {"type": "string"},
                        "resolved": {"type": "string"},
                        "reader_promise": {"type": "string"},
                    },
                },
                "next_chapter_handoff": {"type": "array", "items": {"type": "string"}},
                "human_confirmed": {"type": "boolean", "description": "必须为 true 且已获得作者明确接受"},
            },
            "required": ["volume", "chapter", "recap_events", "state_changes", "foreshadowing_notes", "next_chapter_handoff", "human_confirmed"],
            "additionalProperties": False,
        },
    },
    {
        "name": "novel_sync_indexes",
        "description": "从 创作系统/state/*.json 单一事实源重新派生 创作系统/索引/状态自动速查.md，消除人工同步漂移。",
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
]

RESOURCES: list[dict[str, Any]] = [
    {
        "uri": "novel://state/summary",
        "name": "Project Live Status Summary",
        "description": "当前项目进度、资产统计与未决冲突 JSON 快照",
        "mimeType": "application/json",
    },
    {
        "uri": "novel://rules/style",
        "name": "文风宪法",
        "description": "创作系统/文风宪法.md 全文",
        "mimeType": "text/markdown",
    },
    {
        "uri": "novel://rules/decisions",
        "name": "裁决记录",
        "description": "创作系统/裁决记录.md 全部历史与现行裁决",
        "mimeType": "text/markdown",
    },
    {
        "uri": "novel://rules/agents",
        "name": "项目规则 AGENTS.md",
        "description": "仓库根目录 AGENTS.md 规则全文",
        "mimeType": "text/markdown",
    },
]


def dispatch_tool(engine: NovelEngine, name: str, args: dict[str, Any]) -> Any:
    if name == "novel_status":
        return engine.get_status()
    if name == "novel_validate":
        return engine.validate()
    if name == "novel_briefing":
        return engine.build_briefing(
            volume=int(args["volume"]),
            chapter=int(args["chapter"]),
            write_file=bool(args.get("write_file", False)),
        )
    if name == "novel_search":
        return engine.search_lore(
            query=str(args["query"]),
            scope=str(args.get("scope", "all")),
            limit=int(args.get("limit", 20)),
        )
    if name == "novel_read_section":
        return engine.read_section(
            rel_path=str(args["rel_path"]),
            heading=args.get("heading"),
            start_line=args.get("start_line"),
            end_line=args.get("end_line"),
        )
    if name == "novel_query_state":
        return engine.query_state(
            ledger=str(args["ledger"]),
            filter_text=args.get("filter_text"),
        )
    if name == "novel_init_chapter":
        return engine.init_chapter(int(args["volume"]), int(args["chapter"]))
    if name == "novel_init_sandbox":
        return engine.init_sandbox(
            volume=int(args["volume"]),
            chapter=int(args["chapter"]),
            label=str(args.get("label", "exp-a")),
            viewpoint=str(args.get("viewpoint", "待测试")),
            hypothesis=str(args.get("hypothesis", "测试视角、节奏与声线")),
        )
    if name == "novel_analyze_prose":
        return engine.analyze_prose(str(args["path"]))
    if name == "novel_gate":
        return engine.check_gate(
            volume=int(args["volume"]),
            chapter=int(args["chapter"]),
            mode=str(args.get("mode", "canon")),
            file_path=args.get("file_path"),
        )
    if name == "novel_record_decision":
        return engine.record_decision(
            title=str(args["title"]),
            decision=str(args["decision"]),
            reason=str(args["reason"]),
            impact=str(args["impact"]),
            dec_type=str(args.get("dec_type", "设定裁决")),
            supersedes=str(args.get("supersedes", "无")),
            resolves_conflicts=args.get("resolves_conflicts"),
            decision_id=args.get("decision_id"),
        )
    if name == "novel_upsert_state":
        return engine.upsert_state_entry(str(args["ledger"]), dict(args["entry"]))
    if name == "novel_accept_chapter":
        return engine.accept_chapter_canon(
            volume=int(args["volume"]),
            chapter=int(args["chapter"]),
            recap_events=list(args.get("recap_events", [])),
            state_changes=dict(args.get("state_changes", {})),
            foreshadowing_notes=dict(args.get("foreshadowing_notes", {})),
            next_chapter_handoff=list(args.get("next_chapter_handoff", [])),
            human_confirmed=bool(args.get("human_confirmed", False)),
        )
    if name == "novel_sync_indexes":
        return engine.sync_indexes()
    raise EngineError(f"未知工具：{name}")


def dispatch_resource(engine: NovelEngine, uri: str) -> dict[str, Any]:
    if uri == "novel://state/summary":
        return {
            "uri": uri,
            "mimeType": "application/json",
            "text": json.dumps(engine.get_status(), ensure_ascii=False, indent=2),
        }
    file_map = {
        "novel://rules/style": ("创作系统/文风宪法.md", "text/markdown"),
        "novel://rules/decisions": ("创作系统/裁决记录.md", "text/markdown"),
        "novel://rules/agents": ("AGENTS.md", "text/markdown"),
    }
    if uri in file_map:
        rel, mime = file_map[uri]
        text = (engine.root / rel).read_text(encoding="utf-8-sig")
        return {"uri": uri, "mimeType": mime, "text": text}
    raise EngineError(f"未知资源 URI：{uri}")


def read_message(stdin_buf: Any) -> tuple[dict[str, Any] | None, str]:
    """Read one JSON-RPC message supporting both newline-delimited JSON and Content-Length framing."""
    while True:
        raw_line = stdin_buf.readline()
        if not raw_line:
            return None, "jsonl"
        line = raw_line.strip()
        if not line:
            continue
        if line.lower().startswith(b"content-length:"):
            length = int(line.split(b":", 1)[1].strip())
            # Consume remaining headers until blank line
            while True:
                hdr = stdin_buf.readline()
                if not hdr or hdr in (b"\r\n", b"\n"):
                    break
            body = stdin_buf.read(length)
            return json.loads(body.decode("utf-8")), "lsp"
        return json.loads(line.decode("utf-8")), "jsonl"


def write_message(stdout_buf: Any, payload: dict[str, Any], framing: str) -> None:
    encoded = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    if framing == "lsp":
        header = f"Content-Length: {len(encoded)}\r\n\r\n".encode("ascii")
        stdout_buf.write(header + encoded)
    else:
        stdout_buf.write(encoded + b"\n")
    stdout_buf.flush()


def handle_request(engine: NovelEngine, req: dict[str, Any]) -> dict[str, Any] | None:
    req_id = req.get("id")
    method = req.get("method", "")
    params = req.get("params") or {}

    # Notifications have no id and expect no reply
    if req_id is None and method.startswith("notifications/"):
        return None

    try:
        if method == "initialize":
            client_proto = params.get("protocolVersion") or PROTOCOL_VERSION
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "protocolVersion": client_proto,
                    "capabilities": {
                        "tools": {"listChanged": False},
                        "resources": {"subscribe": False, "listChanged": False},
                    },
                    "serverInfo": SERVER_INFO,
                },
            }
        if method == "ping":
            return {"jsonrpc": "2.0", "id": req_id, "result": {}}
        if method == "tools/list":
            return {"jsonrpc": "2.0", "id": req_id, "result": {"tools": TOOLS}}
        if method == "tools/call":
            tool_name = str(params.get("name", ""))
            tool_args = params.get("arguments") or {}
            try:
                data = dispatch_tool(engine, tool_name, tool_args)
                return {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "result": {
                        "content": [{"type": "text", "text": json.dumps(data, ensure_ascii=False, indent=2)}],
                        "isError": False,
                    },
                }
            except EngineError as exc:
                return {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "result": {
                        "content": [{"type": "text", "text": f"ERROR: {exc}"}],
                        "isError": True,
                    },
                }
        if method == "resources/list":
            return {"jsonrpc": "2.0", "id": req_id, "result": {"resources": RESOURCES}}
        if method == "resources/read":
            uri = str(params.get("uri", ""))
            item = dispatch_resource(engine, uri)
            return {"jsonrpc": "2.0", "id": req_id, "result": {"contents": [item]}}

        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "error": {"code": -32601, "message": f"Method not found: {method}"},
        }
    except Exception as exc:
        print(traceback.format_exc(), file=sys.stderr, flush=True)
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "error": {"code": -32603, "message": str(exc)},
        }


def main() -> int:
    root_arg = None
    if len(sys.argv) >= 3 and sys.argv[1] == "--root":
        root_arg = sys.argv[2]

    engine = NovelEngine(root_arg or REPO_ROOT_GUESS)
    stdin_buf = sys.stdin.buffer
    stdout_buf = sys.stdout.buffer

    while True:
        try:
            msg, framing = read_message(stdin_buf)
        except Exception as exc:
            print(f"[novel_mcp] read error: {exc}", file=sys.stderr, flush=True)
            break
        if msg is None:
            break
        resp = handle_request(engine, msg)
        if resp is not None:
            write_message(stdout_buf, resp, framing)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
