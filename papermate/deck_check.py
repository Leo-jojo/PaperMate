"""deck 校验：文字规则 + 溢出估算。

任一条 FAIL 都应阻断构建（`deck build` 直接拒绝）。
WARN 只提示，不阻断。
"""

from __future__ import annotations

from pathlib import Path

from . import deck_theme as theme
from .crop import crop_png, lookup, page_number
from .deck_spec import (
    EVIDENCE_REQUIRED,
    PAGE_RE,
    UNFINISHED,
    Deck,
    Problem,
    Slide,
)
from .textwidth import fullwidth_len, wrap_lines
from .verify import verify


def check_deck(deck: Deck) -> list[Problem]:
    problems: list[Problem] = []

    if not deck.slides:
        problems.append(Problem("FAIL", "文件", "deck 里没有任何 `## ` 页"))
        return problems

    first = deck.slides[0]
    if first.layout != "title":
        problems.append(
            Problem("FAIL", first.where, f"第 1 页必须是 {{layout=title}}，实际是 `{first.layout}`")
        )
    titles = [s for s in deck.slides if s.layout == "title"]
    if len(titles) > 1:
        extra = "、".join(str(s.index) for s in titles[1:])
        problems.append(Problem("FAIL", "文件", f"只能有一个封面页，多出：第 {extra} 页"))

    for slide in deck.slides:
        problems.extend(_check_slide(slide))

    if len(deck.slides) < 8:
        problems.append(
            Problem("WARN", "文件", f"只有 {len(deck.slides)} 页，组会汇报通常 8–18 页")
        )
    elif len(deck.slides) > 18:
        problems.append(
            Problem("WARN", "文件", f"共 {len(deck.slides)} 页，超过 18 页，考虑拆分")
        )

    problems.extend(_check_overflow(deck))
    return problems


def _check_slide(slide: Slide) -> list[Problem]:
    problems: list[Problem] = []

    if not slide.title:
        problems.append(Problem("FAIL", slide.where, "缺少标题"))
    elif fullwidth_len(slide.title) > theme.TITLE_MAX:
        problems.append(
            Problem(
                "FAIL",
                slide.where,
                f"标题 {fullwidth_len(slide.title):.0f} 字，超过 {theme.TITLE_MAX} 字上限：{slide.title}",
            )
        )

    if slide.layout in {"claim", "bullets"}:
        if len(slide.bullets) < theme.BULLETS_MIN:
            problems.append(
                Problem(
                    "FAIL",
                    slide.where,
                    f"`{slide.layout}` 需要 {theme.BULLETS_MIN}–{theme.BULLETS_MAX} 条 bullet，实际 {len(slide.bullets)} 条",
                )
            )
        elif len(slide.bullets) > theme.BULLETS_MAX:
            problems.append(
                Problem(
                    "FAIL",
                    slide.where,
                    f"`{slide.layout}` 最多 {theme.BULLETS_MAX} 条 bullet，实际 {len(slide.bullets)} 条",
                )
            )
        if slide.layout == "claim" and not slide.quote:
            problems.append(Problem("FAIL", slide.where, "`claim` 页需要一句 `> ` 引文作为核心判断"))

    if slide.layout == "timeline" and len(slide.bullets) < 2:
        problems.append(Problem("FAIL", slide.where, "`timeline` 至少需要 2 个步骤"))

    if slide.layout == "comparison" and not slide.table:
        problems.append(Problem("FAIL", slide.where, "`comparison` 页需要一张 Markdown 表格"))
    if slide.layout == "quote" and not slide.quote:
        problems.append(Problem("FAIL", slide.where, "`quote` 页需要 `> ` 原文"))

    if slide.layout == "figure":
        if len(slide.figures) != 1:
            problems.append(
                Problem("FAIL", slide.where, f"`figure` 页需要且只需要 1 个 `图：` 条目，实际 {len(slide.figures)} 个")
            )
    elif slide.figures:
        problems.append(
            Problem("FAIL", slide.where, f"`{slide.layout}` 页不能有 `图：` 块（只有 `figure` 版式会渲染它）")
        )

    for i, figure in enumerate(slide.figures):
        if not figure.source:
            problems.append(Problem("FAIL", slide.where, f"figures[{i}] 缺少来源"))
        if not PAGE_RE.match(figure.page):
            problems.append(
                Problem("FAIL", slide.where, f"figures[{i}] 页码格式应为 `Page N`，实际 `{figure.page}`")
            )
        if not figure.caption:
            problems.append(Problem("FAIL", slide.where, f"figures[{i}] 缺少图注"))

    for i, bullet in enumerate(slide.bullets):
        if fullwidth_len(bullet) > theme.BULLET_MAX:
            problems.append(
                Problem(
                    "FAIL",
                    slide.where,
                    f"bullets[{i}] 有 {fullwidth_len(bullet):.0f} 字，超过 {theme.BULLET_MAX} 字：{bullet}",
                )
            )

    if slide.layout in EVIDENCE_REQUIRED and not slide.evidence:
        problems.append(
            Problem("FAIL", slide.where, f"`{slide.layout}` 页至少需要 1 条证据（`证据：` 块）")
        )

    for i, item in enumerate(slide.evidence):
        if not item.source:
            problems.append(Problem("FAIL", slide.where, f"evidence[{i}] 缺少来源"))
        if not PAGE_RE.match(item.page):
            problems.append(
                Problem(
                    "FAIL",
                    slide.where,
                    f"evidence[{i}] 页码格式应为 `Page N`，实际 `{item.page}`",
                )
            )
        if not item.quote:
            problems.append(Problem("FAIL", slide.where, f"evidence[{i}] 缺少原文短句"))

    if not slide.notes:
        problems.append(Problem("WARN", slide.where, "缺少 `### 讲稿`（演讲者备注）"))

    problems.extend(_check_unfinished(slide))
    return problems


