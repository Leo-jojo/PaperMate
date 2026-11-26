"""从已有的文献材料生成 `slides.md` 骨架。

只做**结构搬运**，不做学术判断：
- `matrix.md` 的共识表 → 每行一页 `claim`
- 各条分歧轴的表 → 每轴一页 `comparison`
- `空位` 表 → 一页 `comparison`
- `brief.md` 的标题/作者/一句话总结 → 封面与判断页

没搬过来的内容一律打印出来（不静默丢弃），由 Agent 自己决定要不要补。
缺证据的地方写 `待补 | Page ? | 待补`，故意让 `deck check` 卡住，逼着回去抄原文。
"""

from __future__ import annotations

import datetime as dt
import re
from dataclasses import dataclass, field
from pathlib import Path

from .crop import all_figures
from .deck_spec import LAYOUTS
from .verify import resolve, squash

TODO_SOURCE = "待补"
TODO_PAGE = "Page ?"
TODO_TEXT = "待补"

HEAD_RE = re.compile(r"^(#{1,4})\s+(.*)$")
BOLD_RE = re.compile(r"^\*\*(.+?)\*\*$")
TABLE_SEP_RE = re.compile(r"^:?-{2,}:?$")


@dataclass
class Block:
    kind: str  # heading | bold | table | bullet | para
    level: int = 0
    text: str = ""
    rows: list[list[str]] = field(default_factory=list)


@dataclass
class Matrix:
    title: str = "文献矩阵"
    consensus: list[tuple[str, list[str]]] = field(default_factory=list)
    axes: list[tuple[str, list[list[str]]]] = field(default_factory=list)
    rows: list[list[str]] = field(default_factory=list)
    gaps: list[list[str]] = field(default_factory=list)
    reminder: str = ""
    skipped: list[str] = field(default_factory=list)


QUOTED = re.compile(r'["“「『]([^"”」』\n]{1,80})["”」』]')


def _unquote(text: str) -> str:
    """只用于标题。

    标题是我们自己下的判断，不该带引号；bullet 不动——矩阵里 `任"某某"` 这种写法
    去掉引号会粘成一个词，留着又在冒充引文，两难，所以留下来用 todo 提醒核对。
    """

    return QUOTED.sub(r"\1", text)


def _quoted_count(text: str) -> int:
    return len(QUOTED.findall(text))


def plain(text: str) -> str:
    """去掉 Markdown 强调/代码标记与行内换行。"""

    text = text.replace("<br>", " / ").replace("<br/>", " / ")
    text = re.sub(r"\*\*(.+?)\*\*", r"\1", text)
    text = text.replace("`", "")
    return re.sub(r"\s+", " ", text).strip()


def _split_row(line: str) -> list[str]:
    row = line.strip().removeprefix("|").removesuffix("|")
    return [plain(cell) for cell in row.split("|")]


def blocks(text: str) -> list[Block]:
    out: list[Block] = []
    table: list[list[str]] = []

    def flush() -> None:
        nonlocal table
        if table:
            out.append(Block("table", rows=table))
            table = []

    for raw in text.splitlines():
        line = raw.rstrip()
        stripped = line.strip()
        if stripped.startswith("|"):
            cells = _split_row(stripped)
            if all(TABLE_SEP_RE.match(c) or not c for c in cells):
                continue
            table.append(cells)
            continue
        flush()
        if not stripped:
            continue
        head = HEAD_RE.match(stripped)
        if head:
            out.append(Block("heading", level=len(head.group(1)), text=plain(head.group(2))))
            continue
        bold = BOLD_RE.match(stripped)
        if bold:
            out.append(Block("bold", text=plain(bold.group(1))))
            continue
        if stripped.startswith(("- ", "* ")):
            out.append(Block("bullet", text=plain(stripped[2:])))
            continue
        out.append(Block("para", text=plain(stripped)))
    flush()
    return out


def read_matrix(path: Path) -> Matrix:
    doc = Matrix()
    series = blocks(path.read_text(encoding="utf-8"))

    # 第一张表是主表（每行一篇论文），后面按小标题分派
    first_table = next((b.rows for b in series if b.kind == "table"), [])
    doc.rows = first_table[1:] if first_table else []

    for i, block in enumerate(series):
        if block.kind == "heading" and block.level == 1:
            doc.title = block.text
        elif block.kind == "heading" and "共识" in block.text:
            table = _next_table(series, i)[1:]  # 第一行是表头
            for row in table:
                if len(row) >= 3:
                    doc.consensus.append((row[1], _cascade(row[2])))
                elif len(row) == 2:
                    doc.consensus.append((row[1], []))
        elif block.kind == "bold" and block.text.startswith("轴"):
            table = _next_table(series, i)
            doc.axes.append((block.text, table))
        elif block.kind == "heading" and "空位" in block.text:
            doc.gaps = _next_table(series, i)
        elif block.kind == "heading" and "概念提醒" in block.text:
            nxt = _next(series, i)
            if nxt is not None and nxt.kind == "para":
                doc.reminder = nxt.text
        elif block.kind == "heading" and block.text in {"各自位置"}:
            doc.skipped.append(f"{block.text}（{_count_table(series, i)} 行的 2×2 定位图，手工做成一页更合适）")

    if not doc.consensus and not doc.axes:
        doc.skipped.append("未识别出共识表/分歧轴，只生成了封面与空壳")
    return doc


