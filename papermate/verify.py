"""把 deck 里的证据回查到 `text.md` 的实际页码。

这是本项目的核心约束：不是"格式对不对"，而是"这句话在不在那一页"。

匹配放宽两处，收紧一处：
- 放宽：忽略所有空白（`text.md` 会断行，引文跨行很常见）
- 放宽：来源只要求是文件名/目录名的子串（`任海月、单勇` → `..._任海月.pdf`）
- 收紧：页码必须命中，且引文必须在那一页上找到；不跨页凑
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

PAGE_MARK = re.compile(r"<!--\s*Page\s+(\d+)\s*-->")
WS = re.compile(r"\s+")
ELLIPSIS = re.compile(r"…+|⋯+|\.{3,}")
# 引号字形不是内容：原文用 “”，笔记里可能写成 "" 或 ''，不该因此判错
QUOTE_CHARS = "\"'“”‘’「」『』"


@dataclass
class Paper:
    dir: Path
    title: str
    source_pdf: str


@dataclass
class Lookup:
    page: int
    ok: bool
    reason: str = ""


def squash(text: str) -> str:
    return WS.sub("", text).translate({ord(c): None for c in QUOTE_CHARS})


def contains(haystack: str, needle: str) -> bool:
    """节略引文（用 ……）按片段顺序匹配；任一段找不到就算不成立。"""

    parts = [p for p in ELLIPSIS.split(needle) if p]
    if not parts:
        return False
    pos = 0
    for part in parts:
        index = haystack.find(part, pos)
        if index < 0:
            return False
        pos = index + len(part)
    return True


def pages_of(text: str) -> list[tuple[int, str]]:
    """按 `<!-- Page N -->` 切页，返回 [(页号, 该页文本)]。"""

    marks = list(PAGE_MARK.finditer(text))
    out: list[tuple[int, str]] = []
    for i, mark in enumerate(marks):
        end = marks[i + 1].start() if i + 1 < len(marks) else len(text)
        out.append((int(mark.group(1)), text[mark.end() : end]))
    return out


def load_paper(paper_dir: Path) -> Paper:
    meta = paper_dir / "meta.md"
    title, source = paper_dir.name, ""
    if meta.is_file():
        for line in meta.read_text(encoding="utf-8").splitlines():
            key, _, value = line.partition(":")
            value = value.strip().strip('"')
            if key.strip() == "title" and value:
                title = value
            elif key.strip() == "source_pdf":
                source = value
    return Paper(dir=paper_dir, title=title, source_pdf=Path(source).name if source else "")


def resolve(library: Path, source: str) -> Paper | None:
    """把证据里的 `来源` 解析到 papers/ 下的某一篇。"""

    papers_dir = library / "papers"
    if not papers_dir.is_dir():
        return None
    tokens = [t for t in re.split(r"[、，,;；/\s]+", source) if len(t) >= 2]
    if not tokens:
        return None

    for paper in sorted(papers_dir.iterdir()):
        if not paper.is_dir() or not (paper / "text.md").is_file():
            continue
        hay = f"{paper.name} {load_paper(paper).source_pdf}"
        if all(token in hay for token in tokens):
            return load_paper(paper)
    # 退一步：任一 token 命中（作者顺序与文件名顺序可能不一致）
    for paper in sorted(papers_dir.iterdir()):
        if not paper.is_dir() or not (paper / "text.md").is_file():
            continue
        hay = f"{paper.name} {load_paper(paper).source_pdf}"
        if any(token in hay for token in tokens):
            return load_paper(paper)
    return None


def verify_any(library: Path, page: str, quote: str) -> Lookup:
    """来源不明（如 matrix.md）时，在整个库里找这句话。"""

    match = re.search(r"(\d+)", page)
    if not match:
        return Lookup(0, False, f"页码无法解析：{page}")
    want = int(match.group(1))
    needle = squash(quote)
    papers_dir = library / "papers"
    if not papers_dir.is_dir():
        return Lookup(0, False, f"{papers_dir} 不存在")
    for paper in sorted(papers_dir.glob("*/text.md")):
        body = next((b for n, b in pages_of(paper.read_text(encoding="utf-8")) if n == want), "")
        if body and contains(squash(body), needle):
            return Lookup(want, True)
    return Lookup(want, False, f"全库 {page} 都找不到这句原文")


def verify(library: Path, source: str, page: str, quote: str) -> Lookup:
    """核对一条证据。page 形如 `Page 8`。"""

    paper = resolve(library, source)
    if paper is None:
        return Lookup(0, False, f"在 {library}/papers 里找不到来源「{source}」")

    match = re.search(r"(\d+)", page)
    if not match:
        return Lookup(0, False, f"页码无法解析：{page}")
    want = int(match.group(1))

    text = (paper.dir / "text.md").read_text(encoding="utf-8")
    needle = squash(quote)
    found = [(n, body) for n, body in pages_of(text) if contains(squash(body), needle)]
    if want in [n for n, _ in found]:
        return Lookup(want, True)
    if found:
        elsewhere = "、".join(f"Page {n}" for n, _ in found)
        return Lookup(want, False, f"引文在 {elsewhere}，不在 {page}")
    return Lookup(want, False, f"在《{paper.title}》全文里找不到这句原文")
