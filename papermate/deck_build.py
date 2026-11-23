"""把校验通过的 Deck 渲染成可编辑 PPTX（不调用任何模型）。

版式几何全部来自 `deck_theme`，与校验器共用；这里只负责"摆上去"。
所有对象都是 PowerPoint 原生对象（文本框 / 表格 / 备注），不截图、不转图片。
"""

from __future__ import annotations

from pathlib import Path

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.dml import MSO_LINE_DASH_STYLE
from pptx.enum.shapes import MSO_CONNECTOR, MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.util import Pt

from . import deck_theme as theme
from .crop import crop_png, lookup, page_number, png_size
from .deck_spec import Deck, Figure, Slide

INK = RGBColor(0x1B, 0x1F, 0x24)
ACCENT = RGBColor(0x1F, 0x3A, 0x5F)
MUTED = RGBColor(0x6B, 0x72, 0x80)
RULE = RGBColor(0xD0, 0xD5, 0xDD)
PAPER = RGBColor(0xFF, 0xFF, 0xFF)
BAND = RGBColor(0xF4, 0xF6, 0xF8)


def build_deck(deck: Deck, out: Path, library: Path | None = None) -> Path:
    prs = Presentation()
    prs.slide_width = Pt(theme.PAGE_W)
    prs.slide_height = Pt(theme.PAGE_H)
    blank = prs.slide_layouts[6]

    total = len(deck.slides)
    for index, slide in enumerate(deck.slides, 1):
        page = prs.slides.add_slide(blank)
        _render_slide(page, deck, slide, index, total, library)
        frame = page.notes_slide.notes_text_frame
        if frame is not None and slide.notes:
            frame.text = slide.notes

    out.parent.mkdir(parents=True, exist_ok=True)
    prs.save(str(out))
    return out


def _render_slide(
    page, deck: Deck, slide: Slide, index: int, total: int, library: Path | None
) -> None:
    if slide.layout == "title":
        _text(page, theme.TITLE, slide.title, size=theme.TITLE.size, bold=True,
              color=ACCENT, align=PP_ALIGN.CENTER)
        if deck.front.subtitle:
            _text(page, theme.SUBTITLE, deck.front.subtitle, size=theme.SUBTITLE.size,
                  color=INK, align=PP_ALIGN.CENTER)
        byline = " · ".join(x for x in (deck.front.author, deck.front.date) if x)
        if byline:
            _text(page, theme.BYLINE, byline, size=theme.BYLINE.size, color=MUTED,
                  align=PP_ALIGN.CENTER)
    else:
        _text(page, theme.HEAD, slide.title, size=theme.HEAD.size, bold=True, color=ACCENT)
        _hline(page, theme.HEAD.y + theme.HEAD.h + 4, RULE)

        if slide.layout == "section":
            _text(page, theme.box("section", "quote"), slide.quote, size=18, color=INK)
        elif slide.layout == "claim":
            _text(page, theme.LEAD, slide.quote, size=theme.LEAD.size, bold=True, color=INK)
            _bullets(page, theme.BODY_LOW, slide.bullets)
        elif slide.layout == "bullets":
            _bullets(page, theme.BODY, slide.bullets, ordered=slide.ordered)
        elif slide.layout == "quote":
            _text(page, theme.QUOTE_MAIN, slide.quote, size=theme.QUOTE_MAIN.size, color=INK)
            _text(page, theme.box("quote", "source"), _source_line(slide), size=14,
                  color=MUTED, align=PP_ALIGN.RIGHT)
        elif slide.layout == "comparison":
            _table(page, theme.TABLE, slide.table or [])
        elif slide.layout == "timeline":
            _timeline(page, theme.STEPS, slide.bullets)
        elif slide.layout == "figure" and slide.figures:
            _figure(page, slide.figures[0], library)

        _evidence(page, slide)
    _footer(page, deck, index, total)