def _cascade(text: str) -> list[str]:
    parts = [plain(p) for p in re.split(r"[；;]", text) if plain(p)]
    return parts


def _next(series: list[Block], i: int) -> Block | None:
    for block in series[i + 1 :]:
        if block.kind in {"table", "heading", "para"}:
            return block
    return None


def _next_table(series: list[Block], i: int) -> list[list[str]]:
    for block in series[i + 1 :]:
        if block.kind == "table":
            return block.rows
        if block.kind == "heading":
            return []
    return []


def _count_table(series: list[Block], i: int) -> int:
    return max(0, len(_next_table(series, i)) - 1)  # 去掉表头


FIGURE_CAP = 4
# comparison 版式的表格，3 列时单格约 21 字/行、4 列约 16 字/行；超过两行的格子必然挤压
WIDE_CELL = 34.0
FIGURE_TITLE_PREFIX = re.compile(r"^\s*(?:图|Figure)\s*[0-9０-９一二三四五六七八九十]+\s*")


def _figure_title(caption: str) -> str:
    return _clip(FIGURE_TITLE_PREFIX.sub("", plain(caption)), 24) or "图"


def _figure_slides(
    lines: list[str],
    todos: list[str],
    paper_dir: Path,
    source: str,
    budget: int,
) -> int:
    """把 pages.json 里的图变成 figure 页；图注原样搬运，保证能被 deck check 认出来。"""

    items = all_figures(paper_dir)
    used = min(len(items), budget)
    for page, caption in items[:used]:
        title = _figure_title(caption)
        lines += [f"## {title}  {{layout=figure}}", ""]
        lines += ["图：", f"- {source} | Page {page} | {caption}", ""]
        lines += ["### 讲稿", "", "（待补：这张图说明什么，对应正文哪一句）", ""]
        todos.append(f"「{title}」页（Page {page}）：讲稿 + 一句判断")
    if len(items) > used:
        todos.append(
            f"未搬运：{len(items) - used} 张图（{paper_dir.name.split('__')[-1]} 共 {len(items)} 张，骨架上限 {budget}）"
        )
    return used


@dataclass
class Skeleton:
    text: str
    pages: int
    todos: list[str]


def _front(title: str, subtitle: str, author: str, today: str) -> list[str]:
    return [
        "---",
        f"title: {title}",
        f"subtitle: {subtitle}",
        f"author: {author}",
        f"date: {today}",
        "theme: academic-light",
        "aspect: 16:9",
        "font: 微软雅黑",
        "---",
        "",
    ]


def _evidence_todo(lines: list[str], count: int = 1) -> None:
    lines.append("证据：")
    for _ in range(count):
        lines.append(f"- {TODO_SOURCE} | {TODO_PAGE} | {TODO_TEXT}")
    lines.append("")


def _resolve_paper(library: Path | None, cell: str):
    """矩阵里的一行 → 论文目录。先按标题前缀找，再按括号里的作者找。"""

    if library is None:
        return None
    text = plain(cell)
    match = re.search(r"[（(]([^）)]+)[）)]\s*$", text)
    author = match.group(1) if match else ""
    title = text[: match.start()] if match else text

    papers = [p.parent for p in sorted((library / "papers").glob("*/text.md"))]
    want = squash(title)
    for paper in papers:
        name = squash(paper.name.split("__")[-1])
        if want and (want[:12] in name or name[:12] in want):
            return paper
    if author:
        found = resolve(library, author)
        if found is not None:
            return found.dir
    return None


def _source_label(paper_dir: Path) -> str:
    meta = paper_dir / "meta.md"
    if meta.is_file():
        for line in meta.read_text(encoding="utf-8").splitlines():
            if line.startswith("source_pdf:"):
                stem = Path(line.split(":", 1)[1].strip().strip('"')).stem
                parts = [part.strip() for part in stem.split("_") if part.strip()]
                if len(parts) > 1:
                    return parts[-1]
    return paper_dir.name.split("__")[-1]


