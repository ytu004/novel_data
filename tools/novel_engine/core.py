"""Core logic for Webnovel Studio v2 (Python 3.10+ stdlib only).

Design principles:
- File-first & Git-friendly: Markdown + JSON remain the sole source of truth.
- Zero third-party dependencies: runs everywhere with Python 3.10+ stdlib.
- Deterministic verification first: schema, dangling references, IDs, budgets, prose metrics.
- Atomic state mutations + auto-derived summary blocks to prevent ledger drift.
- Dual-track workflow: zero-friction Sandbox drafts alongside strict Canon pipeline.
"""

from __future__ import annotations

import datetime as dt
import json
import os
import re
import sqlite3
from dataclasses import dataclass
from pathlib import Path
from typing import Any


class EngineError(RuntimeError):
    """Structured operational error raised by the novel engine."""


REQUIRED_FILES = (
    "AGENTS.md",
    "创作系统/项目总控.md",
    "创作系统/裁决记录.md",
    "创作系统/文风宪法.md",
    "创作系统/state/story-state.json",
    "创作系统/state/conflicts.json",
    "创作系统/state/characters.json",
    "创作系统/state/numbers.json",
    "创作系统/state/achievements.json",
    "创作系统/state/foreshadowing.json",
    "创作系统/state/timeline.json",
    "创作系统/模板/章纲模板.md",
    "创作系统/模板/正文模板.md",
    "创作系统/模板/章节回顾模板.md",
    ".agents/plugins/webnovel-studio/plugin.json",
)

REQUIRED_DIRS = (
    "世界观",
    "角色",
    "大纲",
    "章纲",
    "正文",
    "创作系统/索引",
    "创作系统/state",
)

STABLE_ID_PREFIXES = {
    "CHAR": "角色",
    "LOC": "地点",
    "FAC": "势力",
    "ITEM": "物品",
    "ABIL": "能力",
    "EVT": "事件",
    "HOOK": "伏笔",
    "ACH": "成就",
    "DEC": "裁决",
    "CNF": "冲突",
}

STATUS_ORDER = (
    "idea",
    "planned",
    "approved",
    "draft",
    "audited",
    "accepted",
    "canon",
)

AI_CLICHE_PATTERNS: tuple[tuple[str, str, str], ...] = (
    ("综上所述", "论文总结腔", "high"),
    ("值得注意的是", "论文过渡腔", "high"),
    ("命运的齿轮", "高频网文AI套话", "high"),
    ("空气仿佛凝固", "高频情绪模板", "high"),
    ("仿佛时间静止", "高频情绪模板", "high"),
    ("嘴角勾起一抹", "高频微表情模板", "high"),
    ("这一刻他明白了", "直白意义拔高", "high"),
    ("似乎在诉说", "空泛拟人抒情", "medium"),
    ("眼底闪过一丝", "高频微表情模板", "medium"),
    ("复杂难明", "抽象情绪标签", "medium"),
    ("不禁", "弱化动词副词", "low"),
)

STRUCTURAL_PATTERNS: tuple[tuple[str, str, str], ...] = (
    (r"不是[^。！？\n]{1,30}而是[^。！？\n]{1,30}[。！？][^。\n]{0,30}不是[^。！？\n]{1,30}而是", "连续“不是……而是……”句式", "medium"),
    (r"(?:首先|其次|再次|最后)[，,：:]", "分点论述连接词进入正文", "high"),
    (r"[！!]{2,}", "连续感叹号堆叠情绪", "medium"),
)


def find_repo_root(start: str | Path | None = None) -> Path:
    """Walk upward from start (or cwd) to locate the novel repository root."""
    candidates: list[Path] = []
    if start is not None:
        candidates.append(Path(start).resolve())
    candidates.append(Path.cwd().resolve())
    candidates.append(Path(__file__).resolve().parent.parent.parent)

    for base in candidates:
        cur = base if base.is_dir() else base.parent
        for parent in (cur, *cur.parents):
            if (parent / "AGENTS.md").is_file() and (parent / "创作系统" / "state").is_dir():
                return parent
    raise EngineError("未能定位小说仓库根目录（未找到 AGENTS.md 与 创作系统/state）。")


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8-sig")