def _text_box(page, box: theme.Box, size: float | None = None):
    shape = page.shapes.add_textbox(Pt(box.x), Pt(box.y), Pt(box.w), Pt(box.h))
    frame = shape.text_frame
    frame.word_wrap = True
    frame.vertical_anchor = MSO_ANCHOR.TOP
    frame.margin_left = 0
    frame.margin_right = 0
    frame.margin_top = 0
    frame.margin_bottom = 0
    return frame


def _text(page, box, text: str, *, size: float, bold=False, color=INK,
          align=PP_ALIGN.LEFT) -> None:
    if not text:
        return
    frame = _text_box(page, box)
    lines = text.split("\n")
    for i, line in enumerate(lines):
        para = frame.paragraphs[0] if i == 0 else frame.add_paragraph()
        para.alignment = align
        para.line_spacing = 1.4
        run = para.add_run()
        run.text = line
        _font(run, size, bold, color)


def _bullets(page, box, items: list[str], ordered: bool = False) -> None:
    if not items:
        return
    frame = _text_box(page, box)
    for i, item in enumerate(items):
        para = frame.paragraphs[0] if i == 0 else frame.add_paragraph()
        para.line_spacing = 1.5
        para.space_after = Pt(6)
        run = para.add_run()
        run.text = f"{i + 1}. {item}" if ordered else item
        _font(run, box.size, False, INK)
        if not ordered:
            _set_bullet(para, "▪", ACCENT)


def _timeline(page, box, items: list[str]) -> None:
    if not items:
        return
    n = len(items)
    gap = 16.0
    col_w = (box.w - gap * (n - 1)) / n
    for i, item in enumerate(items):
        x = box.x + i * (col_w + gap)
        card = page.shapes.add_shape(
            MSO_SHAPE.ROUNDED_RECTANGLE, Pt(x), Pt(box.y), Pt(col_w), Pt(box.h)
        )
        card.fill.solid()
        card.fill.fore_color.rgb = BAND
        card.line.color.rgb = RULE
        card.line.width = Pt(0.75)
        card.shadow.inherit = False
        frame = card.text_frame
        frame.word_wrap = True
        frame.margin_left = Pt(10)
        frame.margin_right = Pt(10)
        frame.margin_top = Pt(8)
        frame.paragraphs[0].alignment = PP_ALIGN.LEFT
        step = frame.paragraphs[0].add_run()
        step.text = f"{i + 1}"
        _font(step, 22, True, ACCENT)
        para = frame.add_paragraph()
        para.space_before = Pt(4)
        para.line_spacing = 1.4
        run = para.add_run()
        run.text = item
        _font(run, 14, False, INK)


def _table(page, box, rows: list[list[str]]) -> None:
    if not rows:
        return
    cols = max(len(r) for r in rows)
    shape = page.shapes.add_table(len(rows), cols, Pt(box.x), Pt(box.y), Pt(box.w), Pt(box.h))
    table = shape.table
    table.first_row = True
    table.horz_banding = False

    col_w = box.w / cols
    for c in range(cols):
        table.columns[c].width = Pt(col_w)
    row_h = min(box.h, max(28.0, box.h / len(rows)))
    for r in range(len(rows)):
        table.rows[r].height = Pt(row_h)

    for r, row in enumerate(rows):
        for c in range(cols):
            cell = table.cell(r, c)
            text = row[c] if c < len(row) else ""
            cell.margin_left = Pt(8)
            cell.margin_right = Pt(8)
            cell.margin_top = Pt(4)
            cell.margin_bottom = Pt(4)
            cell.vertical_anchor = MSO_ANCHOR.MIDDLE
            cell.fill.solid()
            cell.fill.fore_color.rgb = ACCENT if r == 0 else (PAPER if r % 2 else BAND)
            frame = cell.text_frame
            frame.word_wrap = True
            para = frame.paragraphs[0]
            para.line_spacing = 1.2
            run = para.add_run()
            run.text = text
            _font(run, box.size, r == 0, PAPER if r == 0 else INK)
            _cell_rule(cell, "lnB", RULE)


