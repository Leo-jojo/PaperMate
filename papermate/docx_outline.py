"""把 .docx 的结构倒出来（只量，不判断）。

契约见 `docs/format-md.md`。这是 docx 版的 `text.md`：给模型看"原稿里到底有什么"，
也供 `docx check` 做断言。原则与 `read.py` 相同：**每个结构要么被解析，要么进 `unparsed`，
永不静默丢弃**。
"""

from __future__ import annotations

import hashlib
import re
import zipfile
from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from lxml import etree

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
NS = {"w": W}

ALIGN_NAMES = {
    WD_ALIGN_PARAGRAPH.LEFT: "left",
    WD_ALIGN_PARAGRAPH.CENTER: "center",
    WD_ALIGN_PARAGRAPH.RIGHT: "right",
    WD_ALIGN_PARAGRAPH.JUSTIFY: "justify",
    WD_ALIGN_PARAGRAPH.DISTRIBUTE: "distribute",
}

# 这些结构 outline 目前不解析；出现时记进 unparsed，不静默跳过
UNPARSED_TAGS = [
    ("textbox", "w:txbxContent"),
    ("revision_insert", "w:ins"),
    ("revision_delete", "w:del"),
    ("comment", "w:commentReference"),
    ("math", "m:oMath"),
    ("object", "w:object"),
    ("pict", "w:pict"),
    ("content_control", "w:sdt"),
]


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _style_chain(style):
    seen: set[str] = set()
    while style is not None:
        sid = getattr(style, "style_id", None) or id(style)
        if sid in seen:
            break
        seen.add(sid)
        yield style
        style = style.base_style


def _doc_defaults_element(doc) -> etree._Element | None:
    styles_el = doc.styles.element
    defaults = styles_el.find(qn("w:docDefaults"))
    if defaults is None:
        return None
    rpr_default = defaults.find(qn("w:rPrDefault"))
    if rpr_default is None:
        return None
    return rpr_default.find(qn("w:rPr"))


def _rpr_east_asia(rpr) -> str | None:
    if rpr is None:
        return None
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is None:
        return None
    return rfonts.get(qn("w:eastAsia")) or rfonts.get(qn("w:ascii"))


def _rpr_size(rpr) -> float | None:
    if rpr is None:
        return None
    sz = rpr.find(qn("w:sz"))
    if sz is None:
        return None
    val = sz.get(qn("w:val"))
    if val is None:
        return None
    try:
        return int(val) / 2.0
    except ValueError:
        return None


def _rpr_bold(rpr) -> bool | None:
    if rpr is None:
        return None
    b = rpr.find(qn("w:b"))
    if b is None:
        return None
    val = b.get(qn("w:val"))
    if val is None:
        return True
    return val not in ("0", "false", "off")


def _run_style(run, para, doc, defaults) -> dict:
    """单个 run 的有效字体/字号/加粗（直接格式 → 样式链 → docDefaults）。"""

    rpr = run._element.rPr
    font = _rpr_east_asia(rpr)
    size = _rpr_size(rpr)
    bold = _rpr_bold(rpr)
    for style in _style_chain(para.style):
        srpr = style.element.find(qn("w:rPr"))
        if font is None:
            font = _rpr_east_asia(srpr)
        if size is None:
            size = _rpr_size(srpr)
        if bold is None:
            bold = _rpr_bold(srpr)
    if font is None:
        font = _rpr_east_asia(defaults)
    if size is None:
        size = _rpr_size(defaults)
    if bold is None:
        bold = _rpr_bold(defaults)
    return {
        "font": font or "",
        "size": round(size, 1) if size is not None else 0.0,
        "bold": bool(bold),
    }


def _para_alignment(para) -> str:
    align = para.paragraph_format.alignment
    if align is None:
        for style in _style_chain(para.style):
            align = style.paragraph_format.alignment
            if align is not None:
                break
    if align is None:
        return "left"
    return ALIGN_NAMES.get(align, str(align).lower())


def _para_first_line(para, font_size: float) -> dict:
    value = para.paragraph_format.first_line_indent
    if value is None:
        for style in _style_chain(para.style):
            value = style.paragraph_format.first_line_indent
            if value is not None:
                break
    pt = round(value.pt, 1) if value is not None else 0.0
    chars = round(pt / font_size, 1) if font_size else 0.0
    return {"pt": pt, "chars": chars}