def _check_unfinished(slide: Slide) -> list[Problem]:
    """「原文未提及」「页码待核」等未完成标记一律阻断。"""

    problems: list[Problem] = []
    fields: list[tuple[str, str]] = [("标题", slide.title), ("引文", slide.quote)]
    fields += [(f"bullets[{i}]", b) for i, b in enumerate(slide.bullets)]
    fields += [(f"evidence[{i}].page", e.page) for i, e in enumerate(slide.evidence)]
    fields += [(f"evidence[{i}].quote", e.quote) for i, e in enumerate(slide.evidence)]

    fields += [(f"figures[{i}].caption", f.caption) for i, f in enumerate(slide.figures)]

    for name, text in fields:
        hit = next((m for m in UNFINISHED if m in text), None)
        if hit:
            problems.append(
                Problem(
                    "FAIL",
                    slide.where,
                    f"{name} 含未完成标记「{hit}」，回原 PDF 核对后再构建：{text[:24]}",
                )
            )
    return problems


def _check_overflow(deck: Deck) -> list[Problem]:
    problems: list[Problem] = []
    for slide in deck.slides:
        layout = theme.LAYOUTS.get(slide.layout)
        if layout is None:
            continue
        for b in layout.boxes:
            text = _field_text(deck, slide, b.name)
            if not text:
                continue
            if b.name == "table":
                need = _table_height(slide, b)
            else:
                need = _text_height(text, b.w, b.size)
            if need > b.h + 0.5:
                problems.append(
                    Problem(
                        "FAIL",
                        slide.where,
                        f"字段 `{b.name}` 溢出：需要 {need:.0f}pt，可用 {b.h:.0f}pt",
                    )
                )

        if slide.layout == "title":
            continue
        if len(slide.evidence) > theme.EVIDENCE_MAX:
            problems.append(
                Problem(
                    "FAIL",
                    slide.where,
                    f"证据 {len(slide.evidence)} 条，超过 {theme.EVIDENCE_MAX} 条上限（挤不下，合并或拆页）",
                )
            )
        # 渲染时是「来源 · 页码 · 原文」各占一行，必须按整行算，只算来源会低估
        lines = [
            f"{e.source} · {e.page} · {e.quote}" for e in slide.evidence
        ]
        if lines:
            need = _text_height("\n".join(lines), theme.EVIDENCE.w, theme.EVIDENCE.size)
            if need > theme.EVIDENCE.h + 0.5:
                problems.append(
                    Problem(
                        "FAIL",
                        slide.where,
                        f"证据区溢出：需要 {need:.0f}pt，可用 {theme.EVIDENCE.h:.0f}pt",
                    )
                )
    return problems