def _figure(page, figure: Figure, library: Path | None) -> None:
    """有 bbox 就贴真图，没有就放占位框——不拿"看起来像图"的区域充数。"""

    box = theme.FIG_AREA
    png = _figure_png(figure, library)
    if png:
        _picture(page, box, png)
    else:
        card = page.shapes.add_shape(
            MSO_SHAPE.ROUNDED_RECTANGLE, Pt(box.x), Pt(box.y), Pt(box.w), Pt(box.h)
        )
        card.fill.solid()
        card.fill.fore_color.rgb = BAND
        card.line.color.rgb = RULE
        card.line.width = Pt(0.75)
        card.line.dash_style = MSO_LINE_DASH_STYLE.DASH
        card.shadow.inherit = False
        frame = card.text_frame
        frame.word_wrap = True
        frame.vertical_anchor = MSO_ANCHOR.MIDDLE
        frame.paragraphs[0].alignment = PP_ALIGN.CENTER
        run = frame.paragraphs[0].add_run()
        run.text = "该页无可用的图像层\n需回原 PDF 核对"
        _font(run, 14, False, MUTED)

    caption = f"{figure.caption}（{figure.source}，{figure.page}）"
    _text(page, theme.CAPTION, caption, size=theme.CAPTION.size, color=MUTED)


def _figure_png(figure: Figure, library: Path | None) -> bytes | None:
    if library is None:
        return None
    from .verify import resolve

    paper = resolve(library, figure.source)
    if paper is None:
        return None
    page = page_number(figure.page)
    if page is None:
        return None
    bbox = lookup(paper.dir, page, figure.caption)
    if bbox is None:
        return None
    return crop_png(paper.dir / "source.pdf", page, bbox)


def _picture(page, box, png: bytes) -> None:
    """等比缩放进 box 并居中。"""

    width_px, height_px = png_size(png)
    if not width_px or not height_px:
        return
    ratio = height_px / width_px
    width = box.w
    height = width * ratio
    if height > box.h:
        height = box.h
        width = height / ratio
    left = box.x + (box.w - width) / 2
    top = box.y + (box.h - height) / 2
    from io import BytesIO

    page.shapes.add_picture(BytesIO(png), Pt(left), Pt(top), Pt(width), Pt(height))


def _evidence(page, slide: Slide) -> None:
    if not slide.evidence:
        return
    frame = _text_box(page, theme.EVIDENCE)
    for i, item in enumerate(slide.evidence):
        para = frame.paragraphs[0] if i == 0 else frame.add_paragraph()
        para.line_spacing = 1.2
        run = para.add_run()
        run.text = f"{item.source} · {item.page} · {item.quote}"
        _font(run, theme.EVIDENCE.size, False, MUTED)


def _footer(page, deck: Deck, index: int, total: int) -> None:
    frame = _text_box(
        page,
        theme.Box("footer", theme.MARGIN_L, theme.FOOTER_Y, theme.CONTENT_W, theme.FOOTER_H,
                  theme.FOOTER_SIZE),
    )
    para = frame.paragraphs[0]
    para.alignment = PP_ALIGN.RIGHT
    short = deck.front.title if len(deck.front.title) <= 16 else deck.front.title[:16] + "…"
    run = para.add_run()
    run.text = f"{short}  ·  {index}/{total}  ·  PaperMate"
    _font(run, theme.FOOTER_SIZE, False, MUTED)


def _source_line(slide: Slide) -> str:
    if not slide.evidence:
        return ""
    first = slide.evidence[0]
    return f"—— {first.source}，{first.page}"


def _font(run, size: float, bold: bool, color: RGBColor) -> None:
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.color.rgb = color
    run.font.name = theme.FONT
    _set_east_asian(run, theme.FONT)


