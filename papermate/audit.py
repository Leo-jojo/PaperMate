"""审计库里的引用断言：凡是「"引文"（Page N）」都要能在 text.md 的第 N 页找到。

只查**紧跟页码的引文**——这类文字明确声称"这句话在第 N 页"，是硬断言。
正文里成对出现、没有页码的引号（术语加引号、比喻加引号）不在此列。

不判断内容对不对，只判断能不能对上原文。
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from .verify import verify, verify_any

# "引文"（Page 3） / 「引文」(Page 3-4) / “引文”（Page 3）
# 开闭引号必须同种，否则 "A" 的收尾引号会被当下一段的开头，跨单元格吞掉内容
PATTERN = re.compile(
    r'(?:"(?P<ascii>[^"\n]{6,160})"'
    r"|“(?P<cjk>[^”\n]{6,160})”"
    r"|「(?P<jp>[^」\n]{6,160})」)"
    r"\s*[（(]\s*Page\s*(\d+)(?:\s*[–\-—~]\s*(\d+))?\s*[）)]"
)

TARGETS = ("brief.md", "critique.md", "notes.md", "state.md")


@dataclass
class Finding:
    file: Path
    line: int
    page: str
    quote: str
    reason: str


def files_to_scan(library: Path) -> list[Path]:
    out: list[Path] = []
    for paper in sorted((library / "papers").glob("*/")):
        for name in TARGETS:
            path = paper / name
            if path.is_file():
                out.append(path)
    for extra in ("matrix/matrix.md",):
        path = library / extra
        if path.is_file():
            out.append(path)
    return out


def scan(library: Path, limit: int = 0) -> tuple[int, list[Finding]]:
    """返回 (检查的断言数, 失败的断言)。"""

    checked = 0
    findings: list[Finding] = []

    for path in files_to_scan(library):
        source = _source_of(path, library)
        any_paper = source == "matrix"
        for line_no, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            for match in PATTERN.finditer(line):
                quote = match.group("ascii") or match.group("cjk") or match.group("jp") or ""
                lo, hi = match.group(4), match.group(5)
                checked += 1
                if limit and checked > limit:
                    return checked, findings
                pages = range(int(lo), int(hi or lo) + 1)
                reasons = []
                for page in pages:
                    lookup = (
                        verify_any(library, f"Page {page}", quote)
                        if any_paper
                        else verify(library, source, f"Page {page}", quote)
                    )
                    if lookup.ok:
                        break
                    reasons.append(lookup.reason)
                else:
                    findings.append(
                        Finding(path, line_no, f"Page {lo}{'-' + hi if hi else ''}", quote,
                                next((r for r in reasons if r), "未知"))
                    )
    return checked, findings


def _source_of(path: Path, library: Path) -> str:
    """把文件路径还原成 verify 能解析的来源串（优先用 source_pdf 里的作者名）。"""

    if path.parent.name == "matrix":
        return "matrix"
    meta = path.parent / "meta.md"
    title = path.parent.name
    if meta.is_file():
        for line in meta.read_text(encoding="utf-8").splitlines():
            if line.startswith("source_pdf:"):
                name = Path(line.split(":", 1)[1].strip().strip('"')).name
                if name:
                    return name
    return title