def from_matrix(
    path: Path, today: str, author: str = "", library: Path | None = None
) -> Skeleton:
    doc = read_matrix(path)
    title = doc.title or path.stem
    lines = _front(title, "文献综合", author, today)
    todos: list[str] = []

    lines += [f"## {_clip(title, 24)}  {{layout=title}}", ""]

    lines += ["## 这组文献在回答什么  {layout=section}", "", "> （待补：一句话概括共同问题）", ""]
    lines += ["### 讲稿", "", "（待补）", ""]
    todos.append("第 2 页：章节提要")

    for i, (claim_title, statements) in enumerate(doc.consensus, 1):
        claim_title = _unquote(claim_title)
        lines += [f"## {_clip(claim_title)}  {{layout=claim}}", ""]
        lines += [f"> {claim_title}", ""]
        quoted = sum(_quoted_count(statement) for statement in statements[:4])
        for statement in statements[:4]:
            lines.append(f"- {_clip(statement, 60)}")
        if quoted:
            todos.append(
                f"第 {3 + i} 页（共识 {i}）：{quoted} 处引号是矩阵里的强调，"
                "若当直接引语用要先核对原文，否则请去引号"
            )
        if len(statements) < 2:
            lines.append("- （待补：第二、三篇各自的说法）")
        lines.append("")
        _evidence_todo(lines)
        todos.append(f"第 {3 + i} 页（共识 {i}）：证据")

    for axis_title, rows in doc.axes:
        if len(rows) < 2:
            todos.append(f"「{axis_title}」没有可用的表格，已跳过")
            continue
        title = _unquote(axis_title)
        lines += [f"## {_clip(title)}  {{layout=comparison}}", ""]
        lines += _table(rows)
        lines.append("")
        _evidence_todo(lines)
        wide = _wide_cells(rows)
        if wide:
            todos.append(f"「{title}」表有 {wide} 个单元格超宽（>{int(WIDE_CELL)} 字），构建前需压缩")
        todos.append(f"「{axis_title}」页：证据")

    budget = FIGURE_CAP
    for row in doc.rows:
        if budget <= 0:
            break
        paper = _resolve_paper(library, row[0] if row else "")
        if paper is None:
            if row:
                todos.append(f"未搬运：`{plain(row[0])[:24]}` 的图（库里没匹配到论文目录）")
            continue
        used = _figure_slides(lines, todos, paper, _source_label(paper), budget)
        budget -= used

    if len(doc.gaps) >= 2:
        lines += ["## 四篇合起来留下的空位  {layout=comparison}", ""]
        lines += _table(doc.gaps)
        lines.append("")
        _evidence_todo(lines)
        todos.append("空位表：证据")
        wide = _wide_cells(doc.gaps)
        if wide:
            todos.append(f"空位表有 {wide} 个单元格超宽（>{int(WIDE_CELL)} 字），构建前需压缩")

    if doc.reminder:
        lines += ["## 名称不等于所指  {layout=claim}", ""]
        lines.append(f"> {_clip(doc.reminder, 120)}")
        lines.append("")
        lines += ["- 同一批对象在四篇里有多个名称，不可默认等同", "- 综述时逐一交代所指范围与隶属关系"]
        lines.append("")
        _evidence_todo(lines)
        todos.append("名称提醒页：证据")

    if doc.skipped:
        todos += [f"未搬运：{item}" for item in doc.skipped]

    return Skeleton("\n".join(lines).rstrip() + "\n", pages=_count_pages(lines), todos=todos)


# 页面 → brief.md 里可以拿来讲稿提示的小节
PLAN_HINTS: dict[str, tuple[str, ...]] = {
    "研究问题": ("研究问题", "问题的提出"),
    "理论视角": ("理论视角", "理论框架", "理论基础"),
    "研究方法": ("研究方法", "数据来源"),
    "主要结论": ("核心结论", "主要结论", "核心发现"),
    "问题与风险": ("风险与问题", "问题与风险", "可质疑", "局限"),
    "对我们研究的启发": ("值得追问", "可借鉴", "启发"),
}

LEAD_MARKER = re.compile(r"^(?:\d+[.、)]|[①-⑳]|[-*])\s*")


def _section_items(text: str, names: tuple[str, ...]) -> list[str]:
    """取 brief.md 某个小节下的要点，用来做讲稿提示（不是结论）。"""

    series = blocks(text)
    for i, block in enumerate(series):
        if block.kind != "heading" or not any(name in block.text for name in names):
            continue
        items: list[str] = []
        for nxt in series[i + 1 :]:
            if nxt.kind == "heading":
                break
            if nxt.kind in {"bullet", "para"} and nxt.text:
                cleaned = LEAD_MARKER.sub("", nxt.text).strip()
                if cleaned:
                    items.append(cleaned)
        return items
    return []


def _note_seed(items: list[str], fallback: str) -> str:
    if not items:
        return f"（待补：{fallback}）"
    seeds = "；".join(_clip(item, 46) for item in items[:2])
    return f"讲稿提示：{seeds}"