def _para_line_spacing(para) -> float | str:
    value = para.paragraph_format.line_spacing
    if value is None:
        for style in _style_chain(para.style):
            value = style.paragraph_format.line_spacing
            if value is not None:
                break
    if value is None:
        return "single"
    if isinstance(value, float):
        return round(value, 2)
    return f"{round(value.pt, 1)}pt"


def _footnotes(docx_path: Path, custom_ids: set[str]) -> list[dict]:
    with zipfile.ZipFile(docx_path) as z:
        if "word/footnotes.xml" not in z.namelist():
            return []
        root = etree.fromstring(z.read("word/footnotes.xml"))
    notes = []
    for fn in root.findall("w:footnote", NS):
        fid = fn.get(f"{{{W}}}id")
        if fn.get(f"{{{W}}}type"):
            continue  # separator / continuationSeparator，不是正文脚注
        if fid is None or fid.startswith("-"):
            continue
        paragraphs = []
        for p in fn.findall("w:p", NS):
            text = "".join(
                "#" if child.tag == f"{{{W}}}footnoteRef" else (child.text or "")
                for child in p.iter()
            )
            # iter() 会重复取到嵌套节点的文本，改用只取 w:t 的走法
            parts = []
            for node in p.iter():
                if node.tag == f"{{{W}}}footnoteRef":
                    parts.append("#")
                elif node.tag == f"{{{W}}}t":
                    parts.append(node.text or "")
            text = "".join(parts).strip()
            paragraphs.append(text)
        text = " ".join(x for x in paragraphs if x).strip()
        notes.append(
            {
                "id": fid,
                "custom": fid in custom_ids,
                "numbered": "#" in text or fid not in custom_ids,
                "paragraphs": paragraphs,
                "text": text,
            }
        )
    return notes


def _text_with_footnote_refs(p_el) -> tuple[str, list[str]]:
    """段落文本（含 superscript 〔ref〕 里的字面量）+ 引用的脚注 id。"""

    refs: list[str] = []
    parts: list[str] = []
    for node in p_el.iter():
        if node.tag == f"{{{W}}}footnoteReference":
            fid = node.get(f"{{{W}}}id")
            if fid is not None:
                refs.append(fid)
        elif node.tag == f"{{{W}}}t":
            parts.append(node.text or "")
    return "".join(parts), refs


def _run_details(para, doc, defaults) -> list[dict]:
    runs = []
    for run in para.runs:
        text = run.text or ""
        if not text:
            continue
        style = _run_style(run, para, doc, defaults)
        runs.append(
            {
                "text": text,
                "font": style["font"],
                "size": style["size"],
                "bold": style["bold"],
                "superscript": bool(run.font.superscript),
            }
        )
    return runs


def _dominant_style(runs: list[dict]) -> dict:
    """按字符数取主样式（忽略上标脚注号）。"""

    pool = [r for r in runs if not r["superscript"] and r["text"].strip()] or [
        r for r in runs if r["text"].strip()
    ]
    if not pool:
        return {"font": "", "size": 0.0, "bold": False}
    buckets: dict[tuple, int] = {}
    for r in pool:
        key = (r["font"], r["size"], r["bold"])
        buckets[key] = buckets.get(key, 0) + len(r["text"])
    font, size, bold = max(buckets, key=lambda k: buckets[k])
    return {"font": font, "size": size, "bold": bold}


def _paragraph_record(index: int, para, doc, defaults) -> dict:
    p_el = para._p
    refs = [
        n.get(f"{{{W}}}id")
        for n in p_el.findall(".//w:footnoteReference", NS)
        if n.get(f"{{{W}}}id") is not None
    ]
    runs = _run_details(para, doc, defaults)
    dominant = _dominant_style(runs)
    size = dominant["size"] or 10.5
    indent = _para_first_line(para, size)
    fonts = sorted({r["font"] for r in runs if r["text"].strip() and r["font"]})
    sizes = sorted({r["size"] for r in runs if r["text"].strip() and r["size"]})
    return {
        "index": index,
        "style": para.style.name if para.style is not None else "",
        "text": para.text,
        "text_with_refs": _text_with_footnote_refs(p_el)[0],
        "note_refs": refs,
        "align": _para_alignment(para),
        "first_line_pt": indent["pt"],
        "first_line_chars": indent["chars"],
        "line_spacing": _para_line_spacing(para),
        "dominant": dominant,
        "fonts": fonts,
        "sizes": sizes,
        "bold_any": any(r["bold"] for r in runs if r["text"].strip() and not r["superscript"]),
        "runs": runs,
    }


def _table_record(tid: str, table) -> dict:
    rows = []
    for row in table.rows:
        rows.append([cell.text for cell in row.cells])
    return {
        "id": tid,
        "rows": len(table.rows),
        "cols": len(table.columns),
        "cells": rows,
    }


