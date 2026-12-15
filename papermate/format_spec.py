"""解析模型落下的 `format.md`（受控中间表示）。

契约见 `docs/format-md.md`。用户侧的输入是自然语言（稿约、样例、口头要求）；
有固定格式的是 Agent 读完之后的底稿，就像 `slides.md` 一样。

只做结构解析，不判断对错——校验在 `format_check.py`。
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

ROLES = {
    "title",
    "author",
    "toc_label",
    "toc",
    "abstract_cn",
    "keywords_cn",
    "title_en",
    "author_info_en",
    "abstract_en",
    "keywords_en",
    "h1",
    "h2",
    "h3",
    "h4",
    "h5",
    "body",
    "figure",
    "figure_caption",
    "table",
    "reference",
    "note_star",
    "label",
    "other",
}

# 可判定项的固定词汇表。未知键 → FAIL（与 slides.md 一致：拼错的键不能静默忽略）
ASSERTION_KEYS = {
    "page_size",
    "margins_cm",
    "header_first_page",
    "required_roles",
    "forbidden_headings",
    "anonymous",
    "metadata_empty",
    "footnotes",
    "footnotes_star",
    "no_draft_markers",
    "unparsed",
    "role_style_consistent",
    "same_style",
    "style",
    "abstract_cn_chars",
    "abstract_en_words",
    "keywords_count",
    "toc_matches_h1",
    "pages",
    "forbidden_text",
}

# 唯一键：同一条规则只能写一次。`style` 按角色可重复。
UNIQUE_ASSERTIONS = ASSERTION_KEYS - {"style"}

HEADINGS = {
    "规则清单": "rules",
    "角色标注": "roles",
    "可判定项": "assertions",
    "需人工确认": "manual",
}

RULE_RE = re.compile(r"^-\s*(R\d+)[\s:：、]*(.*)$")
ROLE_RE = re.compile(r"^-\s*(\S+)\s*\|\s*([A-Za-z0-9_]+)\s*\|\s*(.*)$")
ASSERT_RE = re.compile(r"^-\s*([a-z0-9_]+)\s*:\s*(.*)$")
CITE_RE = re.compile(r"\s*\|\s*(.*)$")


@dataclass
class Problem:
    level: str  # FAIL | WARN | UNVERIFIED
    where: str
    message: str

    def __str__(self) -> str:
        return f"{self.level}  {self.where}  {self.message}"


@dataclass
class RoleTag:
    line: int
    index: str  # 段落序号（1 起）或表格 id（T1）
    role: str
    prefix: str


@dataclass
class Assertion:
    line: int
    key: str
    value: str
    refs: list[str]
    raw: str


@dataclass
class FormatSpec:
    meta: dict[str, str] = field(default_factory=dict)
    rules: dict[str, str] = field(default_factory=dict)
    role_tags: list[RoleTag] = field(default_factory=list)
    assertions: list[Assertion] = field(default_factory=list)
    manual: list[str] = field(default_factory=list)
    manual_refs: set[str] = field(default_factory=set)
    problems: list[Problem] = field(default_factory=list)


def parse_format(path: Path | str) -> FormatSpec:
    path = Path(path)
    text = path.read_text(encoding="utf-8")
    spec = FormatSpec()
    section = ""
    in_front = False
    front_done = False

    for lineno, raw in enumerate(text.splitlines(), 1):
        line = raw.rstrip()
        if lineno == 1 and line.strip() == "---":
            in_front = True
            continue
        if in_front:
            if line.strip() == "---":
                in_front = False
                front_done = True
                continue
            if ":" in line:
                k, v = line.split(":", 1)
                spec.meta[k.strip()] = v.strip()
            elif line.strip():
                spec.problems.append(Problem("WARN", f"第 {lineno} 行", "front matter 行不是 key: value"))
            continue

        if line.startswith("## "):
            name = line[3:].strip()
            # 允许 “## 可判定项（CLI 执行）” 这样的后缀
            matched = None
            for key, sec in HEADINGS.items():
                if name.startswith(key):
                    matched = sec
                    break
            if matched is None:
                spec.problems.append(Problem("WARN", f"第 {lineno} 行", f"未知小节：{name}"))
                section = ""
            else:
                section = matched
            continue

        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue

        if section == "rules":
            m = RULE_RE.match(stripped)
            if m:
                spec.rules[m.group(1)] = m.group(2).strip()
            elif stripped.startswith("-"):
                spec.problems.append(
                    Problem("WARN", f"第 {lineno} 行", "规则清单条目没有编号（应为 `- R1 ...`），无法核对覆盖")
                )
            continue

        if section == "roles":
            m = ROLE_RE.match(stripped)
            if not m:
                spec.problems.append(
                    Problem("FAIL", f"第 {lineno} 行", "角色标注格式应为 `- 序号 | 角色 | 段首文本`")
                )
                continue
            idx, role, prefix = m.group(1), m.group(2).lower(), m.group(3).strip()
            if role not in ROLES:
                spec.problems.append(Problem("FAIL", f"第 {lineno} 行", f"未知角色：{role}"))
                continue
            spec.role_tags.append(RoleTag(lineno, idx, role, prefix))
            continue

        if section == "assertions":
            m = ASSERT_RE.match(stripped)
            if not m:
                spec.problems.append(
                    Problem("FAIL", f"第 {lineno} 行", "可判定项格式应为 `- key: value | R1`")
                )
                continue
            key, rest = m.group(1), m.group(2).strip()
            refs: list[str] = []
            cite = CITE_RE.search(rest)
            if cite:
                value = rest[: cite.start()].strip()
                refs = [r.strip() for r in re.split(r"[,，\s]+", cite.group(1)) if r.strip()]
                bad = [r for r in refs if not re.fullmatch(r"R\d+", r)]
                if bad:
                    spec.problems.append(
                        Problem("FAIL", f"第 {lineno} 行", f"依据编号不合法：{', '.join(bad)}")
                    )
            else:
                value = rest
            if key not in ASSERTION_KEYS:
                spec.problems.append(Problem("FAIL", f"第 {lineno} 行", f"未知可判定项：{key}"))
                continue
            spec.assertions.append(Assertion(lineno, key, value, refs, stripped))
            continue

        if section == "manual":
            if stripped.startswith("-"):
                item = stripped[1:].strip()
                spec.manual.append(item)
                spec.manual_refs |= set(re.findall(r"R\d+", item))
            continue

        if not front_done and section == "" and ":" in line and not stripped.startswith("-"):
            # 允许省略 front matter 直接写 key: value（不推荐）
            spec.problems.append(Problem("WARN", f"第 {lineno} 行", "front matter 之外的裸 key: value，已忽略"))

    # 重复键（style 按角色可重复，其余唯一）
    seen: dict[str, int] = {}
    for a in spec.assertions:
        if a.key not in UNIQUE_ASSERTIONS:
            continue
        if a.key in seen:
            spec.problems.append(
                Problem("FAIL", f"第 {a.line} 行", f"可判定项重复：{a.key}（首次在第 {seen[a.key]} 行）")
            )
        else:
            seen[a.key] = a.line

    # 未覆盖的规则编号（规则清单里每 R 至少要有一条断言或一条需人工确认）
    refs = {r for a in spec.assertions for r in a.refs} | spec.manual_refs
    for rid in spec.rules:
        if rid not in refs:
            spec.problems.append(
                Problem("WARN", f"{rid}", "规则清单里的条目没有被任何可判定项或需人工确认引用")
            )
    for rid in sorted(refs):
        if rid not in spec.rules:
            spec.problems.append(Problem("WARN", rid, "被引用的规则编号不在规则清单里"))

    return spec