def _set_east_asian(run, typeface: str) -> None:
    """python-pptx 只写 `a:latin`；中文需要 `a:ea` 才不会退化成宋体。"""

    rPr = run._r.get_or_add_rPr()
    ea = rPr.find(qn("a:ea"))
    if ea is None:
        ea = rPr.makeelement(qn("a:ea"), {})
        latin = rPr.find(qn("a:latin"))
        if latin is not None:
            latin.addnext(ea)
        else:
            rPr.append(ea)
    ea.set("typeface", typeface)


def _set_bullet(para, char: str, color: RGBColor) -> None:
    pPr = para._p.get_or_add_pPr()
    bu_clr = pPr.makeelement(qn("a:buClr"), {})
    srgb = bu_clr.makeelement(qn("a:srgbClr"), {"val": str(color)})
    bu_clr.append(srgb)
    bu_font = pPr.makeelement(qn("a:buFont"), {"typeface": "Arial"})
    bu_char = pPr.makeelement(qn("a:buChar"), {"char": char})
    pPr.append(bu_clr)
    pPr.append(bu_font)
    pPr.append(bu_char)
    pPr.set("marL", str(14 * 12700))
    pPr.set("indent", str(-14 * 12700))


def _hline(page, y: float, color: RGBColor, width: float = 1.0) -> None:
    line = page.shapes.add_connector(
        MSO_CONNECTOR.STRAIGHT, Pt(theme.MARGIN_L), Pt(y), Pt(theme.PAGE_W - theme.MARGIN_R), Pt(y)
    )
    line.line.color.rgb = color
    line.line.width = Pt(width)


def _cell_rule(cell, edge: str, color: RGBColor, width: float = 0.75) -> None:
    tcPr = cell._tc.get_or_add_tcPr()
    tag = qn(f"a:{edge}")
    existing = tcPr.find(tag)
    if existing is not None:
        tcPr.remove(existing)
    ln = tcPr.makeelement(tag, {"w": str(int(width * 12700)), "cap": "flat", "cmpd": "sng", "algn": "ctr"})
    fill = ln.makeelement(qn("a:solidFill"), {})
    srgb = fill.makeelement(qn("a:srgbClr"), {"val": str(color)})
    fill.append(srgb)
    ln.append(fill)
    ln_tags = {qn("a:lnL"), qn("a:lnR"), qn("a:lnT"), qn("a:lnB")}
    pos = sum(1 for child in tcPr if child.tag in ln_tags)
    tcPr.insert(pos, ln)


def validate_pptx(path: Path, expected_slides: int, expected_notes: int) -> list[str]:
    """重新打开产物做结构校验，不信任自己刚写的结果。"""

    problems: list[str] = []
    prs = Presentation(str(path))
    slides = list(prs.slides)
    if len(slides) != expected_slides:
        problems.append(f"slide 数不符：期望 {expected_slides}，实际 {len(slides)}")

    for i, slide in enumerate(slides, 1):
        shapes = list(slide.shapes)
        if not shapes:
            problems.append(f"第 {i} 页没有任何形状")
            continue
        texts = [
            getattr(shape, "text_frame", None)
            for shape in shapes
            if getattr(shape, "has_text_frame", False)
        ]
        if not any(frame is not None and frame.text.strip() for frame in texts):
            problems.append(f"第 {i} 页没有可编辑文本")
        for shape in shapes:
            table = getattr(shape, "table", None)
            if table is not None and len(table.rows) == 0:
                problems.append(f"第 {i} 页表格为空")

    noted = []
    for i, slide in enumerate(slides, 1):
        if not slide.has_notes_slide:
            continue
        frame = slide.notes_slide.notes_text_frame
        if frame is not None and frame.text.strip():
            noted.append(i)
    if len(noted) != expected_notes:
        problems.append(f"演讲者备注数不符：期望 {expected_notes}，实际 {len(noted)}")
    return problems