def _section_record(section) -> dict:
    header_paras = [p.text for p in section.header.paragraphs if p.text.strip()]
    first_header_paras = (
        [p.text for p in section.first_page_header.paragraphs if p.text.strip()]
        if section.different_first_page_header_footer
        else []
    )
    footer_paras = [p.text for p in section.footer.paragraphs if p.text.strip()]
    first_footer_paras = (
        [p.text for p in section.first_page_footer.paragraphs if p.text.strip()]
        if section.different_first_page_header_footer
        else []
    )
    return {
        "page_width_cm": round(section.page_width.cm, 2),
        "page_height_cm": round(section.page_height.cm, 2),
        "top_cm": round(section.top_margin.cm, 2),
        "bottom_cm": round(section.bottom_margin.cm, 2),
        "left_cm": round(section.left_margin.cm, 2),
        "right_cm": round(section.right_margin.cm, 2),
        "header_cm": round(section.header_distance.cm, 2),
        "footer_cm": round(section.footer_distance.cm, 2),
        "different_first_page": bool(section.different_first_page_header_footer),
        "header": " ".join(header_paras),
        "first_page_header": " ".join(first_header_paras),
        "footer": " ".join(footer_paras),
        "first_page_footer": " ".join(first_footer_paras),
    }


def _metadata(doc, docx_path: Path) -> dict:
    cp = doc.core_properties
    with zipfile.ZipFile(docx_path) as z:
        names = z.namelist()
        company = ""
        if "docProps/app.xml" in names:
            m = re.search(r"<Company>(.*?)</Company>", z.read("docProps/app.xml").decode("utf-8"))
            company = m.group(1) if m else ""
        custom = z.read("docProps/custom.xml").decode("utf-8") if "docProps/custom.xml" in names else ""
        custom_has_props = "<property" in custom
        custom_user_id = "wpsCustomData" not in custom and "custom.xml" in names and custom_has_props
    return {
        "title": cp.title or "",
        "author": cp.author or "",
        "last_modified_by": cp.last_modified_by or "",
        "company": company,
        "custom_has_props": custom_has_props,
        "custom_has_user_id_hint": custom_user_id,
    }


def _unparsed(docx_path: Path) -> list[dict]:
    found: dict[str, set[str]] = {}
    with zipfile.ZipFile(docx_path) as z:
        for name in z.namelist():
            if not (
                name == "word/document.xml"
                or re.fullmatch(r"word/(header|footer)\d*\.xml", name)
            ):
                continue
            data = z.read(name).decode("utf-8", errors="replace")
            for kind, tag in UNPARSED_TAGS:
                # 精确匹配标签名，避免 <w:ins 误伤 <w:instrText、<w:del 误伤 <w:delText
                if re.search(rf"<{re.escape(tag)}(?=[\s/>])", data):
                    found.setdefault(kind, set()).add(name)
    return [{"kind": k, "parts": sorted(v)} for k, v in sorted(found.items())]


def outline_docx(path: Path | str) -> dict:
    """解析 .docx，返回结构字典（序列化到 outline.json）。"""

    path = Path(path)
    doc = Document(str(path))
    defaults = _doc_defaults_element(doc)

    # 正文脚注引用，用于区分自定义标记（*）与自动编号
    custom_ids: set[str] = set()
    body = doc.element.body
    for ref in body.findall(".//w:footnoteReference", NS):
        if ref.get(f"{{{W}}}customMarkFollows") in ("1", "true", "on"):
            fid = ref.get(f"{{{W}}}id")
            if fid is not None:
                custom_ids.add(fid)

    paragraphs = [
        _paragraph_record(i, p, doc, defaults) for i, p in enumerate(doc.paragraphs, 1)
    ]
    tables = [_table_record(f"T{i}", t) for i, t in enumerate(doc.tables, 1)]
    notes = _footnotes(path, custom_ids)
    figures = [
        {
            "width_cm": round(shape.width.cm, 2),
            "height_cm": round(shape.height.cm, 2),
        }
        for shape in doc.inline_shapes
        if shape.width is not None and shape.height is not None
    ]

    body_text = "\n".join(p["text"] for p in paragraphs)
    all_text = body_text + "\n" + "\n".join(n["text"] for n in notes)
    stats = {
        "paragraphs": len(paragraphs),
        "tables": len(tables),
        "figures": len(figures),
        "footnotes": len(notes),
        "footnotes_custom": sum(1 for n in notes if n["custom"]),
        "footnotes_numbered": sum(1 for n in notes if not n["custom"]),
        "chars_body_no_space": len(re.sub(r"\s", "", body_text)),
        "chars_with_notes_no_space": len(re.sub(r"\s", "", all_text)),
    }

    return {
        "path": str(path),
        "sha256": _sha256(path),
        "sections": [_section_record(s) for s in doc.sections],
        "paragraphs": paragraphs,
        "tables": tables,
        "footnotes": notes,
        "figures": figures,
        "metadata": _metadata(doc, path),
        "unparsed": _unparsed(path),
        "stats": stats,
    }


