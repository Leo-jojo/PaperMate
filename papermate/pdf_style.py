"""样例刊文 / 渲染后 PDF 的版式探针（只量，不判断）。

模型从 `text.md` 里看不见字体、字号、行距；`papermate style <sample.pdf>`
把这些量出来，供模型对照稿约/样例，也供 `docx check --pdf` 核对页数与脚注编号。

页面边距是由正文行包围盒**推算**的（`≈`），不是读 PDF 内部结构——PDF 里没有
"页边距"这个对象。要精确值以 Word/WPS 里的页面设置或 docx outline 为准。
"""

from __future__ import annotations

from collections import Counter
from pathlib import Path

import pymupdf

PT_TO_CM = 2.54 / 72.0


def _round1(x: float) -> float:
    return round(x + 1e-9, 1)


def style_probe(path: Path | str) -> dict:
    path = Path(path)
    doc = pymupdf.open(path)
    pages = len(doc)
    first = doc[0]
    page_w_cm = _round1(first.rect.width * PT_TO_CM)
    page_h_cm = _round1(first.rect.height * PT_TO_CM)

    font_chars: Counter[tuple[str, float]] = Counter()
    size_chars: Counter[float] = Counter()
    spans: list[dict] = []
    pages_text: list[str] = []
    raw_spans: list[dict] = []

    for pno, page in enumerate(doc, 1):
        pages_text.append(page.get_text())
        data = page.get_text("rawdict")
        for block in data.get("blocks", []):
            if block.get("type") != 0:
                continue
            for line in block.get("lines", []):
                for span in line.get("spans", []):
                    chars_data = span.get("chars", [])
                    text = "".join(ch.get("c", "") for ch in chars_data)
                    chars = len(text.replace(" ", "").replace("\u3000", ""))
                    if not chars:
                        continue
                    # PDF 可能带文字矩阵缩放（字号 Tf 报 2 倍）；用 CJK 字形的实际宽度还原
                    # 有效字号（汉字在字面里是方形，字宽 ≈ 字号）。
                    cjk_widths = [
                        ch["bbox"][2] - ch["bbox"][0]
                        for ch in chars_data
                        if "\u4e00" <= ch.get("c", "") <= "\u9fff"
                    ]
                    cjk_eff = None
                    if cjk_widths:
                        widths = sorted(cjk_widths)
                        cjk_eff = widths[len(widths) // 2]
                    raw_spans.append(
                        {
                            "page": pno,
                            "font": span.get("font", ""),
                            "chars": chars,
                            "raw_size": float(span.get("size", 0.0)),
                            "cjk_eff": cjk_eff,
                            "x0": span["bbox"][0],
                            "y0": span["bbox"][1],
                            "x1": span["bbox"][2],
                            "y1": span["bbox"][3],
                        }
                    )

    # 非 CJK span（西文/数字）没有字形宽度可量，用全局缩放比修正
    ratios = [
        s["cjk_eff"] / s["raw_size"]
        for s in raw_spans
        if s["cjk_eff"] and s["raw_size"] > 0
    ]
    scale = sorted(ratios)[len(ratios) // 2] if ratios else 1.0
    for s in raw_spans:
        size = round(s["cjk_eff"] if s["cjk_eff"] else s["raw_size"] * scale, 1)
        font = s["font"]
        font_chars[(font, size)] += s["chars"]
        size_chars[size] += s["chars"]
        spans.append(
            {
                "page": s["page"],
                "font": font,
                "size": size,
                "chars": s["chars"],
                "x0": s["x0"],
                "y0": s["y0"],
                "x1": s["x1"],
                "y1": s["y1"],
            }
        )

    body_size = size_chars.most_common(1)[0][0] if size_chars else 0.0
    body_font = (
        font_chars.most_common(1)[0][0][0] if font_chars else ""
    )

    # 用正文行（字号 == 正文主字号）的外接框推算版心边距
    body_spans = [s for s in spans if abs(s["size"] - body_size) < 0.15]
    margins = None
    if body_spans:
        left = min(s["x0"] for s in body_spans) * PT_TO_CM
        right = first.rect.width * PT_TO_CM - max(s["x1"] for s in body_spans) * PT_TO_CM
        top = min(s["y0"] for s in body_spans) * PT_TO_CM
        bottom = first.rect.height * PT_TO_CM - max(s["y1"] for s in body_spans) * PT_TO_CM
        margins = {
            "left": _round1(max(left, 0.0)),
            "right": _round1(max(right, 0.0)),
            "top": _round1(max(top, 0.0)),
            "bottom": _round1(max(bottom, 0.0)),
        }

    fonts = [
        {"font": font, "size": size, "chars": chars}
        for (font, size), chars in font_chars.most_common(12)
    ]
    sizes = [
        {"size": size, "chars": chars} for size, chars in size_chars.most_common(8)
    ]
    return {
        "path": str(path),
        "pages": pages,
        "page_size_cm": [page_w_cm, page_h_cm],
        "body_font": body_font,
        "body_size": body_size,
        "fonts": fonts,
        "sizes": sizes,
        "margins_estimated_cm": margins,
        "pages_text": pages_text,
    }


def render_style_markdown(data: dict) -> str:
    w, h = data["page_size_cm"]
    lines = [
        f"# style  {Path(data['path']).name}",
        "",
        f"- 页数 {data['pages']}",
        f"- 页面 {w} x {h} cm",
        f"- 正文主字号 {data['body_size']} pt / 主字体 {data['body_font']}",
    ]
    m = data.get("margins_estimated_cm")
    if m:
        lines.append(
            f"- 版心边距（按正文行推算，≈）上 {m['top']} / 下 {m['bottom']} / 左 {m['left']} / 右 {m['right']} cm"
        )
    lines += ["", "## 字体 / 字号（按字符数）", ""]
    lines.append("| 字体 | 字号 | 字符数 |")
    lines.append("|---|---|---|")
    for f in data["fonts"]:
        lines.append(f"| {f['font']} | {f['size']} | {f['chars']} |")
    lines.append("")
    lines.append("## 字号分布")
    for s in data["sizes"]:
        lines.append(f"- {s['size']} pt：{s['chars']} 字符")
    lines.append("")
    return "\n".join(lines)
