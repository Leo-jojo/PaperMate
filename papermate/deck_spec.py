"""把受控的 slides.md 解析成 Deck / Slide 结构。

契约见 `docs/slides-md.md`。这里只做结构解析，不判断好坏——校验在 deck_check.py。

设计原则（与 read.py 一致）：不静默丢弃。认不出的行、拼错的键、不匹配的 layout
都要变成一条带行号的 Problem，交给 check 报告。
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

LAYOUTS = {
    "title",
    "section",
    "claim",
    "bullets",
    "quote",
    "comparison",
    "timeline",
    "figure",
}

# 需要证据的布局（title / section 不需要）
EVIDENCE_REQUIRED = {"claim", "bullets", "quote", "comparison"}

FRONT_KEYS = {"title", "subtitle", "author", "date", "theme", "aspect", "font"}
FRONT_REQUIRED = {"title"}

PAGE_RE = re.compile(r"^Page \d+$")
LAYOUT_ATTR_RE = re.compile(r"\{\s*layout\s*=\s*([A-Za-z_]+)\s*\}\s*$")
HEADING_RE = re.compile(r"^##\s+(.*)$")
SECTION_RE = re.compile(r"^###\s+(.*)$")
ORDERED_RE = re.compile(r"^\d+[.、]\s+(.*)$")
EVIDENCE_MARKERS = ("证据：", "证据:")
FIGURE_MARKERS = ("图：", "图:")
NOTES_MARKERS = ("讲稿", "备注")

# 未完成标记：命中即构建失败
UNFINISHED = ("原文未提及", "页码待核", "待核")


@dataclass
class Problem:
    """一条校验结论。level: FAIL（阻断构建）| WARN（提示）。"""

    level: str
    where: str
    message: str

    def __str__(self) -> str:
        return f"{self.level}  {self.where}  {self.message}"


@dataclass
class Evidence:
    source: str
    page: str
    quote: str


@dataclass
class Figure:
    """一页图：来源、页码、图注。图体区域来自 pages.json 的 bbox。"""

    source: str
    page: str
    caption: str


@dataclass
class Slide:
    index: int  # 1 起
    line: int  # 源文件行号，报错定位用
    title: str = ""
    layout: str = "bullets"
    layout_explicit: bool = False
    quote: str = ""
    bullets: list[str] = field(default_factory=list)
    ordered: bool = False
    table: list[list[str]] | None = None
    evidence: list[Evidence] = field(default_factory=list)
    figures: list[Figure] = field(default_factory=list)
    notes: str = ""

    @property
    def where(self) -> str:
        return f"第 {self.index} 页（第 {self.line} 行）"


@dataclass
class Front:
    title: str = ""
    subtitle: str = ""
    author: str = ""
    date: str = ""
    theme: str = "academic-light"
    aspect: str = "16:9"
    font: str = "微软雅黑"


@dataclass
class Deck:
    path: str
    front: Front = field(default_factory=Front)
    slides: list[Slide] = field(default_factory=list)


def _parse_front(lines: list[str]) -> tuple[Front, int, list[Problem]]:
    """返回 (front, 正文起始下标, 问题列表)。"""

    problems: list[Problem] = []
    front = Front()
    end = None
    for i in range(1, len(lines)):
        raw = lines[i].strip()
        if raw == "---":
            end = i
            break
        if not raw or raw.startswith("#"):
            continue
        if ": " in raw:
            key, _, value = raw.partition(": ")
        elif raw.endswith(":"):
            key, value = raw[:-1], ""
        else:
            problems.append(
                Problem("FAIL", "front matter", f"第 {i + 1} 行不是 `key: value`：{raw}")
            )
            continue
        key, value = key.strip(), value.strip()
        if key not in FRONT_KEYS:
            problems.append(
                Problem(
                    "FAIL",
                    "front matter",
                    f"第 {i + 1} 行未知键 `{key}`（允许：{', '.join(sorted(FRONT_KEYS))}）",
                )
            )
            continue
        setattr(front, key, value)

    if end is None:
        problems.append(Problem("FAIL", "front matter", "缺少结束的 `---`（必须是第 1 行到第 2 个 `---`）"))
        return front, len(lines), problems

    for key in sorted(FRONT_REQUIRED):
        if not getattr(front, key):
            problems.append(Problem("FAIL", "front matter", f"缺少必填键 `{key}`"))
    return front, end + 1, problems


def _split_cells(row: str) -> list[str]:
    row = row.strip()
    row = row.removeprefix("|")
    row = row.removesuffix("|")
    return [cell.strip() for cell in row.split("|")]


def _is_separator_row(cells: list[str]) -> bool:
    return bool(cells) and all(re.fullmatch(r":?-{2,}:?", c) for c in cells if c.strip())


def parse_deck(path: str | Path) -> tuple[Deck, list[Problem]]:
    """解析 slides.md。返回 (deck, problems)；problems 里可能有 FAIL。"""

    path = Path(path)
    text = path.read_text(encoding="utf-8")
    lines = text.splitlines()

    problems: list[Problem] = []
    deck = Deck(path=str(path))

    if not lines or lines[0].strip() != "---":
        problems.append(Problem("FAIL", "文件", "第 1 行必须是 `---`（front matter 起始）"))
        return deck, problems

    deck.front, start, front_problems = _parse_front(lines)
    problems.extend(front_problems)

    slide: Slide | None = None
    mode = "body"  # body | evidence | notes

    def close() -> None:
        nonlocal slide
        if slide is not None:
            if slide.layout_explicit is False:
                slide.layout = _infer_layout(slide)
            slide.notes = slide.notes.strip()
            slide.quote = slide.quote.strip()
            slide.bullets = [b.strip() for b in slide.bullets]
            deck.slides.append(slide)
        slide = None

    for i in range(start, len(lines)):
        raw = lines[i]
        line_no = i + 1
        stripped = raw.strip()

        if not stripped:
            continue

        heading = HEADING_RE.match(raw)
        if heading and not heading.group(1).startswith("#"):
            close()
            title, layout, explicit = _parse_heading(heading.group(1))
            slide = Slide(
                index=len(deck.slides) + 1,
                line=line_no,
                title=title,
                layout=layout if explicit else "bullets",
                layout_explicit=explicit,
            )
            mode = "body"
            if explicit and layout not in LAYOUTS:
                problems.append(
                    Problem(
                        "FAIL",
                        slide.where,
                        f"未知 layout `{layout}`（允许：{', '.join(sorted(LAYOUTS))}）",
                    )
                )
            continue

        if slide is None:
            problems.append(
                Problem("FAIL", "文件", f"第 {line_no} 行：`## ` 标题之前不能有内容")
            )
            continue

        # 讲稿：其后到下一个 `## ` 全部是备注
        section = SECTION_RE.match(raw)
        if section and section.group(1).strip() in NOTES_MARKERS:
            mode = "notes"
            continue

        if mode == "notes":
            if stripped in EVIDENCE_MARKERS or stripped in FIGURE_MARKERS:
                problems.append(
                    Problem(
                        "FAIL",
                        slide.where,
                        f"第 {line_no} 行：`{stripped}` 写在 `### 讲稿` 之后，会整段变成备注（证据块要放在讲稿之前）",
                    )
                )
            slide.notes += raw + "\n"
            continue

        if stripped in EVIDENCE_MARKERS or stripped.rstrip("：:") == "证据":
            mode = "evidence"
            continue

        if stripped in FIGURE_MARKERS or stripped.rstrip("：:") == "图":
            mode = "figure"
            continue

        if mode == "figure":
            if stripped.startswith(("- ", "* ")):
                slide.figures.append(_parse_figure(stripped[2:].strip(), line_no, slide, problems))
            else:
                problems.append(
                    Problem("FAIL", slide.where, f"第 {line_no} 行：图块内只接受 `- 来源 | Page N | 图注`")
                )
            continue

        if mode == "evidence":
            if stripped.startswith(("- ", "* ")):
                slide.evidence.append(_parse_evidence(stripped[2:].strip(), line_no, slide, problems))
            else:
                problems.append(
                    Problem("FAIL", slide.where, f"第 {line_no} 行：证据块内只接受 `- 来源 | Page N | 原文`")
                )
            continue

        if stripped.startswith(">"):
            body = stripped.lstrip(">").strip()
            slide.quote = f"{slide.quote}\n{body}".strip() if slide.quote else body
            continue

        if stripped.startswith("|"):
            cells = _split_cells(stripped)
            if _is_separator_row(cells):
                continue
            slide.table = (slide.table or []) + [cells]
            continue

        ordered = ORDERED_RE.match(stripped)
        if ordered:
            slide.ordered = True
            slide.bullets.append(ordered.group(1).strip())
            continue

        if stripped.startswith(("- ", "* ")):
            slide.bullets.append(stripped[2:].strip())
            continue

        # 续行：并入上一条 bullet / 引文
        if slide.bullets:
            slide.bullets[-1] = f"{slide.bullets[-1]}{stripped}"
        elif slide.quote:
            slide.quote = f"{slide.quote}{stripped}"
        else:
            problems.append(
                Problem(
                    "FAIL",
                    slide.where,
                    f"第 {line_no} 行无法归入任何块：`{stripped[:20]}`（用 `- ` / `> ` / `|` 开头）",
                )
            )

    close()
    return deck, problems


def _parse_heading(raw: str) -> tuple[str, str, bool]:
    match = LAYOUT_ATTR_RE.search(raw)
    if not match:
        return raw.strip(), "", False
    layout = match.group(1).strip()
    return raw[: match.start()].strip(), layout, True


def _infer_layout(slide: Slide) -> str:
    if slide.figures:
        return "figure"
    if slide.table:
        return "comparison"
    if slide.quote:
        return "quote"
    return "bullets"


def _parse_figure(
    raw: str, line_no: int, slide: Slide, problems: list[Problem]
) -> Figure:
    parts = [part.strip() for part in raw.split("|", 2)]
    if len(parts) != 3:
        problems.append(
            Problem(
                "FAIL",
                slide.where,
                f"第 {line_no} 行：图块必须三段 `来源 | Page N | 图注`，实际 {len(parts)} 段",
            )
        )
        return Figure(source=parts[0], page="", caption="")
    return Figure(source=parts[0], page=parts[1], caption=parts[2])


def _parse_evidence(
    raw: str, line_no: int, slide: Slide, problems: list[Problem]
) -> Evidence:
    parts = [part.strip() for part in raw.split("|", 2)]
    if len(parts) != 3:
        problems.append(
            Problem(
                "FAIL",
                slide.where,
                f"第 {line_no} 行：证据必须三段 `来源 | Page N | 原文`，实际 {len(parts)} 段",
            )
        )
        return Evidence(source=parts[0], page="", quote="")
    return Evidence(source=parts[0], page=parts[1], quote=parts[2])