def _md_cell(text: str) -> str:
    return text.replace("|", "\\|").replace("\n", " ")


def render_outline_markdown(data: dict) -> str:
    lines = [f"# outline  {Path(data['path']).name}", ""]
    lines.append(f"sha256  `{data['sha256']}`")
    lines.append("")
    for i, sec in enumerate(data["sections"], 1):
        lines += [
            f"## 页面（节 {i}）",
            f"- 纸张 {sec['page_width_cm']} x {sec['page_height_cm']} cm",
            f"- 页边距 上 {sec['top_cm']} / 下 {sec['bottom_cm']} / 左 {sec['left_cm']} / 右 {sec['right_cm']} cm",
            f"- 页眉距 {sec['header_cm']} / 页脚距 {sec['footer_cm']} cm",
            f"- 首页不同 {sec['different_first_page']}",
            f"- 页眉 `{sec['header']}` / 首页页眉 `{sec['first_page_header']}`",
            f"- 页脚 `{sec['footer']}` / 首页页脚 `{sec['first_page_footer']}`",
            "",
        ]

    lines.append(f"## 段落（{len(data['paragraphs'])}）")
    lines.append("")
    lines.append("| # | 样式 | 字体 | 字号 | 加粗 | 对齐 | 首行(字) | 行距 | 文本 |")
    lines.append("|---|---|---|---|---|---|---|---|---|")
    for p in data["paragraphs"]:
        dom = p["dominant"]
        lines.append(
            "| {i} | {style} | {font} | {size} | {bold} | {align} | {indent} | {ls} | {text} |".format(
                i=p["index"],
                style=_md_cell(p["style"]),
                font=_md_cell(dom["font"]),
                size=dom["size"],
                bold="是" if dom["bold"] else "否",
                align=p["align"],
                indent=p["first_line_chars"],
                ls=p["line_spacing"],
                text=_md_cell(p["text"][:80]),
            )
        )
    lines.append("")

    if data["tables"]:
        lines.append(f"## 表格（{len(data['tables'])}）")
        for t in data["tables"]:
            lines.append(f"- {t['id']} {t['rows']} x {t['cols']}")
            for row in t["cells"]:
                lines.append("  - " + " | ".join(_md_cell(c) for c in row))
        lines.append("")

    lines.append(f"## 脚注（{len(data['footnotes'])}）")
    for n in data["footnotes"]:
        mark = "* 自定义" if n["custom"] else "自动编号"
        first = _md_cell(n["text"][:120])
        lines.append(f"- {n['id']} [{mark}] {first}")
    lines.append("")

    fig = ", ".join(f"{f['width_cm']}x{f['height_cm']} cm" for f in data["figures"]) or "无"
    lines.append(f"## 图（{len(data['figures'])}）")
    lines.append(f"- {fig}")
    lines.append("")

    meta = data["metadata"]
    lines += [
        "## 元数据",
        f"- title `{meta['title']}`",
        f"- author `{meta['author']}`",
        f"- last_modified_by `{meta['last_modified_by']}`",
        f"- company `{meta['company']}`",
        f"- custom_has_props {meta['custom_has_props']}",
        "",
    ]

    lines.append("## 未解析（outline 不认识的结构）")
    if data["unparsed"]:
        for item in data["unparsed"]:
            lines.append(f"- {item['kind']} in {', '.join(item['parts'])}")
    else:
        lines.append("- 无")
    lines.append("")

    s = data["stats"]
    lines += [
        "## 统计",
        f"- 正文非空白字符 {s['chars_body_no_space']}（含脚注 {s['chars_with_notes_no_space']}）",
        f"- 段落 {s['paragraphs']} / 表格 {s['tables']} / 图 {s['figures']}",
        f"- 脚注 {s['footnotes']}（自定义 {s['footnotes_custom']}，编号 {s['footnotes_numbered']}）",
        "",
    ]
    return "\n".join(lines)