def write_text_atomic(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(content, encoding="utf-8", newline="\n")
    os.replace(tmp, path)


def read_json(path: Path) -> dict[str, Any]:
    try:
        data = json.loads(read_text(path))
    except Exception as exc:
        raise EngineError(f"JSON 解析失败：{path} — {exc}") from exc
    if not isinstance(data, dict):
        raise EngineError(f"JSON 根节点必须是对象：{path}")
    return data


def write_json_atomic(path: Path, data: dict[str, Any]) -> None:
    text = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
    write_text_atomic(path, text)


def parse_frontmatter(text: str) -> tuple[dict[str, Any], str]:
    """Parse simple flat YAML frontmatter without external dependencies."""
    normalized = text.replace("\r\n", "\n")
    if not normalized.startswith("---\n"):
        return {}, normalized
    end_idx = normalized.find("\n---\n", 4)
    if end_idx == -1:
        if normalized.endswith("\n---"):
            end_idx = len(normalized) - 4
            body = ""
        else:
            return {}, normalized
    else:
        body = normalized[end_idx + 5 :]

    raw_yaml = normalized[4:end_idx]
    meta: dict[str, Any] = {}
    for line in raw_yaml.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or ":" not in stripped:
            continue
        key, val = stripped.split(":", 1)
        key = key.strip()
        val = val.strip()
        if (val.startswith('"') and val.endswith('"')) or (val.startswith("'") and val.endswith("'")):
            val_parsed: Any = val[1:-1]
        elif val.lower() == "true":
            val_parsed = True
        elif val.lower() == "false":
            val_parsed = False
        elif val.lower() in ("null", "~"):
            val_parsed = None
        elif re.fullmatch(r"-?\d+", val):
            val_parsed = int(val)
        elif val.startswith("[") and val.endswith("]"):
            inner = val[1:-1].strip()
            if not inner:
                val_parsed = []
            else:
                val_parsed = [item.strip().strip('"').strip("'") for item in inner.split(",")]
        else:
            val_parsed = val
        meta[key] = val_parsed
    return meta, body


def update_frontmatter_fields(text: str, updates: dict[str, Any]) -> str:
    """Update top-level YAML frontmatter keys in place while preserving body."""
    normalized = text.replace("\r\n", "\n")
    if not normalized.startswith("---\n"):
        lines = ["---"]
        for k, v in updates.items():
            lines.append(f"{k}: {_format_yaml_scalar(v)}")
        lines.append("---")
        return "\n".join(lines) + "\n\n" + normalized

    end_idx = normalized.find("\n---\n", 4)
    if end_idx == -1:
        raise EngineError("Frontmatter 缺少闭合标记 `---`。")
    header_lines = normalized[4:end_idx].splitlines()
    body = normalized[end_idx + 5 :]
    seen: set[str] = set()
    new_lines: list[str] = []
    for line in header_lines:
        m = re.match(r"^([A-Za-z0-9_-]+)\s*:\s*(.*)$", line)
        if m and m.group(1) in updates:
            key = m.group(1)
            new_lines.append(f"{key}: {_format_yaml_scalar(updates[key])}")
            seen.add(key)
        else:
            new_lines.append(line)
    for k, v in updates.items():
        if k not in seen:
            new_lines.append(f"{k}: {_format_yaml_scalar(v)}")
    return "---\n" + "\n".join(new_lines) + "\n---\n" + body


def _format_yaml_scalar(value: Any) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if value is None:
        return "null"
    if isinstance(value, (int, float)):
        return str(value)
    if isinstance(value, list):
        rendered = ", ".join(_format_yaml_scalar(v) for v in value)
        return f"[{rendered}]"
    s = str(value)
    if any(ch in s for ch in (":", "#", '"', "'", "\n", "[", "]")) or not s:
        escaped = s.replace('"', '\\"')
        return f'"{escaped}"'
    return f'"{s}"'


def strip_source_line_ref(source_ref: str) -> str:
    """Convert '大纲/卷1细纲.md:41' -> '大纲/卷1细纲.md'."""
    ref = source_ref.strip()
    m = re.match(r"^(.+?):\d+(?:-\d+)?$", ref)
    return m.group(1) if m else ref


def conflict_applies(conflict: dict[str, Any], volume: int, chapter: int) -> bool:
    scope = conflict.get("scope")
    if not isinstance(scope, dict):
        return True
    if "volume" in scope and scope["volume"] is not None:
        if int(scope["volume"]) != volume:
            return False
    if "from_chapter" in scope and scope["from_chapter"] is not None:
        if chapter < int(scope["from_chapter"]):
            return False
    if "to_chapter" in scope and scope["to_chapter"] is not None:
        if chapter > int(scope["to_chapter"]):
            return False
    return True


def count_cjk(text: str) -> int:
    return len(re.findall(r"[\u4e00-\u9fff]", text))


def today_str() -> str:
    return dt.date.today().isoformat()


@dataclass
class Finding:
    level: str  # "error" | "warning" | "info"
    code: str
    message: str
    path: str | None = None

    def to_dict(self) -> dict[str, Any]:
        out = {"level": self.level, "code": self.code, "message": self.message}
        if self.path:
            out["path"] = self.path
        return out


class NovelEngine:
    """Main service facade for CLI, MCP server, and Hooks."""

    def __init__(self, root: str | Path | None = None) -> None:
        self.root = find_repo_root(root)
        self.state_dir = self.root / "创作系统" / "state"

    def rel(self, path: Path) -> str:
        try:
            return path.resolve().relative_to(self.root).as_posix()
        except ValueError:
            return path.as_posix()

    def state_path(self, name: str) -> Path:
        if not name.endswith(".json"):
            name = f"{name}.json"
        return self.state_dir / name

    def load_state(self, name: str) -> dict[str, Any]:
        return read_json(self.state_path(name))

    def save_state(self, name: str, data: dict[str, Any]) -> Path:
        path = self.state_path(name)
        write_json_atomic(path, data)
        return path

    def brief_path(self, volume: int, chapter: int) -> Path:
        return self.root / "章纲" / f"卷{volume:02d}" / f"第{chapter:04d}章.md"

    def draft_path(self, volume: int, chapter: int) -> Path:
        return self.root / "正文" / f"卷{volume:02d}" / f"第{chapter:04d}章.md"

    def recap_path(self, volume: int, chapter: int) -> Path:
        return self.root / "创作系统" / "回顾" / f"卷{volume:02d}" / f"第{chapter:04d}章.md"

    def audit_path(self, volume: int, chapter: int) -> Path:
        return self.root / "创作系统" / "审计" / f"卷{volume:02d}-第{chapter:04d}章.md"

    def sandbox_path(self, volume: int, chapter: int, label: str = "exp") -> Path:
        safe_label = re.sub(r"[^0-9A-Za-z\u4e00-\u9fff_-]+", "-", label).strip("-") or "exp"
        return self.root / "草稿" / "实验" / f"卷{volume:02d}-第{chapter:04d}章-{safe_label}.md"

    # ------------------------------------------------------------------
    # Status & Validation
    # ------------------------------------------------------------------

    def get_status(self) -> dict[str, Any]:
        story = self.load_state("story-state")
        conflicts_doc = self.load_state("conflicts")
        achievements_doc = self.load_state("achievements")
        hooks_doc = self.load_state("foreshadowing")
        chars_doc = self.load_state("characters")

        md_files = list(self.root.rglob("*.md"))
        brief_files = list((self.root / "章纲").rglob("*.md")) if (self.root / "章纲").exists() else []
        manuscript_files = list((self.root / "正文").rglob("*.md")) if (self.root / "正文").exists() else []
        sandbox_files = list((self.root / "草稿").rglob("*.md")) if (self.root / "草稿").exists() else []

        open_conflicts = [c for c in conflicts_doc.get("conflicts", []) if c.get("status") == "open"]
        blocking = [c for c in open_conflicts if c.get("severity") == "blocking"]

        hooks = hooks_doc.get("hooks", [])
        hook_counts: dict[str, int] = {}
        for h in hooks:
            st = str(h.get("status", "unknown"))
            hook_counts[st] = hook_counts.get(st, 0) + 1

        return {
            "engine_version": "2.0.0",
            "root": self.root.as_posix(),
            "project": story.get("project", {}),
            "current": story.get("current", {}),
            "counts": {
                "markdown_files": len(md_files),
                "briefs": len(brief_files),
                "manuscripts": len(manuscript_files),
                "sandbox_drafts": len(sandbox_files),
                "characters": len(chars_doc.get("characters", [])),
                "hooks_total": len(hooks),
                "hooks_by_status": hook_counts,
                "achievements_designed": len(achievements_doc.get("entries", [])),
                "achievements_target": achievements_doc.get("total_target", 81),
            },
            "conflicts": {
                "open_count": len(open_conflicts),
                "blocking_count": len(blocking),
                "open": [
                    {
                        "id": c.get("id"),
                        "severity": c.get("severity"),
                        "subject": c.get("subject"),
                        "scope": c.get("scope"),
                    }
                    for c in open_conflicts
                ],
            },
            "updated_at": story.get("updated_at"),
            "updated_by_decision": story.get("updated_by_decision"),
        }

    def validate(self) -> dict[str, Any]:
        findings: list[Finding] = []

        for rel_file in REQUIRED_FILES:
            if not (self.root / rel_file).is_file():
                findings.append(Finding("error", "MISSING_FILE", f"缺少必需文件：{rel_file}", rel_file))
        for rel_dir in REQUIRED_DIRS:
            if not (self.root / rel_dir).is_dir():
                findings.append(Finding("error", "MISSING_DIR", f"缺少必需目录：{rel_dir}", rel_dir))

        loaded_states: dict[str, dict[str, Any]] = {}
        if self.state_dir.is_dir():
            for path in sorted(self.state_dir.glob("*.json")):
                try:
                    data = read_json(path)
                except EngineError as exc:
                    findings.append(Finding("error", "INVALID_JSON", str(exc), self.rel(path)))
                    continue
                if "schema_version" not in data:
                    findings.append(Finding("error", "MISSING_SCHEMA_VERSION", f"缺少 schema_version：{self.rel(path)}", self.rel(path)))
                loaded_states[path.stem] = data

        # Achievement quota integrity
        achievements = loaded_states.get("achievements")
        if achievements:
            quota_sum = sum(int(item.get("quota", 0)) for item in achievements.get("allocation", []))
            target = int(achievements.get("total_target", 0))
            if quota_sum != target:
                findings.append(
                    Finding(
                        "error",
                        "ACHIEVEMENT_QUOTA_MISMATCH",
                        f"成就配额合计为 {quota_sum}，与 total_target={target} 不符。",
                        "创作系统/state/achievements.json",
                    )
                )

        # Numbers budget baseline integrity
        numbers = loaded_states.get("numbers")
        if numbers:
            vols = numbers.get("volume_budget_baseline", [])
            if len(vols) != 10:
                findings.append(Finding("error", "VOLUME_COUNT_INVALID", f"体量基线必须包含 10 卷，当前 {len(vols)} 卷。", "创作系统/state/numbers.json"))
            word_sum = sum(int(v.get("words_wan", 0)) for v in vols)
            chap_sum = sum(int(v.get("chapters", 0)) for v in vols)
            total = numbers.get("baseline_total", {})
            if word_sum != int(total.get("words_wan", -1)):
                findings.append(Finding("error", "WORD_BUDGET_MISMATCH", f"各卷字数合计 {word_sum} 万与 baseline_total={total.get('words_wan')} 不符。", "创作系统/state/numbers.json"))
            if chap_sum != int(total.get("chapters", -1)):
                findings.append(Finding("error", "CHAPTER_BUDGET_MISMATCH", f"各卷章节合计 {chap_sum} 与 baseline_total={total.get('chapters')} 不符。", "创作系统/state/numbers.json"))

        # Conflict & story-state cross-check
        story = loaded_states.get("story-state")
        conflicts = loaded_states.get("conflicts")
        if conflicts:
            seen_ids: set[str] = set()
            for item in conflicts.get("conflicts", []):
                cid = str(item.get("id", ""))
                if not cid:
                    findings.append(Finding("error", "MISSING_ID", "conflicts.json 中存在无 ID 冲突条目。", "创作系统/state/conflicts.json"))
                elif cid in seen_ids:
                    findings.append(Finding("error", "DUPLICATE_ID", f"重复冲突 ID：{cid}", "创作系统/state/conflicts.json"))
                seen_ids.add(cid)
                if item.get("status") == "open":
                    findings.append(
                        Finding(
                            "warning",
                            "OPEN_CONFLICT",
                            f"{cid} [{item.get('severity')}] 仍未裁决：{item.get('subject')}",
                            "创作系统/state/conflicts.json",
                        )
                    )

        if story and conflicts:
            open_blocking = {
                c.get("id")
                for c in conflicts.get("conflicts", [])
                if c.get("status") == "open" and c.get("severity") == "blocking"
            }
            registered = set(story.get("open_blocking_conflicts", []))
            for stale_id in sorted(registered - open_blocking):
                findings.append(
                    Finding(
                        "error",
                        "STALE_BLOCKING_REF",
                        f"story-state.json 引用了不存在或已非 open/blocking 的冲突：{stale_id}",
                        "创作系统/state/story-state.json",
                    )
                )
            for missing_id in sorted(open_blocking - registered):
                findings.append(
                    Finding(
                        "warning",
                        "UNREGISTERED_BLOCKING",
                        f"open/blocking 冲突未登记到 story-state.json：{missing_id}",
                        "创作系统/state/story-state.json",
                    )
                )

        # Stable ID uniqueness across ledgers
        id_collections: list[tuple[str, str, str]] = [
            ("characters", "characters", "CHAR"),
            ("foreshadowing", "hooks", "HOOK"),
            ("achievements", "entries", "ACH"),
            ("timeline", "events", "EVT"),
            ("conflicts", "conflicts", "CNF"),
        ]
        for state_name, list_key, expected_prefix in id_collections:
            doc = loaded_states.get(state_name)
            if not doc:
                continue
            seen: set[str] = set()
            for entry in doc.get(list_key, []):
                eid = str(entry.get("id", ""))
                if not eid:
                    findings.append(Finding("error", "MISSING_ID", f"{state_name}.json 的 {list_key} 存在缺少 id 的条目。", f"创作系统/state/{state_name}.json"))
                    continue
                if not eid.startswith(f"{expected_prefix}-"):
                    findings.append(
                        Finding(
                            "warning",
                            "ID_PREFIX_MISMATCH",
                            f"{state_name}.json 中 ID `{eid}` 不符合规范前缀 `{expected_prefix}-`。",
                            f"创作系统/state/{state_name}.json",
                        )
                    )
                if eid in seen:
                    findings.append(Finding("error", "DUPLICATE_ID", f"{state_name}.json 中存在重复 ID：{eid}", f"创作系统/state/{state_name}.json"))
                seen.add(eid)

        # Dangling source file reference checks across all ledgers
        ref_locations: list[tuple[str, str]] = []
        if story:
            for k, v in story.get("source_files", {}).items():
                if isinstance(v, str):
                    ref_locations.append((f"story-state.json:source_files.{k}", v))
        if conflicts:
            for c in conflicts.get("conflicts", []):
                for src in c.get("sources", []):
                    if isinstance(src, str):
                        ref_locations.append((f"conflicts.json:{c.get('id')}", src))
        if loaded_states.get("characters"):
            for ch in loaded_states["characters"].get("characters", []):
                src = ch.get("source")
                if isinstance(src, str):
                    ref_locations.append((f"characters.json:{ch.get('id')}", src))
        if loaded_states.get("foreshadowing"):
            for hk in loaded_states["foreshadowing"].get("hooks", []):
                src = hk.get("source")
                if isinstance(src, str):
                    ref_locations.append((f"foreshadowing.json:{hk.get('id')}", src))
        if numbers:
            for ex in numbers.get("power_exceptions", []):
                src = ex.get("source")
                if isinstance(src, str):
                    ref_locations.append((f"numbers.json:{ex.get('entity')}", src))

        seen_dangling: set[tuple[str, str]] = set()
        for origin, raw_ref in ref_locations:
            rel_ref = strip_source_line_ref(raw_ref)
            if (origin, rel_ref) in seen_dangling:
                continue
            if not (self.root / rel_ref).exists():
                seen_dangling.add((origin, rel_ref))
                findings.append(
                    Finding(
                        "warning",
                        "DANGLING_SOURCE_REF",
                        f"引用文件不存在：{rel_ref}（来自 {origin}）",
                        origin.split(":", 1)[0],
                    )
                )

        # Check canon manuscript count vs story-state
        if story and (self.root / "正文").is_dir():
            canon_files = []
            for p in sorted((self.root / "正文").rglob("*.md")):
                meta, _ = parse_frontmatter(read_text(p))
                if meta.get("canon") is True or meta.get("status") == "canon":
                    canon_files.append(p)
            expected_count = int(story.get("current", {}).get("canon_manuscript_count", 0))
            if len(canon_files) != expected_count:
                findings.append(
                    Finding(
                        "error",
                        "CANON_COUNT_DRIFT",
                        f"实际 canon 正文数 {len(canon_files)} 与 story-state.json 记录的 {expected_count} 不一致。",
                        "创作系统/state/story-state.json",
                    )
                )

        errors = [f.to_dict() for f in findings if f.level == "error"]
        warnings = [f.to_dict() for f in findings if f.level == "warning"]
        return {
            "ok": len(errors) == 0,
            "required_files": len(REQUIRED_FILES),
            "required_dirs": len(REQUIRED_DIRS),
            "error_count": len(errors),
            "warning_count": len(warnings),
            "errors": errors,
            "warnings": warnings,
        }

    # ------------------------------------------------------------------
    # Dynamic Live Briefing (replaces bulky copy-pasted context packs)
    # ------------------------------------------------------------------

    def build_briefing(self, volume: int, chapter: int, write_file: bool = False, out_path: str | None = None) -> dict[str, Any]:
        validation = self.validate()
        if not validation["ok"]:
            raise EngineError(f"项目校验存在 {validation['error_count']} 个错误，无法生成简报：{validation['errors']}")

        story = self.load_state("story-state")
        conflicts_doc = self.load_state("conflicts")
        chars_doc = self.load_state("characters")
        hooks_doc = self.load_state("foreshadowing")
        ach_doc = self.load_state("achievements")
        timeline_doc = self.load_state("timeline")
        numbers_doc = self.load_state("numbers")

        applicable_conflicts = [
            c
            for c in conflicts_doc.get("conflicts", [])
            if c.get("status") == "open" and conflict_applies(c, volume, chapter)
        ]

        vol_budget = next(
            (v for v in numbers_doc.get("volume_budget_baseline", []) if int(v.get("volume", -1)) == volume),
            None,
        )
        vol_ach_quota = next(
            (a for a in ach_doc.get("allocation", []) if int(a.get("volume", -1)) == volume),
            None,
        )
        vol_ach_entries = [a for a in ach_doc.get("entries", []) if int(a.get("volume", -1)) == volume]

        # Relevant hooks: active / planned for this volume or global
        relevant_hooks = []
        vol_tag = f"卷 {volume}"
        vol_tag_compact = f"卷{volume}"
        for h in hooks_doc.get("hooks", []):
            status = str(h.get("status", ""))
            if status == "resolved":
                continue
            pw = str(h.get("plant_window", ""))
            rw = str(h.get("payoff_window", ""))
            if vol_tag in pw or vol_tag_compact in pw or vol_tag in rw or vol_tag_compact in rw or status in ("planted", "reminded"):
                relevant_hooks.append(h)

        # Volume design path
        vol_outline_dir = self.root / "大纲" / "卷详细设计"
        vol_outline = None
        if vol_outline_dir.is_dir():
            matches = sorted(vol_outline_dir.glob(f"卷{volume}-*.md"))
            if matches:
                vol_outline = self.rel(matches[0])

        # Optional legacy fine outline excerpt (never crashes if deleted)
        legacy_excerpt = None
        legacy_path = self.root / "大纲" / f"卷{volume}细纲.md"
        if legacy_path.is_file():
            fine_text = read_text(legacy_path)
            m = re.search(
                rf"(?ms)^####\s+第\s*{re.escape(str(chapter))}\s*章\b.*?(?=^####\s+第\s*\d+\s*章\b|\Z)",
                fine_text,
            )
            if m:
                legacy_excerpt = m.group(0).strip()

        # Brief & previous recaps
        b_path = self.brief_path(volume, chapter)
        brief_text = read_text(b_path).strip() if b_path.is_file() else None
        brief_meta = parse_frontmatter(brief_text)[0] if brief_text else None

        recap_dir = self.root / "创作系统" / "回顾" / f"卷{volume:02d}"
        recent_recaps: list[dict[str, str]] = []
        if recap_dir.is_dir():
            recap_files = sorted(recap_dir.glob("*.md"))
            for rf in recap_files[-3:]:
                recent_recaps.append({"path": self.rel(rf), "content": read_text(rf).strip()})

        # Recent timeline events
        recent_events = timeline_doc.get("events", [])[-8:]

        # Active decisions (last 5 titles + summaries)
        decisions_path = self.root / "创作系统" / "裁决记录.md"
        decisions_text = read_text(decisions_path) if decisions_path.is_file() else ""
        decision_headers = re.findall(r"(?m)^##\s+(DEC-[^\n]+)$", decisions_text)

        # Build concise, zero-bloat markdown briefing
        lines: list[str] = [
            f"# 卷 {volume} 第 {chapter} 章动态写作简报",
            "",
            f"- 生成时间：{dt.datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
            f"- 项目阶段：`{story.get('current', {}).get('phase')}` | 最后 canon 章：第 {story.get('current', {}).get('last_canon_chapter', 0)} 章",
            f"- 本卷预算：{vol_budget['name']}（基线 {vol_budget['words_wan']} 万字 / {vol_budget['chapters']} 章，状态 `{vol_budget['status']}`）" if vol_budget else f"- 本卷：卷 {volume}",
            f"- 本卷成就配额：{vol_ach_quota['quota']} 个（已细化 {len(vol_ach_entries)} 个）" if vol_ach_quota else "- 本卷成就配额：待查",
            f"- 生效裁决数：{len(decision_headers)}（最新：{decision_headers[-1] if decision_headers else '无'}）",
            "",
            "> **v2 按需检索提示**：本简报不再复制整份世界观/角色/文风原文，请优先按下列精确指针或调用 MCP 工具（`novel_search` / `novel_read_section` / `novel_query_state`）按需读取事实源。",
            "",
            "## 1. 覆盖本章的未决冲突",
        ]
        if not applicable_conflicts:
            lines.append("- 无覆盖本章的未决冲突。")
        else:
            for c in applicable_conflicts:
                lines.append(f"- **{c['id']}** [`{c['severity']}`] {c['subject']}：{c['description']}")

        lines.extend(["", "## 2. 关键角色状态与知识边界"])
        for ch in chars_doc.get("characters", []):
            lines.append(
                f"- **{ch['name']}** (`{ch['id']}` | {ch.get('life_status')}) @ {ch.get('location')}"
                f"\n  - 声线：{ch.get('core_voice')}"
                f"\n  - 知识边界：{ch.get('knowledge_boundary')}"
                f"\n  - 原始档案：`{ch.get('source')}`"
            )

        lines.extend(["", "## 3. 本章相关伏笔与长线承诺"])
        if not relevant_hooks:
            lines.append("- 暂无登记的活跃伏笔。")
        else:
            for h in relevant_hooks:
                lines.append(
                    f"- **{h['id']}** [`{h.get('status')}` | 种植:{h.get('plant_window')} → 回收:{h.get('payoff_window')}] {h.get('summary')}"
                )

        if recent_events:
            lines.extend(["", "## 4. 最近时间线事件"])
            for ev in recent_events:
                lines.append(f"- `{ev.get('id')}`（卷{ev.get('volume')}第{ev.get('chapter')}章）：{ev.get('summary')}")

        lines.extend(["", "## 5. 权威事实源导航（按需读取）"])
        lines.append("- 项目规则：`AGENTS.md`")
        lines.append("- 文风宪法：`创作系统/文风宪法.md`")
        lines.append("- 裁决记录：`创作系统/裁决记录.md`")
        lines.append("- 世界观速查：`创作系统/索引/世界观速查.md`（完整版：`世界观/核心规则.md`、`世界观/力量体系.md`）")
        if vol_outline:
            lines.append(f"- 本卷详细设计：`{vol_outline}`")
        lines.append(f"- 本章章纲：`{self.rel(b_path)}`（{'已存在' if brief_text else '尚未初始化'}）")
        lines.append(f"- 本章正文：`{self.rel(self.draft_path(volume, chapter))}`")

        if recent_recaps:
            lines.extend(["", "## 6. 最近章节事实回顾"])
            for rc in recent_recaps:
                lines.extend([f"### 来源：`{rc['path']}`", "", rc["content"], ""])

        if legacy_excerpt:
            lines.extend(["", "## 7. 历史细纲参考片段（低优先级，仅作参考）", "", legacy_excerpt])

        if brief_text:
            lines.extend(["", "## 8. 当前标准章纲", "", brief_text])

        markdown = "\n".join(lines).strip() + "\n"
        saved_to = None
        if write_file:
            target = Path(out_path) if out_path else (self.root / "创作系统" / "上下文包" / f"卷{volume:02d}-第{chapter:04d}章.md")
            write_text_atomic(target, markdown)
            saved_to = self.rel(target)

        return {
            "volume": volume,
            "chapter": chapter,
            "saved_to": saved_to,
            "size_chars": len(markdown),
            "blocking_conflicts": [c["id"] for c in applicable_conflicts if c.get("severity") == "blocking"],
            "brief_status": brief_meta.get("status") if brief_meta else None,
            "has_legacy_excerpt": legacy_excerpt is not None,
            "markdown": markdown,
        }

    # ------------------------------------------------------------------
    # Chapter & Sandbox Initialization
    # ------------------------------------------------------------------

    def init_chapter(self, volume: int, chapter: int) -> dict[str, Any]:
        vol2 = f"{volume:02d}"
        chap4 = f"{chapter:04d}"
        b_path = self.brief_path(volume, chapter)
        d_path = self.draft_path(volume, chapter)
        created: list[str] = []
        skipped: list[str] = []

        replacements = {
            "{{volume}}": str(volume),
            "{{chapter}}": str(chapter),
            "{{volume2}}": vol2,
            "{{chapter4}}": chap4,
        }

        for target, tpl_rel in (
            (b_path, "创作系统/模板/章纲模板.md"),
            (d_path, "创作系统/模板/正文模板.md"),
        ):
            if target.exists():
                skipped.append(self.rel(target))
                continue
            content = read_text(self.root / tpl_rel)
            for k, v in replacements.items():
                content = content.replace(k, v)
            write_text_atomic(target, content)
            created.append(self.rel(target))

        return {"created": created, "skipped": skipped, "brief": self.rel(b_path), "draft": self.rel(d_path)}

    def init_sandbox(
        self,
        volume: int,
        chapter: int,
        label: str = "exp-a",
        hypothesis: str = "测试视角、声线与开篇抓力",
        viewpoint: str = "待测试",
    ) -> dict[str, Any]:
        target = self.sandbox_path(volume, chapter, label)
        if target.exists():
            return {"created": False, "path": self.rel(target), "message": "实验草稿已存在，未覆盖。"}
        tpl_path = self.root / "创作系统" / "模板" / "试写沙盒模板.md"
        if tpl_path.is_file():
            content = read_text(tpl_path)
            content = (
                content.replace("{{volume}}", str(volume))
                .replace("{{chapter}}", str(chapter))
                .replace("{{label}}", label)
                .replace("{{hypothesis}}", hypothesis)
                .replace("{{viewpoint}}", viewpoint)
                .replace("{{date}}", today_str())
            )
        else:
            content = (
                f"---\n"
                f"track: sandbox\n"
                f"volume: {volume}\n"
                f"chapter: {chapter}\n"
                f"variant: \"{label}\"\n"
                f"viewpoint: \"{viewpoint}\"\n"
                f"hypothesis: \"{hypothesis}\"\n"
                f"created_at: \"{today_str()}\"\n"
                f"canon: false\n"
                f"---\n\n"
                f"# [试写沙盒 {label}] 卷 {volume} 第 {chapter} 章\n\n"
                f"> 非 canon 实验轨，不回写任何状态台账，可自由测试视角、节奏与声线。\n\n"
                f"[在此试写正文]\n"
            )
        write_text_atomic(target, content)
        return {"created": True, "path": self.rel(target), "message": "已创建试写沙盒文件。"}

    # ------------------------------------------------------------------
    # Prose Analyzer & Deterministic Gate
    # ------------------------------------------------------------------

    def analyze_prose(self, path_or_rel: str | Path) -> dict[str, Any]:
        path = Path(path_or_rel)
        if not path.is_absolute():
            path = self.root / path
        if not path.is_file():
            raise EngineError(f"找不到正文文件：{path}")

        raw = read_text(path)
        meta, body = parse_frontmatter(raw)
        # Strip leading markdown title (# 第 N 章 ...) and blockquotes used as sandbox banners
        body_lines = body.splitlines()
        prose_lines: list[tuple[int, str]] = []
        frontmatter_line_offset = len(raw.replace("\r\n", "\n").splitlines()) - len(body_lines)
        for idx, line in enumerate(body_lines, start=1):
            stripped = line.strip()
            if not stripped or stripped.startswith("#") or stripped.startswith(">"):
                continue
            prose_lines.append((frontmatter_line_offset + idx, stripped))

        prose_text = "\n".join(text for _, text in prose_lines)
        cjk_total = count_cjk(prose_text)
        paragraphs = [text for _, text in prose_lines]
        para_lengths = [count_cjk(p) for p in paragraphs if count_cjk(p) > 0]
        avg_para = round(sum(para_lengths) / len(para_lengths), 1) if para_lengths else 0.0
        max_para = max(para_lengths) if para_lengths else 0
        long_paras = [
            {"line": ln, "cjk": count_cjk(txt), "preview": txt[:36] + ("…" if len(txt) > 36 else "")}
            for ln, txt in prose_lines
            if count_cjk(txt) > 220
        ]

        # Dialogue ratio (supports “...” and 「...」)
        dialogue_matches = re.findall(r"[“「][^”」\n]{1,300}[”」]", prose_text)
        dialogue_cjk = sum(count_cjk(m) for m in dialogue_matches)
        dialogue_ratio = round(dialogue_cjk / cjk_total, 3) if cjk_total else 0.0

        # Short-paragraph burst check (5+ consecutive ultra-short lines <= 15 CJK chars, excluding dialogue)
        short_bursts: list[dict[str, Any]] = []
        run_start = None
        run_len = 0
        for ln, txt in prose_lines:
            is_short_narration = 0 < count_cjk(txt) <= 15 and not (txt.startswith("“") or txt.startswith("「"))
            if is_short_narration:
                if run_start is None:
                    run_start = ln
                run_len += 1
            else:
                if run_len >= 5:
                    short_bursts.append({"start_line": run_start, "count": run_len})
                run_start = None
                run_len = 0
        if run_len >= 5:
            short_bursts.append({"start_line": run_start, "count": run_len})

        # AI cliche & structural anti-pattern matches with exact line numbers
        markers: list[dict[str, Any]] = []
        for phrase, reason, severity in AI_CLICHE_PATTERNS:
            hits = [ln for ln, txt in prose_lines if phrase in txt]
            if hits:
                markers.append({"pattern": phrase, "reason": reason, "severity": severity, "count": len(hits), "lines": hits[:10]})

        for regex, reason, severity in STRUCTURAL_PATTERNS:
            hits = [ln for ln, txt in prose_lines if re.search(regex, txt)]
            if hits:
                markers.append({"pattern": reason, "reason": reason, "severity": severity, "count": len(hits), "lines": hits[:10]})

        has_placeholder = bool(re.search(r"\[在此(?:写|试写)正文\]|\{\{[^}]+\}\}", raw))

        return {
            "path": self.rel(path),
            "meta": meta,
            "cjk_count": cjk_total,
            "paragraph_count": len(para_lengths),
            "avg_paragraph_cjk": avg_para,
            "max_paragraph_cjk": max_para,
            "dialogue_ratio": dialogue_ratio,
            "has_placeholder": has_placeholder,
            "long_paragraphs": long_paras[:10],
            "short_sentence_bursts": short_bursts,
            "style_markers": markers,
        }

    def check_gate(self, volume: int, chapter: int, mode: str = "canon", file_path: str | None = None) -> dict[str, Any]:
        errors: list[dict[str, Any]] = []
        warnings: list[dict[str, Any]] = []

        if mode == "sandbox":
            if not file_path:
                raise EngineError("sandbox 模式必须提供 file_path。")
            metrics = self.analyze_prose(file_path)
            if metrics["has_placeholder"]:
                errors.append(Finding("error", "PLACEHOLDER", "沙盒草稿仍包含模板占位符。", metrics["path"]).to_dict())
            for m in metrics["style_markers"]:
                if m["severity"] == "high":
                    warnings.append(Finding("warning", "STYLE_MARKER", f"检测到 {m['reason']}（{m['pattern']}）{m['count']} 次，行号：{m['lines']}", metrics["path"]).to_dict())
            return {
                "mode": "sandbox",
                "passed": len(errors) == 0,
                "errors": errors,
                "warnings": warnings,
                "metrics": metrics,
            }

        # Canon strict gate
        val = self.validate()
        if not val["ok"]:
            errors.extend(val["errors"])
        warnings.extend(val["warnings"])

        conflicts_doc = self.load_state("conflicts")
        for c in conflicts_doc.get("conflicts", []):
            if c.get("status") == "open" and c.get("severity") == "blocking" and conflict_applies(c, volume, chapter):
                errors.append(Finding("error", "BLOCKING_CONFLICT", f"{c['id']} 阻断本章：{c['subject']}", "创作系统/state/conflicts.json").to_dict())

        b_path = self.brief_path(volume, chapter)
        if not b_path.is_file():
            errors.append(Finding("error", "MISSING_BRIEF", f"缺少章纲：{self.rel(b_path)}", self.rel(b_path)).to_dict())
        else:
            brief_raw = read_text(b_path)
            b_meta, _ = parse_frontmatter(brief_raw)
            if b_meta.get("status") != "approved":
                errors.append(Finding("error", "BRIEF_NOT_APPROVED", f"章纲 YAML status 必须为 approved（当前 `{b_meta.get('status')}`）。", self.rel(b_path)).to_dict())
            # Fixed bug from v1: match both Chinese colon `：` and ASCII colon `:`
            approval_match = re.search(r"(?m)^-\s*批准状态[：:]\s*(\S*)\s*$", brief_raw)
            if not approval_match or approval_match.group(1).lower() in ("", "pending"):
                errors.append(Finding("error", "BRIEF_NO_HUMAN_APPROVAL", "章纲缺少人类批准记录（批准状态仍为 pending 或空）。", self.rel(b_path)).to_dict())

        d_path = self.draft_path(volume, chapter)
        metrics = None
        if not d_path.is_file():
            errors.append(Finding("error", "MISSING_DRAFT", f"缺少正文：{self.rel(d_path)}", self.rel(d_path)).to_dict())
        else:
            metrics = self.analyze_prose(d_path)
            d_meta = metrics["meta"]
            if d_meta.get("status") not in ("audited", "accepted"):
                errors.append(
                    Finding(
                        "error",
                        "DRAFT_STATUS_INVALID",
                        f"正文 status 必须为 audited 或 accepted 才能通过封版门禁（当前 `{d_meta.get('status')}`）。",
                        self.rel(d_path),
                    ).to_dict()
                )
            if metrics["has_placeholder"]:
                errors.append(Finding("error", "PLACEHOLDER", "正文仍包含模板占位符。", self.rel(d_path)).to_dict())
            cjk = metrics["cjk_count"]
            if cjk < 2500:
                errors.append(Finding("error", "TOO_SHORT", f"纯正文仅约 {cjk} 个中文字符，低于 2500 字硬下限。", self.rel(d_path)).to_dict())
            elif cjk < 3500 or cjk > 4800:
                warnings.append(Finding("warning", "LENGTH_DRIFT", f"纯正文约 {cjk} 个中文字符，偏离当前 4000 字目标。", self.rel(d_path)).to_dict())
            for m in metrics["style_markers"]:
                if m["severity"] in ("high", "medium"):
                    warnings.append(
                        Finding(
                            "warning",
                            "STYLE_MARKER",
                            f"检测到 {m['reason']}（{m['pattern']}）{m['count']} 次，行号：{m['lines']}",
                            self.rel(d_path),
                        ).to_dict()
                    )
            if metrics["short_sentence_bursts"]:
                warnings.append(Finding("warning", "SHORT_SENTENCE_BURST", f"检测到连续短句雨段落：{metrics['short_sentence_bursts']}", self.rel(d_path)).to_dict())

        a_path = self.audit_path(volume, chapter)
        if not a_path.is_file():
            warnings.append(Finding("warning", "MISSING_AUDIT_REPORT", f"未检测到独立盲审报告：{self.rel(a_path)}（建议运行盲审工作流）。", self.rel(a_path)).to_dict())

        return {
            "mode": "canon",
            "volume": volume,
            "chapter": chapter,
            "passed": len(errors) == 0,
            "error_count": len(errors),
            "warning_count": len(warnings),
            "errors": errors,
            "warnings": warnings,
            "metrics": metrics,
        }

    # ------------------------------------------------------------------
    # Search, Section Reader & Entity Queries (On-Demand Retrieval)
    # ------------------------------------------------------------------

    def _scope_dirs(self, scope: str) -> list[Path]:
        mapping = {
            "world": [self.root / "世界观"],
            "characters": [self.root / "角色"],
            "outlines": [self.root / "大纲"],
            "briefs": [self.root / "章纲"],
            "manuscripts": [self.root / "正文"],
            "sandbox": [self.root / "草稿"],
            "system": [self.root / "创作系统"],
            "all": [
                self.root / "世界观",
                self.root / "角色",
                self.root / "大纲",
                self.root / "章纲",
                self.root / "正文",
                self.root / "创作系统",
            ],
        }
        return [d for d in mapping.get(scope, mapping["all"]) if d.exists()]

    def search_lore(self, query: str, scope: str = "all", limit: int = 20) -> dict[str, Any]:
        """Search markdown & json files with exact substring/regex and SQLite FTS5 fallback."""
        q = query.strip()
        if not q:
            raise EngineError("搜索关键词不能为空。")

        dirs = self._scope_dirs(scope)
        files: list[Path] = []
        for d in dirs:
            for ext in ("*.md", "*.json"):
                files.extend(p for p in sorted(d.rglob(ext)) if "上下文包" not in p.parts)

        # Build fast in-memory SQLite FTS5 index over chunks/lines or regex matches
        hits: list[dict[str, Any]] = []
        tokens = [t for t in re.split(r"\s+", q) if t]
        for path in files:
            try:
                lines = read_text(path).splitlines()
            except Exception:
                continue
            current_heading = ""
            for idx, line in enumerate(lines, start=1):
                if line.startswith("#"):
                    current_heading = line.strip()
                if all(tok.lower() in line.lower() for tok in tokens):
                    start = max(0, idx - 2)
                    end = min(len(lines), idx + 2)
                    snippet = "\n".join(lines[start:end]).strip()
                    hits.append(
                        {
                            "path": self.rel(path),
                            "line": idx,
                            "heading": current_heading,
                            "snippet": snippet[:320],
                        }
                    )
                    if len(hits) >= limit:
                        return {"query": q, "scope": scope, "count": len(hits), "truncated": True, "hits": hits}

        # Fallback: SQLite FTS5 trigram-like / token match when multi-word spans adjacent lines
        if not hits and len(tokens) > 1:
            conn = sqlite3.connect(":memory:")
            conn.execute("CREATE VIRTUAL TABLE docs USING fts5(path, heading, content)")
            for path in files:
                try:
                    content = read_text(path)
                except Exception:
                    continue
                for sec_title, sec_body, start_ln, _ in self._split_markdown_sections(content):
                    conn.execute("INSERT INTO docs VALUES (?, ?, ?)", (self.rel(path), f"{sec_title} (L{start_ln})", sec_body))
            fts_q = " AND ".join(f'"{t.replace(chr(34), "")}"' for t in tokens)
            try:
                rows = conn.execute(
                    "SELECT path, heading, snippet(docs, 2, '[', ']', '...', 24) FROM docs WHERE docs MATCH ? LIMIT ?",
                    (fts_q, limit),
                ).fetchall()
                for p_rel, heading, snip in rows:
                    hits.append({"path": p_rel, "line": None, "heading": heading, "snippet": snip})
            except sqlite3.OperationalError:
                pass
            finally:
                conn.close()

        return {"query": q, "scope": scope, "count": len(hits), "truncated": False, "hits": hits}

    def _split_markdown_sections(self, text: str) -> list[tuple[str, str, int, int]]:
        lines = text.replace("\r\n", "\n").splitlines()
        sections: list[tuple[str, str, int, int]] = []
        title = "(文件开头)"
        start_ln = 1
        buf: list[str] = []
        for idx, line in enumerate(lines, start=1):
            if re.match(r"^#{1,4}\s+", line):
                if buf:
                    sections.append((title, "\n".join(buf), start_ln, idx - 1))
                title = line.strip()
                start_ln = idx
                buf = [line]
            else:
                buf.append(line)
        if buf:
            sections.append((title, "\n".join(buf), start_ln, len(lines)))
        return sections

    def read_section(
        self,
        rel_path: str,
        heading: str | None = None,
        start_line: int | None = None,
        end_line: int | None = None,
    ) -> dict[str, Any]:
        """Inspect table of contents or read a specific section/line range of a large lore file."""
        path = (self.root / rel_path).resolve()
        if not str(path).startswith(str(self.root)):
            raise EngineError("拒绝读取仓库目录之外的路径。")
        if not path.is_file():
            raise EngineError(f"文件不存在：{rel_path}")

        text = read_text(path)
        lines = text.replace("\r\n", "\n").splitlines()
        sections = self._split_markdown_sections(text)

        if start_line is not None:
            s = max(1, start_line)
            e = min(len(lines), end_line or (s + 120))
            return {
                "path": self.rel(path),
                "total_lines": len(lines),
                "start_line": s,
                "end_line": e,
                "content": "\n".join(f"{i}: {lines[i - 1]}" for i in range(s, e + 1)),
            }

        if heading:
            matched = [sec for sec in sections if heading.lower() in sec[0].lower()]
            if not matched:
                return {
                    "path": self.rel(path),
                    "matched": False,
                    "available_headings": [{"heading": s[0], "lines": f"{s[2]}-{s[3]}"} for s in sections[:60]],
                }
            sec = matched[0]
            return {
                "path": self.rel(path),
                "matched": True,
                "heading": sec[0],
                "start_line": sec[2],
                "end_line": sec[3],
                "content": sec[1],
            }

        # Return TOC for efficient browsing of huge files (e.g., 普雷尔.md)
        return {
            "path": self.rel(path),
            "total_lines": len(lines),
            "total_chars": len(text),
            "headings": [{"heading": s[0], "start_line": s[2], "end_line": s[3]} for s in sections],
        }

    def query_state(self, ledger: str, filter_text: str | None = None) -> dict[str, Any]:
        allowed = {"story-state", "conflicts", "characters", "foreshadowing", "achievements", "numbers", "timeline"}
        if ledger == "decisions":
            p = self.root / "创作系统" / "裁决记录.md"
            return {"ledger": "decisions", "path": self.rel(p), "content": read_text(p)}
        if ledger not in allowed:
            raise EngineError(f"不支持的台账 `{ledger}`，可选：{sorted(allowed | {'decisions'})}")
        data = self.load_state(ledger)
        if not filter_text:
            return {"ledger": ledger, "data": data}
        ft = filter_text.lower()
        # Filter list fields when present
        filtered = dict(data)
        for key in ("conflicts", "characters", "hooks", "entries", "events", "volume_budget_baseline"):
            if isinstance(data.get(key), list):
                filtered[key] = [
                    item
                    for item in data[key]
                    if ft in json.dumps(item, ensure_ascii=False).lower()
                ]
        return {"ledger": ledger, "filter": filter_text, "data": filtered}

    # ------------------------------------------------------------------
    # Atomic State Mutations & Auto-Derived Index Sync
    # ------------------------------------------------------------------

    def record_decision(
        self,
        title: str,
        decision: str,
        reason: str,
        impact: str,
        dec_type: str = "设定裁决",
        supersedes: str = "无",
        resolves_conflicts: list[str] | None = None,
        decision_id: str | None = None,
    ) -> dict[str, Any]:
        dec_path = self.root / "创作系统" / "裁决记录.md"
        existing = read_text(dec_path) if dec_path.is_file() else "# 裁决记录\n\n"
        date_compact = dt.date.today().strftime("%Y%m%d")
        if not decision_id:
            today_ids = re.findall(rf"DEC-{date_compact}-(\d{{3}})", existing)
            next_seq = max((int(x) for x in today_ids), default=0) + 1
            decision_id = f"DEC-{date_compact}-{next_seq:03d}"

        if decision_id in existing:
            raise EngineError(f"裁决 ID 已存在：{decision_id}")

        block = (
            f"\n## {decision_id}：{title}\n\n"
            f"- 类型：{dec_type}\n"
            f"- 状态：active\n"
            f"- 生效：{today_str()}\n"
            f"- 决定：{decision}\n"
            f"- 原因：{reason}\n"
            f"- 影响：{impact}\n"
            f"- supersedes：{supersedes}\n"
        )
        write_text_atomic(dec_path, existing.rstrip() + "\n" + block)

        resolved_list: list[str] = []
        if resolves_conflicts:
            conflicts_doc = self.load_state("conflicts")
            for c in conflicts_doc.get("conflicts", []):
                if c.get("id") in resolves_conflicts:
                    c["status"] = "resolved"
                    c["resolved_by"] = decision_id
                    c["resolved_at"] = today_str()
                    resolved_list.append(c["id"])
            self.save_state("conflicts", conflicts_doc)

            story = self.load_state("story-state")
            remaining_blocking = [
                c["id"]
                for c in conflicts_doc.get("conflicts", [])
                if c.get("status") == "open" and c.get("severity") == "blocking"
            ]
            story["open_blocking_conflicts"] = remaining_blocking
            story["updated_at"] = today_str()
            story["updated_by_decision"] = decision_id
            self.save_state("story-state", story)
        else:
            story = self.load_state("story-state")
            story["updated_at"] = today_str()
            story["updated_by_decision"] = decision_id
            self.save_state("story-state", story)

        self.sync_indexes()
        return {
            "decision_id": decision_id,
            "resolved_conflicts": resolved_list,
            "validation": self.validate(),
        }

    def upsert_state_entry(self, ledger: str, entry: dict[str, Any]) -> dict[str, Any]:
        """Atomically insert or update an entry in characters/foreshadowing/achievements/timeline/conflicts."""
        spec = {
            "characters": ("characters", "CHAR"),
            "foreshadowing": ("hooks", "HOOK"),
            "achievements": ("entries", "ACH"),
            "timeline": ("events", "EVT"),
            "conflicts": ("conflicts", "CNF"),
        }
        if ledger not in spec:
            raise EngineError(f"不支持原子写入台账 `{ledger}`，可选：{sorted(spec.keys())}")
        list_key, prefix = spec[ledger]
        eid = str(entry.get("id", "")).strip()
        if not eid or not eid.startswith(f"{prefix}-"):
            raise EngineError(f"条目必须带有规范 ID（前缀 `{prefix}-`），当前：`{eid}`")

        doc = self.load_state(ledger)
        items = doc.setdefault(list_key, [])
        action = "inserted"
        for idx, existing in enumerate(items):
            if existing.get("id") == eid:
                merged = dict(existing)
                merged.update(entry)
                items[idx] = merged
                action = "updated"
                break
        else:
            items.append(entry)

        self.save_state(ledger, doc)

        # Keep story-state.open_blocking_conflicts synchronized if conflicts changed
        if ledger == "conflicts":
            story = self.load_state("story-state")
            story["open_blocking_conflicts"] = [
                c["id"]
                for c in doc.get("conflicts", [])
                if c.get("status") == "open" and c.get("severity") == "blocking"
            ]
            story["updated_at"] = today_str()
            self.save_state("story-state", story)

        self.sync_indexes()
        return {"ledger": ledger, "id": eid, "action": action, "validation": self.validate()}

    def accept_chapter_canon(
        self,
        volume: int,
        chapter: int,
        recap_events: list[str],
        state_changes: dict[str, str],
        foreshadowing_notes: dict[str, str],
        next_chapter_handoff: list[str],
        human_confirmed: bool = False,
    ) -> dict[str, Any]:
        """Atomic canon sealing transaction. Requires explicit human confirmation and passing gate."""
        if not human_confirmed:
            raise EngineError("封版为 canon 必须由作者明确接受（human_confirmed=True）。")

        gate = self.check_gate(volume, chapter, mode="canon")
        if not gate["passed"]:
            raise EngineError(f"第 {volume} 卷第 {chapter} 章未通过确定性门禁，禁止封版：{gate['errors']}")

        # 1. Mark manuscript as canon
        d_path = self.draft_path(volume, chapter)
        updated_draft = update_frontmatter_fields(read_text(d_path), {"status": "canon", "canon": True})
        write_text_atomic(d_path, updated_draft)

        # 2. Write factual chapter recap
        r_path = self.recap_path(volume, chapter)
        recap_lines = [
            "---",
            f"volume: {volume}",
            f"chapter: {chapter}",
            "manuscript_status: canon",
            f"sealed_at: \"{today_str()}\"",
            "---",
            "",
            f"# 卷 {volume} 第 {chapter} 章事实回顾",
            "",
            "## 已发生事件",
            "",
            *[f"- {e}" for e in (recap_events or ["（无记录）"])],
            "",
            "## 状态变化",
            "",
            f"- 角色位置：{state_changes.get('location', '无变化')}",
            f"- 情绪与关系：{state_changes.get('relationships', '无变化')}",
            f"- 新获知信息：{state_changes.get('knowledge', '无变化')}",
            f"- 能力/资源/数值：{state_changes.get('resources', '无变化')}",
            "",
            "## 伏笔与承诺",
            "",
            f"- planted：{foreshadowing_notes.get('planted', '无')}",
            f"- reminded：{foreshadowing_notes.get('reminded', '无')}",
            f"- resolved：{foreshadowing_notes.get('resolved', '无')}",
            f"- reader promise：{foreshadowing_notes.get('reader_promise', '无')}",
            "",
            "## 下一章必须继承",
            "",
            *[f"- {h}" for h in (next_chapter_handoff or ["（无）"])],
            "",
        ]
        write_text_atomic(r_path, "\n".join(recap_lines))

        # 3. Advance story-state.json & characters.as_of
        story = self.load_state("story-state")
        cur = story.setdefault("current", {})
        cur["phase"] = "production"
        cur["volume"] = volume
        cur["last_accepted_chapter"] = chapter
        cur["last_canon_chapter"] = chapter
        cur["next_chapter"] = chapter + 1
        canon_count = 0
        for p in (self.root / "正文").rglob("*.md"):
            m, _ = parse_frontmatter(read_text(p))
            if m.get("canon") is True or m.get("status") == "canon":
                canon_count += 1
        cur["canon_manuscript_count"] = canon_count
        story["updated_at"] = today_str()
        self.save_state("story-state", story)

        chars = self.load_state("characters")
        chars["as_of"] = {"volume": volume, "chapter": chapter, "state": "canon"}
        self.save_state("characters", chars)

        self.sync_indexes()
        return {
            "sealed": True,
            "volume": volume,
            "chapter": chapter,
            "manuscript": self.rel(d_path),
            "recap": self.rel(r_path),
            "canon_manuscript_count": canon_count,
            "validation": self.validate(),
        }

    def sync_indexes(self) -> dict[str, Any]:
        """Auto-generate a live derived dashboard index from JSON single source of truth."""
        story = self.load_state("story-state")
        conflicts = self.load_state("conflicts")
        chars = self.load_state("characters")
        hooks = self.load_state("foreshadowing")
        ach = self.load_state("achievements")
        timeline = self.load_state("timeline")

        open_conflicts = [c for c in conflicts.get("conflicts", []) if c.get("status") == "open"]
        lines = [
            "# 运行状态自动速查（Auto-Derived）",
            "",
            f"> 由 `tools/novel.py sync-indexes` 自动从 `创作系统/state/*.json` 派生，请勿手改本文件。更新时间：{dt.datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
            "",
            "## 当前进度",
            "",
            f"- 阶段：`{story.get('current', {}).get('phase')}`",
            f"- 工作卷：卷 {story.get('current', {}).get('volume')} | 下一章：第 {story.get('current', {}).get('next_chapter')} 章 | 已封版 canon：{story.get('current', {}).get('canon_manuscript_count')} 章",
            f"- 最新裁决：`{story.get('updated_by_decision')}`（{story.get('updated_at')}）",
            "",
            "## 未决冲突",
            "",
            "| ID | 级别 | 主题 | 作用范围 |",
            "|---|---|---|---|",
        ]
        if open_conflicts:
            for c in open_conflicts:
                sc = c.get("scope", {})
                scope_str = f"卷{sc.get('volume', '*')} 第{sc.get('from_chapter', 1)}章起"
                lines.append(f"| `{c['id']}` | `{c['severity']}` | {c['subject']} | {scope_str} |")
        else:
            lines.append("| 无 | - | 当前无未决冲突 | - |")

        lines.extend([
            "",
            "## 已登记角色台账",
            "",
            "| ID | 姓名 | 状态 | 位置 | 原始档案 |",
            "|---|---|---|---|---|",
        ])
        for ch in chars.get("characters", []):
            lines.append(f"| `{ch['id']}` | {ch['name']} | `{ch.get('life_status')}` | {ch.get('location')} | `{ch.get('source')}` |")

        lines.extend([
            "",
            "## 伏笔台账",
            "",
            "| ID | 状态 | 种植窗口 | 回收窗口 | 摘要 |",
            "|---|---|---|---|---|",
        ])
        for h in hooks.get("hooks", []):
            lines.append(f"| `{h['id']}` | `{h.get('status')}` | {h.get('plant_window')} | {h.get('payoff_window')} | {h.get('summary')} |")

        lines.extend([
            "",
            "## 成就与时间线统计",
            "",
            f"- 成就配额目标：{ach.get('total_target')}（已细化条目：{len(ach.get('entries', []))}，状态：`{ach.get('design_status')}`）",
            f"- 已记录时间线事件：{len(timeline.get('events', []))} 条",
            "",
        ])

        out = self.root / "创作系统" / "索引" / "状态自动速查.md"
        write_text_atomic(out, "\n".join(lines))
        return {"synced": self.rel(out), "open_conflicts": len(open_conflicts)}