def from_paper(paper_dir: Path, today: str, author: str = "") -> Skeleton:
    brief = paper_dir / "brief.md"
    text = brief.read_text(encoding="utf-8") if brief.is_file() else ""
    info = _brief_fields(text)
    title = info.get("标题") or paper_dir.name.split("__")[-1]
    lines = _front(_clip(title, 40), "组会汇报", author, today)
    todos: list[str] = []

    lines += [f"## {_clip(title, 24)}  {{layout=title}}", ""]
    lines += ["### 讲稿", "", f"{info.get('作者', '（待补：汇报人）')}，{info.get('来源', '')}", ""]

    one_liner = _section(text, "一句话总结")
    lines += ["## 一句话概括  {layout=section}", "", f"> {one_liner or '（待补：一句话总结）'}", ""]
    lines += ["### 讲稿", "", "（待补：为什么这篇值得讲，先给听众一个钩子）", ""]
    todos.append("第 2 页：把一句话总结压缩到 30 字以内")

    plan = [
        ("研究问题", "claim", "作者到底想回答什么，答复是否成立"),
        ("理论视角", "bullets", "理论是分析工具还是概念装饰"),
        ("研究方法", "bullets", "材料、样本、访谈对象、可复核程度"),
        ("主要结论", "bullets", "结论与证据之间有没有缺口"),
        ("问题与风险", "bullets", "方法、数据、论证链上的具体风险"),
        ("对我们研究的启发", "bullets", "可移置的分析语言或切口"),
    ]
    for name, layout, hint in plan:
        lines += [f"## {name}  {{layout={layout}}}", ""]
        if layout == "claim":
            lines += [f"> （待补：{'一句话判断'}——{hint}）", ""]
        lines += ["- （待补：观点一）", "- （待补：观点二）", ""]
        # 证据块必须在 `### 讲稿` 之前：讲稿之后的一切都是备注，写反了证据会被吞掉
        _evidence_todo(lines)
        seed = _note_seed(_section_items(text, PLAN_HINTS.get(name, (name,))), hint)
        lines += ["### 讲稿", "", seed, ""]
        todos.append(f"「{name}」页：bullet 与证据（{hint}）；讲稿提示需改写成口播稿")
        if name == "主要结论":
            source = _author_of(info, paper_dir)
            _figure_slides(lines, todos, paper_dir, source, FIGURE_CAP)

    return Skeleton("\n".join(lines).rstrip() + "\n", pages=_count_pages(lines), todos=todos)


def _author_of(info: dict[str, str], paper_dir: Path) -> str:
    author = info.get("作者", "")
    author = re.sub(r"[（(].*$", "", author).strip()
    return author or _source_label(paper_dir)


def _brief_fields(text: str) -> dict[str, str]:
    out: dict[str, str] = {}
    for line in text.splitlines():
        match = re.match(r"^-\s*([^：:]+)[：:]\s*(.+)$", line.strip())
        if match:
            out.setdefault(match.group(1).strip(), plain(match.group(2)))
    return out


def _section(text: str, name: str) -> str:
    series = blocks(text)
    for i, block in enumerate(series):
        if block.kind == "heading" and name in block.text:
            for nxt in series[i + 1 :]:
                if nxt.kind == "heading":
                    return ""
                if nxt.kind == "para":
                    return nxt.text
    return ""


def _wide_cells(rows: list[list[str]]) -> int:
    from .textwidth import fullwidth_len

    return sum(
        1 for row in rows for cell in row if fullwidth_len(cell) > WIDE_CELL
    )


def _table(rows: list[list[str]]) -> list[str]:
    width = max(len(r) for r in rows)
    out = ["| " + " | ".join(rows[0]) + " |", "|" + "---|" * len(rows[0])]
    for row in rows[1:]:
        cells = list(row) + [""] * (width - len(row))
        out.append("| " + " | ".join(cells) + " |")
    return out


def _clip(text: str, limit: int = 24) -> str:
    from .textwidth import fullwidth_len

    if fullwidth_len(text) <= limit:
        return text
    out = ""
    for ch in text:
        if fullwidth_len(out + ch) > limit - 1:
            break
        out += ch
    return out + "…"


def _count_pages(lines: list[str]) -> int:
    return sum(1 for line in lines if line.startswith("## "))


def check_layouts(skeleton: Skeleton) -> list[str]:
    """骨架里出现的 layout 必须都在白名单内。"""

    bad = []
    for line in skeleton.text.splitlines():
        match = re.search(r"\{layout=([A-Za-z_]+)\}", line)
        if match and match.group(1) not in LAYOUTS:
            bad.append(match.group(1))
    return bad


def today() -> str:
    return dt.date.today().isoformat()
