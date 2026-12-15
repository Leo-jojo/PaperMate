"""按 `format.md` 核对 docx（只验，不改）。

契约见 `docs/format-md.md`。两条硬规则：
1. 规则文件里表达不了 / 判不了的，报 UNVERIFIED，不计入 PASS；
2. 原稿里 outline 不认识的（文本框、修订……）报出来，不静默跳过。

无 `format.md` 时只跑通用不变量（脚注编号、草稿标记、未解析结构）。
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from .format_spec import ASSERTION_KEYS, FormatSpec, Problem

FONT_ALIASES = {
    "kaiti": "楷体",
    "simsun": "宋体",
    "simhei": "黑体",
    "fangsong": "仿宋",
    "microsoftyahei": "微软雅黑",
}

DRAFT_MARKERS = ["原文未提及", "页码待核", "待核"]


@dataclass
class Result:
    level: str  # PASS | FAIL | WARN | UNVERIFIED
    key: str
    message: str
    refs: list[str] = field(default_factory=list)

    def __str__(self) -> str:
        tag = ""
        if self.refs:
            tag = "  [" + ",".join(self.refs) + "]"
        return f"{self.level:<10} {self.key:<24} {self.message}{tag}"


def _norm(text: str) -> str:
    return re.sub(r"\s+", "", text or "")


def _split_list(value: str, seps: str = r"[,，、]") -> list[str]:
    return [x.strip() for x in re.split(seps, value) if x.strip()]


def _font_norm(name: str) -> str:
    key = _norm(name).lower()
    return FONT_ALIASES.get(key, _norm(name))


def _pf(v: str, default: float = 0.0) -> float:
    try:
        return float(str(v).strip())
    except (TypeError, ValueError):
        return default


class Document:
    """outline 的查询封装：段落 / 表格 / 脚注 / 页眉页脚 / 元数据。"""

    def __init__(self, outline: dict, spec: FormatSpec, pdf: dict | None = None):
        self.data = outline
        self.spec = spec
        self.pdf = pdf
        self.paragraphs = outline["paragraphs"]
        self.by_index = {str(p["index"]): p for p in self.paragraphs}
        self.tables = {t["id"]: t for t in outline.get("tables", [])}
        self.role_tags = {(t.index, t.role): t for t in spec.role_tags}
        self.roles: dict[str, list[dict]] = {}
        self.role_tables: dict[str, list[dict]] = {}
        self.mapping_problems: list[Result] = []
        self._map_roles()

    def _map_roles(self) -> None:
        for tag in self.spec.role_tags:
            if tag.index in self.by_index:
                p = self.by_index[tag.index]
                if tag.prefix and not _norm(p["text"]).startswith(_norm(tag.prefix)):
                    self.mapping_problems.append(
                        Result(
                            "FAIL",
                            "角色标注",
                            f"第 {tag.index} 段文本与标注不符：标注 `{tag.prefix[:20]}`，原稿 `{p['text'][:20]}`（原稿可能被改过）",
                        )
                    )
                self.roles.setdefault(tag.role, []).append(p)
            elif tag.index in self.tables:
                self.role_tables.setdefault(tag.role, []).append(self.tables[tag.index])
            else:
                self.mapping_problems.append(
                    Result("FAIL", "角色标注", f"找不到 {tag.index}（第 {tag.line} 行）")
                )

    def all_texts(self) -> list[tuple[str, str]]:
        """(位置, 文本)：正文段落 + 表格单元格 + 脚注 + 页眉页脚。"""

        items: list[tuple[str, str]] = []
        for p in self.paragraphs:
            items.append((f"第 {p['index']} 段", p["text"]))
        for t in self.data.get("tables", []):
            for r, row in enumerate(t.get("cells", []), 1):
                for c, cell in enumerate(row, 1):
                    items.append((f"{t['id']} 第{r}行第{c}列", cell))
        for n in self.data.get("footnotes", []):
            items.append((f"脚注 {n['id']}", n["text"]))
        for i, sec in enumerate(self.data.get("sections", []), 1):
            for key, label in (
                ("header", "页眉"),
                ("first_page_header", "首页页眉"),
                ("footer", "页脚"),
                ("first_page_footer", "首页页脚"),
            ):
                if sec.get(key):
                    items.append((f"节{i}{label}", sec[key]))
        return items

    def role_paragraphs(self, role: str) -> list[dict]:
        return self.roles.get(role, [])

    def signature(self, p: dict) -> tuple:
        dom = p["dominant"]
        return (_font_norm(dom["font"]), dom["size"], bool(dom["bold"]), p["align"])


def _sig_str(sig: tuple) -> str:
    return f"{sig[0]} {sig[1]}pt {'粗' if sig[2] else '常规'} {sig[3]}"


def _range(value: str) -> tuple[float, float] | None:
    m = re.fullmatch(r"\s*([0-9.]+)\s*[-—~]\s*([0-9.]+)\s*", value)
    if not m:
        try:
            v = float(value)
            return v, v
        except ValueError:
            return None
    return float(m.group(1)), float(m.group(2))


def _check_page_size(doc: Document, value: str) -> Result:
    if value.strip().upper() != "A4":
        return Result("UNVERIFIED", "page_size", f"只实现了 A4 判定，`{value}` 需人工核对")
    bad = [
        f"节{i}:{s['page_width_cm']}x{s['page_height_cm']}"
        for i, s in enumerate(doc.data["sections"], 1)
        if abs(s["page_width_cm"] - 21.0) > 0.15 or abs(s["page_height_cm"] - 29.7) > 0.15
    ]
    if bad:
        return Result("FAIL", "page_size", f"不是 A4：{', '.join(bad)}")
    return Result("PASS", "page_size", "A4 21.0 x 29.7 cm")


def _check_margins(doc: Document, value: str) -> Result:
    nums = [x.strip() for x in re.split(r"[,，/\s]+", value.strip()) if x.strip()]
    if len(nums) != 4:
        return Result("FAIL", "margins_cm", "需要 上,下,左,右 四个数")
    target = [_pf(x) for x in nums]
    sec = doc.data["sections"][0]
    actual = [sec["top_cm"], sec["bottom_cm"], sec["left_cm"], sec["right_cm"]]
    diffs = [
        f"{label} {a}/{t}"
        for label, a, t in zip(("上", "下", "左", "右"), actual, target)
        if abs(a - t) > 0.06
    ]
    if diffs:
        return Result("FAIL", "margins_cm", "不一致（实际/要求）：" + "，".join(diffs) + " cm")
    return Result("PASS", "margins_cm", f"{actual[0]}/{actual[1]}/{actual[2]}/{actual[3]} cm")


def _check_header_first_page(doc: Document, value: str) -> Result:
    if value.strip() != "blank":
        return Result("UNVERIFIED", "header_first_page", f"只支持 blank，`{value}` 需人工核对")
    sec = doc.data["sections"][0]
    if not sec["different_first_page"]:
        return Result("FAIL", "header_first_page", "未设置「首页不同」，首页会显示页眉")
    if sec["first_page_header"].strip():
        return Result("FAIL", "header_first_page", f"首页页眉非空：`{sec['first_page_header'][:30]}`")
    return Result("PASS", "header_first_page", "首页无页眉")


def _check_required_roles(doc: Document, value: str) -> Result:
    roles = _split_list(value)
    present = set(doc.roles) | set(doc.role_tables)
    missing = [r for r in roles if r not in present]
    if missing:
        return Result("FAIL", "required_roles", "缺少角色：" + ", ".join(missing))
    return Result("PASS", "required_roles", f"{len(roles)} 个角色齐全")


def _check_forbidden_headings(doc: Document, value: str) -> Result:
    forbidden = _split_list(value)
    hits = []
    for role in ("h1", "h2", "h3", "h4", "h5"):
        for p in doc.role_paragraphs(role):
            for word in forbidden:
                if word and word in p["text"]:
                    hits.append(f"第{p['index']}段 `{p['text'][:24]}`")
    if hits:
        return Result("FAIL", "forbidden_headings", "出现禁止的标题：" + "；".join(hits))
    return Result("PASS", "forbidden_headings", "未出现 " + "、".join(forbidden))


def _check_anonymous(doc: Document, value: str) -> Result:
    words = _split_list(value, r"[,，;；]")
    if not words:
        return Result("FAIL", "anonymous", "没有给出要排查的姓名/单位/项目号")
    hits = []
    for where, text in doc.all_texts():
        for w in words:
            if w and w in text:
                hits.append(f"{where} 命中 `{w}`")
    meta = doc.data.get("metadata", {})
    for key in ("author", "last_modified_by", "company"):
        for w in words:
            if w and w in (meta.get(key) or ""):
                hits.append(f"元数据 {key} 命中 `{w}`")
    if hits:
        return Result("FAIL", "anonymous", "；".join(hits[:8]) + (" …" if len(hits) > 8 else ""))
    return Result("PASS", "anonymous", f"全文/脚注/页眉页脚/元数据未命中 {len(words)} 个词")


def _check_metadata_empty(doc: Document, value: str) -> Result:
    meta = doc.data.get("metadata", {})
    keys = _split_list(value)
    bad = []
    for key in keys:
        if key == "author" and meta.get("author"):
            bad.append(f"author=`{meta['author']}`")
        elif key == "last_modified_by" and meta.get("last_modified_by"):
            bad.append(f"last_modified_by=`{meta['last_modified_by']}`")
        elif key == "company" and meta.get("company"):
            bad.append(f"company=`{meta['company']}`")
        elif key == "custom" and meta.get("custom_has_props"):
            bad.append("custom.xml 仍有自定义属性（WPS 用户 ID 等）")
        elif key not in ("author", "last_modified_by", "company", "custom"):
            bad.append(f"未知键 `{key}`")
    if bad:
        return Result("FAIL", "metadata_empty", "；".join(bad))
    return Result("PASS", "metadata_empty", "文档属性干净：" + ", ".join(keys))


def _check_footnotes(doc: Document, value: str) -> Result:
    v = value.strip()
    if v not in ("numbered-contiguous", "numbered"):
        return Result("UNVERIFIED", "footnotes", f"只支持 numbered-contiguous，`{v}` 需人工核对")
    notes = doc.data.get("footnotes", [])
    custom = [n for n in notes if n["custom"]]
    numbered = [n for n in notes if not n["custom"]]
    ref_ids = [rid for p in doc.paragraphs for rid in p.get("note_refs", [])]
    ids = {n["id"] for n in notes}
    dangling = sorted({rid for rid in ref_ids if rid not in ids})
    unreferenced = sorted(
        {n["id"] for n in numbered} - {rid for rid in ref_ids if rid in {x["id"] for x in numbered}},
        key=lambda x: (len(x), x),
    )
    problems: list[str] = []
    if dangling:
        problems.append(f"正文引用了不存在的脚注 id：{', '.join(dangling)}")
    if unreferenced:
        problems.append(f"脚注未被正文引用：{', '.join(unreferenced)}")
    no_field = [n["id"] for n in numbered if "#" not in n["text"]]
    if no_field:
        problems.append(f"编号脚注缺少自动编号域：{', '.join(no_field)}")
    nums = []
    for n in numbered:
        try:
            nums.append(int(n["id"]))
        except ValueError:
            pass
    if nums and sorted(nums) != list(range(min(nums), max(nums) + 1)):
        problems.append("编号脚注 id 不连续（Word 自动编号可能跳号）")
    if doc.pdf is not None and numbered:
        pdf_nums = set()
        for page in doc.pdf.get("pages_text", []):
            for m in re.finditer(r"〔\s*(\d+)\s*〕", page):
                pdf_nums.add(int(m.group(1)))
        missing = [n for n in range(1, len(numbered) + 1) if n not in pdf_nums]
        if missing:
            problems.append(
                "PDF 里没有出现脚注编号：" + ", ".join(str(x) for x in missing[:10])
                + (" …" if len(missing) > 10 else "")
            )
    if problems:
        return Result("FAIL", "footnotes", "；".join(problems))
    tail = ""
    if doc.pdf is not None:
        tail = f"，PDF 显示 1—{len(numbered)} 连续"
    return Result(
        "PASS",
        "footnotes",
        f"编号脚注 {len(numbered)} 个（自定义标记 {len(custom)} 个），引用与编号一致{tail}",
    )


def _check_footnotes_star(doc: Document, value: str) -> Result:
    try:
        want = int(value.strip())
    except ValueError:
        return Result("FAIL", "footnotes_star", f"需要整数，得到 `{value}`")
    custom = [n for n in doc.data.get("footnotes", []) if n["custom"]]
    if len(custom) != want:
        return Result(
            "FAIL",
            "footnotes_star",
            f"自定义标记脚注 {len(custom)} 个，要求 {want} 个（作者注用 *，不占编号）",
        )
    if want and not custom[0]["text"].lstrip().startswith("*"):
        return Result("WARN", "footnotes_star", "自定义脚注文本不是以 * 开头")
    return Result("PASS", "footnotes_star", f"自定义标记脚注 {len(custom)} 个")


def _check_no_draft(doc: Document, value: str) -> Result:
    markers = _split_list(value, r"[,，]") or DRAFT_MARKERS
    hits = []
    for where, text in doc.all_texts():
        for m in markers:
            if m and m in text:
                hits.append(f"{where} 含 `{m}`")
    if hits:
        return Result("FAIL", "no_draft_markers", "；".join(hits[:6]))
    return Result("PASS", "no_draft_markers", "未出现：" + "、".join(markers))


def _check_unparsed(doc: Document, value: str) -> Result:
    level = "WARN" if value.strip().lower() == "warn" else "FAIL"
    unparsed = doc.data.get("unparsed", [])
    if unparsed:
        desc = "，".join(f"{u['kind']}({','.join(u['parts'])})" for u in unparsed)
        return Result(level, "unparsed", f"outline 不认识的结构：{desc}")
    return Result("PASS", "unparsed", "无未解析结构")


def _check_role_style_consistent(doc: Document, value: str) -> Result:
    roles = _split_list(value)
    if not roles or roles == ["all"]:
        roles = [r for r in doc.roles if doc.roles[r]]
    bad = []
    for role in roles:
        paras = doc.role_paragraphs(role)
        if len(paras) < 2:
            continue
        sigs = {doc.signature(p) for p in paras}
        if len(sigs) > 1:
            detail = "；".join(
                f"第{p['index']}段 {_sig_str(doc.signature(p))}" for p in paras[:4]
            )
            bad.append(f"{role} 有 {len(sigs)} 种样式（{detail}）")
    if bad:
        return Result("FAIL", "role_style_consistent", "；".join(bad))
    return Result("PASS", "role_style_consistent", f"角色内样式一致（{len(roles)} 个角色）")


def _check_same_style(doc: Document, value: str) -> Result:
    m = re.fullmatch(r"\s*([a-z0-9_]+)\s*=\s*([a-z0-9_]+)\s*", value)
    if not m:
        return Result("FAIL", "same_style", "格式应为 `h2 = h3`")
    a, b = m.group(1), m.group(2)
    sigs = {doc.signature(p) for p in doc.role_paragraphs(a) + doc.role_paragraphs(b)}
    if not sigs:
        return Result("FAIL", "same_style", f"{a}/{b} 没有标注段落")
    if len(sigs) > 1:
        detail = "；".join(
            f"{role}: " + ", ".join(sorted({_sig_str(doc.signature(p)) for p in doc.role_paragraphs(role)}))
            for role in (a, b)
        )
        return Result("FAIL", "same_style", f"{a} 与 {b} 样式不一致：{detail}")
    return Result("PASS", "same_style", f"{a} = {b} = {_sig_str(next(iter(sigs)))}")


STYLE_TOKENS = ("font", "size", "bold", "align", "indent_chars")


def _check_style(doc: Document, value: str) -> Result:
    parts = value.split()
    if not parts:
        return Result("FAIL", "style", "缺少角色")
    role, tokens = parts[0], parts[1:]
    if not tokens:
        return Result("FAIL", "style", "缺少样式键值，如 `font=楷体 size=10.5 bold=false`")
    spec: dict[str, str] = {}
    for tok in tokens:
        if "=" not in tok:
            return Result("FAIL", "style", f"令牌应为 key=value：`{tok}`")
        k, v = tok.split("=", 1)
        if k not in STYLE_TOKENS:
            return Result("FAIL", "style", f"未知样式键 `{k}`（支持 {', '.join(STYLE_TOKENS)}）")
        spec[k] = v
    paras = doc.role_paragraphs(role)
    if not paras:
        return Result("FAIL", "style", f"角色 {role} 没有标注段落")
    mismatches = []
    for p in paras:
        dom = p["dominant"]
        actual = {
            "font": _font_norm(dom["font"]),
            "size": dom["size"],
            "bold": "true" if dom["bold"] else "false",
            "align": p["align"],
            "indent_chars": p["first_line_chars"],
        }
        for k, want in spec.items():
            if k == "font":
                ok = actual[k] == _font_norm(want)
            elif k == "size":
                ok = abs(actual[k] - _pf(want)) < 0.15
            elif k == "bold":
                ok = actual[k] == want.strip().lower()
            elif k == "align":
                ok = actual[k] == want.strip().lower()
            else:
                ok = abs(actual[k] - _pf(want)) < 0.15
            if not ok:
                mismatches.append(f"第{p['index']}段 {k}={actual[k]}（要求 {want}）")
    if mismatches:
        return Result("FAIL", "style", f"{role}：" + "；".join(mismatches[:6]))
    return Result("PASS", "style", f"{role} 符合 " + " ".join(tokens))


def _check_abstract_cn(doc: Document, value: str) -> Result:
    rng = _range(value)
    if rng is None:
        return Result("FAIL", "abstract_cn_chars", f"需要 `min-max`，得到 `{value}`")
    paras = doc.role_paragraphs("abstract_cn")
    if not paras:
        return Result("FAIL", "abstract_cn_chars", "没有 abstract_cn 角色段落")
    text = "".join(p["text"] for p in paras).strip()
    text = re.sub(r"^\s*(内容提要|摘要|【摘要】)\s*[:：]?\s*", "", text)
    count = len(re.sub(r"\s", "", text))
    if not (rng[0] <= count <= rng[1]):
        return Result("FAIL", "abstract_cn_chars", f"中文摘要 {count} 字，要求 {value}")
    return Result("PASS", "abstract_cn_chars", f"中文摘要 {count} 字（要求 {value}）")


def _check_abstract_en(doc: Document, value: str) -> Result:
    rng = _range(value)
    if rng is None:
        return Result("FAIL", "abstract_en_words", f"需要 `min-max`，得到 `{value}`")
    paras = doc.role_paragraphs("abstract_en")
    if not paras:
        return Result("FAIL", "abstract_en_words", "没有 abstract_en 角色段落")
    text = " ".join(p["text"] for p in paras).strip()
    text = re.sub(r"^\s*(Abstract)\s*[:：]?\s*", "", text, flags=re.I)
    count = len(text.split())
    if not (rng[0] <= count <= rng[1]):
        return Result("FAIL", "abstract_en_words", f"英文摘要 {count} 词，要求 {value}")
    return Result("PASS", "abstract_en_words", f"英文摘要 {count} 词（要求 {value}）")


def _keyword_count(text: str) -> int:
    text = re.sub(r"^\s*(关键词|关键字|Keywords?)\s*[:：]?\s*", "", text, flags=re.I).strip()
    if not text:
        return 0
    chunks = [x.strip() for x in re.split(r"[;；]", text) if x.strip()]
    if len(chunks) == 1:
        chunks = [x for x in re.split(r"\s+", chunks[0]) if x]
    return len(chunks)


def _check_keywords_count(doc: Document, value: str) -> Result:
    # 例：cn=3-5, en=3-5
    specs = {}
    for part in _split_list(value):
        if "=" not in part:
            return Result("FAIL", "keywords_count", f"需要 `cn=3-5, en=3-5`，得到 `{value}`")
        k, v = part.split("=", 1)
        rng = _range(v)
        if rng is None:
            return Result("FAIL", "keywords_count", f"`{part}` 区间不合法")
        specs[k.strip().lower()] = rng
    msgs = []
    for lang, role in (("cn", "keywords_cn"), ("en", "keywords_en")):
        if lang not in specs:
            continue
        paras = doc.role_paragraphs(role)
        if not paras:
            return Result("FAIL", "keywords_count", f"没有 {role} 角色段落")
        count = _keyword_count(" ".join(p["text"] for p in paras))
        rng = specs[lang]
        if not (rng[0] <= count <= rng[1]):
            return Result(
                "FAIL",
                "keywords_count",
                f"{lang} 关键词 {count} 个，要求 {int(rng[0]) if rng[0] == rng[1] else f'{rng[0]:g}-{rng[1]:g}'} 个",
            )
        msgs.append(f"{lang}={count}")
    return Result("PASS", "keywords_count", "关键词 " + " ".join(msgs))


def _check_toc_matches_h1(doc: Document, value: str) -> Result:
    if value.strip().lower() not in ("true", "1", "yes"):
        return Result("UNVERIFIED", "toc_matches_h1", f"只支持 true，得到 `{value}`")
    h1 = [_norm(p["text"]) for p in doc.role_paragraphs("h1") if p["text"].strip()]
    toc = []
    for p in doc.role_paragraphs("toc"):
        if p["text"].strip():
            toc.append(_norm(p["text"]))
    for t in doc.role_tables.get("toc", []):
        for row in t["cells"]:
            for cell in row:
                if cell.strip():
                    toc.append(_norm(cell))
    if not toc:
        return Result("FAIL", "toc_matches_h1", "没有标注 toc 段落/表格")
    missing = [x for x in h1 if x not in toc]
    extra = [x for x in toc if x not in h1]
    if missing or extra:
        parts = []
        if missing:
            parts.append("目次缺：" + "、".join(missing[:5]))
        if extra:
            parts.append("目次多：" + "、".join(extra[:5]))
        return Result("FAIL", "toc_matches_h1", "；".join(parts))
    return Result("PASS", "toc_matches_h1", f"目次 {len(toc)} 条 == 一级标题 {len(h1)} 条")


def _check_pages(doc: Document, value: str) -> Result:
    try:
        want = int(value.strip())
    except ValueError:
        return Result("FAIL", "pages", f"需要整数，得到 `{value}`")
    if doc.pdf is None:
        return Result("UNVERIFIED", "pages", f"要求 {want} 页，未提供 --pdf，无法确认（docx 不算页数）")
    got = doc.pdf.get("pages")
    if got != want:
        return Result("FAIL", "pages", f"PDF {got} 页，要求 {want} 页")
    return Result("PASS", "pages", f"{got} 页")


def _check_forbidden_text(doc: Document, value: str) -> Result:
    words = _split_list(value, r"[,，;；]")
    hits = [
        f"{where} 命中 `{w}`"
        for where, text in doc.all_texts()
        for w in words
        if w and w in text
    ]
    if hits:
        return Result("FAIL", "forbidden_text", "；".join(hits[:6]))
    return Result("PASS", "forbidden_text", "未出现：" + "、".join(words))


CHECKERS = {
    "page_size": _check_page_size,
    "margins_cm": _check_margins,
    "header_first_page": _check_header_first_page,
    "required_roles": _check_required_roles,
    "forbidden_headings": _check_forbidden_headings,
    "anonymous": _check_anonymous,
    "metadata_empty": _check_metadata_empty,
    "footnotes": _check_footnotes,
    "footnotes_star": _check_footnotes_star,
    "no_draft_markers": _check_no_draft,
    "unparsed": _check_unparsed,
    "role_style_consistent": _check_role_style_consistent,
    "same_style": _check_same_style,
    "style": _check_style,
    "abstract_cn_chars": _check_abstract_cn,
    "abstract_en_words": _check_abstract_en,
    "keywords_count": _check_keywords_count,
    "toc_matches_h1": _check_toc_matches_h1,
    "pages": _check_pages,
    "forbidden_text": _check_forbidden_text,
}


def check_format(outline: dict, spec: FormatSpec, pdf: dict | None = None) -> list[Result]:
    expected = (spec.meta.get("source_sha256") or "").strip().lower()
    if expected and expected != outline.get("sha256", "").lower():
        results = [
            Result(
                "FAIL",
                "来源校验",
                "原稿 sha256 与 format.md 的 source_sha256 不一致：原稿被改过，或用了别的稿件的 format.md",
            )
        ]
        for item in spec.manual:
            results.append(Result("UNVERIFIED", "需人工确认", item))
        return results

    doc = Document(outline, spec, pdf)
    results: list[Result] = []

    for problem in spec.problems:
        level = problem.level if problem.level in ("FAIL", "WARN") else "UNVERIFIED"
        results.append(Result(level, problem.where, problem.message))
    results.extend(doc.mapping_problems)
    if not spec.role_tags and spec.assertions:
        results.append(Result("WARN", "角色标注", "format.md 没有角色标注，依赖角色的断言会失败"))

    asserted = {a.key for a in spec.assertions}
    for a in spec.assertions:
        checker = CHECKERS.get(a.key)
        if checker is None:
            results.append(Result("FAIL", a.key, f"未实现的可判定项（第 {a.line} 行）"))
            continue
        result = checker(doc, a.value)
        result.refs = a.refs
        results.append(result)

    # 两条兜底：format.md 没写，也不许静默——未解析结构、草稿标记只在命中时报 FAIL
    if "unparsed" not in asserted and outline.get("unparsed"):
        results.append(_check_unparsed(doc, "warn"))
    if "no_draft_markers" not in asserted:
        hit = _check_no_draft(doc, "")
        if hit.level == "FAIL":
            results.append(hit)
    if "footnotes" not in asserted:
        fd = _check_footnotes(doc, "numbered-contiguous")
        if fd.level == "FAIL":
            results.append(fd)

    for item in spec.manual:
        results.append(Result("UNVERIFIED", "需人工确认", item))

    return results


def check_generic(outline: dict, pdf: dict | None = None) -> list[Result]:
    """没有 format.md 时的通用不变量。"""

    spec = FormatSpec()
    doc = Document(outline, spec, pdf)
    results = [
        _check_footnotes(doc, "numbered-contiguous"),
        _check_no_draft(doc, ""),
        _check_unparsed(doc, "warn"),
    ]
    # 提示人工核对项，不阻断
    results.append(
        Result(
            "UNVERIFIED",
            "无 format.md",
            "只跑了通用不变量；格式规则（匿名、版式、字数区间）未核对",
        )
    )
    return results


def summarize(results: list[Result]) -> str:
    counts = {"PASS": 0, "FAIL": 0, "WARN": 0, "UNVERIFIED": 0}
    for r in results:
        counts[r.level] = counts.get(r.level, 0) + 1
    return (
        f"pass={counts['PASS']} fail={counts['FAIL']} "
        f"warn={counts['WARN']} unverified={counts['UNVERIFIED']}"
    )