def _field_text(deck: Deck, slide: Slide, name: str) -> str:
    if name == "title":
        return slide.title
    if name == "subtitle":
        return deck.front.subtitle
    if name == "byline":
        return " · ".join(x for x in (deck.front.author, deck.front.date) if x)
    if name == "quote":
        return slide.quote
    if name == "bullets":
        return "\n".join(slide.bullets)
    if name == "source":
        return _source_line(slide)
    if name == "caption" and slide.figures:
        first = slide.figures[0]
        return f"{first.caption}（{first.source}，{first.page}）"
    return ""


def _source_line(slide: Slide) -> str:
    if not slide.evidence:
        return ""
    first = slide.evidence[0]
    return f"—— {first.source}，{first.page}"


def _text_height(text: str, width: float, size: float) -> float:
    return sum(
        wrap_lines(par, width, size) * size * 1.4 for par in text.split("\n") if par
    )


def _table_height(slide: Slide, b: theme.Box) -> float:
    rows = slide.table or []
    if not rows:
        return 0.0
    cols = max(len(r) for r in rows)
    col_w = b.w / max(1, cols)
    pad = 4.0
    total = 0.0
    for row in rows:
        lines = 1
        for cell in row:
            lines = max(lines, wrap_lines(cell, col_w - 2 * pad, b.size))
        total += lines * b.size * 1.4 + 2 * pad
    return total


def check_evidence(deck: Deck, library: Path) -> list[Problem]:
    """把证据回查到 `text.md`：这句原文确实在那一页上吗？"""

    problems: list[Problem] = []
    for slide in deck.slides:
        for i, item in enumerate(slide.evidence):
            if not (item.source and item.quote and PAGE_RE.match(item.page)):
                continue  # 格式问题由 _check_slide 报，别重复
            lookup = verify(library, item.source, item.page, item.quote)
            if not lookup.ok:
                problems.append(
                    Problem("FAIL", slide.where, f"evidence[{i}] 引用核对失败：{lookup.reason}")
                )
    return problems


def check_figures(deck: Deck, library: Path) -> list[Problem]:
    """核对每页图：该页在 pages.json 里确实有这张图，且有可用的图体区域。"""

    from .verify import resolve

    problems: list[Problem] = []
    for slide in deck.slides:
        for i, figure in enumerate(slide.figures):
            if not (figure.source and figure.caption):
                continue
            paper = resolve(library, figure.source)
            if paper is None:
                problems.append(
                    Problem("FAIL", slide.where, f"figures[{i}] 在库里找不到来源「{figure.source}」")
                )
                continue
            page = page_number(figure.page)
            if page is None:
                continue  # 页码格式由 _check_slide 报
            bbox = lookup(paper.dir, page, figure.caption)
            if bbox is None:
                problems.append(
                    Problem(
                        "FAIL",
                        slide.where,
                        f"figures[{i}] 《{paper.title}》Page {page} 找不到这张图（图注与 pages.json 不一致）",
                    )
                )
            elif crop_png(paper.dir / "source.pdf", page, bbox) is None:
                problems.append(
                    Problem(
                        "WARN",
                        slide.where,
                        f"figures[{i}] Page {page} 无可用的图像层，构建时会放占位框",
                    )
                )
    return problems


def summarize(problems: list[Problem]) -> str:
    fails = sum(1 for p in problems if p.level == "FAIL")
    warns = sum(1 for p in problems if p.level == "WARN")
    if not fails and not warns:
        return "OK"
    return f"FAIL={fails} WARN={warns}"
