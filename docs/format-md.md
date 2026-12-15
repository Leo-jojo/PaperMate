# 稿件格式核对（v0.4 P0）

> 状态：P0 契约。`docx outline` / `style` / `docx check` 与 `format.md` 解析都以本文为准。
> 一句话：**用户给自然语言规则源；Agent 读懂后写 `format.md`；CLI 只负责量（outline / style）和验（check），不改稿。**

用户侧**没有固定格式**：原稿 `.docx`、稿约 PDF/DOCX、样例刊文 PDF、口头补充都行。
有固定格式的是 Agent 读完规则源之后落下的底稿 `format.md`——就像 `slides.md` 不是用户写的，是模型为了让 `check` 能验而写的。仓库里**不出现任何期刊名、字号、稿约内容**；换期刊就是换输入文件和 `format.md`，CLI 一行不改。

## 1. 流程

```text
用户：原稿.docx + 稿约.pdf/docx + 样例.pdf +「按这个刊改格式」
  │
  ├─ papermate read 稿约/样例            # 已有：读文本
  ├─ papermate style 样例.pdf            # 量样例的字体/字号/版心（≈）
  ├─ papermate docx outline 原稿.docx    # 倒出原稿结构 outline.md/json
  │
  ├─ Agent 写 <论文目录>/format.md        # 四块：规则清单 / 角色标注 / 可判定项 / 需人工确认
  ├─ Agent 写一次性脚本改版式，渲染 PDF   # apply 不在 CLI（P0）
  │
  └─ papermate docx check 原稿.docx --format format.md --pdf 成品.pdf
        → PASS / FAIL / WARN / UNVERIFIED；有 FAIL 退出码非 0
```

**不干预写作**：格式阶段只动版式、结构标记、引注体例、元数据；不改字句。`format.md` 的角色标注只能引用已有段落（段首文本必须对得上），不许借机改写。缺精确页码、体例判断等进「需人工确认」，绝不为满足格式去猜。

**输入边界**：

- 原稿必须是 `.docx`（旧 `.doc` 需先转 `.docx`）。PDF 是成品，不是可编辑稿；PDF 只用于样例观察或成品实证核对。
- `pages` 需要 `--pdf`：docx 本身不算页数；脚注显示编号、字体是否真装上，也要看渲染后的 PDF（docx 里的直接格式会骗人）。
- 页脚 `PAGE` 域、目次页码等由 Word/WPS 打开时更新；check 不代替渲染。

## 2. `docx outline`

```bash
papermate docx outline 原稿.docx --out <目录>   # 写 outline.md（人读）+ outline.json（程序读）
papermate docx outline 原稿.docx               # 直接打印 Markdown
```

`outline.json` 顶层字段：

| 字段 | 内容 |
|---|---|
| `sha256` | 原稿哈希；`format.md` 的 `source_sha256` 与它比对，防用错稿件 |
| `sections[]` | 纸张、页边距、页眉页脚距、首页不同、页眉/页脚文本 |
| `paragraphs[]` | `index`（1 起）、`style`、`text`、`note_refs`（脚注 id）、`align`、`first_line_pt`、`first_line_chars`、`line_spacing`、`dominant{font,size,bold}`、`fonts`、`sizes`、`runs[]` |
| `tables[]` | `id`（`T1`…）、`rows`、`cols`、`cells` |
| `footnotes[]` | `id`、`custom`（正文用 `customMarkFollows` 引用，如 `*` 作者注）、`numbered`、`text`（自动编号处写成 `#`） |
| `figures[]` | 内嵌图的宽高（cm） |
| `metadata` | `title`、`author`、`last_modified_by`、`company`、`custom_has_props` |
| `unparsed[]` | outline 不认识的结构：`textbox`、`revision_insert`、`revision_delete`、`comment`、`math`、`object`、`pict`、`content_control` |
| `stats` | 段落/表/图/脚注数，正文非空白字符数（含/不含脚注） |

- 字体/字号/加粗按「run 直接格式 → 段落样式链 → docDefaults」解析；段落主样式按字符数取，忽略上标脚注号。
- `first_line_chars` = 首行缩进 pt ÷ 主字号。
- **每个结构要么被解析，要么进 `unparsed`，永不静默丢弃**（与 `read.py` 同一条契约）。

## 3. `style`（PDF 版式探针）

```bash
papermate style 样例.pdf [--json]
```

输出页数、页面尺寸、正文主字号/主字体、按字符数排序的「字体×字号」表、按正文行外接框**推算**的版心边距（`≈`）。

- PDF 可能带文字矩阵缩放（`Tf` 字号是视觉字号的 2 倍），有效字号用 CJK 字形实际宽度还原；西文/数字按全局缩放比修正。
- 页边距是估算；精确值看 `docx outline` 的 `sections` 或 Word 页面设置。
- 样例的字体名可能是嵌入子集/加密名（如 `FZSSK-GBK1-...`），不能指望它和 Word 字体名对上；字号和相对层级可用。

## 4. `format.md`

行式语法，不引入 YAML 依赖。可选 front matter；四个二级小节：

```markdown
---
paper: 数字法院与社会治理战略转型的未来进路
variant: anonymous
profile: 交大法学
source_sha256: <原稿 sha256，可省>
---

## 规则清单

- R1 首页有目次，列出全部一级标题（样例第 1 页）
- R2 正文不出现作者姓名、单位、基金项目（稿约）

## 角色标注

- 1 | title | 数字法院与社会治理战略转型的未来进路
- 5 | h1 | 一、引 言
- T1 | toc |

## 可判定项

- toc_matches_h1: true | R1
- anonymous: 李俊, 华东政法, 23BSH005 | R2

## 需人工确认

- 注释体例参照《法学引注手册》，需人工审查（R3）
```

### 4.1 规则清单

`- R1 ...`：从稿约/样例提炼的条目，给作者看、可改。`R<n>` 必须被至少一条可判定项或需人工确认引用，否则 WARN（防止规则被静默漏掉）。没有编号的条目也 WARN。

### 4.2 角色标注

`- <序号或表格id> | <角色> | <段首文本>`。

- 序号：`outline` 的段落 `index`（1 起）或 `T1`。第三段（段首文本）可省，写了就必须与原稿该段开头一致（忽略空白）；不一致 → FAIL。
- 只标需要的段落即可，但 `required_roles` / `role_style_consistent` / `style` 依赖标了角色的段落。

角色词汇（固定，未知 → FAIL）：

`title`、`author`、`toc_label`、`toc`、`abstract_cn`、`keywords_cn`、`title_en`、`author_info_en`、`abstract_en`、`keywords_en`、`h1`、`h2`、`h3`、`h4`、`h5`、`body`、`figure`、`figure_caption`、`table`、`reference`、`note_star`、`label`、`other`

### 4.3 可判定项

`- key: value | R1, R2`（`| R...` 可省，但强烈建议写）。**未知 key → FAIL**；重复 key → FAIL（`style` 按角色可重复）；依据编号不是 `R<n>` → FAIL。

| key | value | 判定 |
|---|---|---|
| `page_size` | `A4` | 各节纸张 21.0×29.7 cm（±0.15）；其他值报 UNVERIFIED（没实现） |
| `margins_cm` | `上,下,左,右` | 节 1 页边距（±0.06 cm） |
| `header_first_page` | `blank` | 设了「首页不同」且首页页眉为空 |
| `required_roles` | 角色逗号列表 | 这些角色都有标注（段落或表格） |
| `forbidden_headings` | 文本逗号列表 | 任一 h1–h5 标题含该词 → FAIL |
| `anonymous` | 词语逗号列表 | 正文/表格/脚注/页眉页脚/元数据里命中任一 → FAIL，报位置 |
| `metadata_empty` | `author, last_modified_by, company, custom` 的子集 | 对应属性为空；`custom` 指 custom.xml 无 `<property>`（WPS 用户 ID） |
| `footnotes` | `numbered-contiguous` | 正文引用与脚注定义互相闭合；编号脚注有 `footnoteRef` 域；id 连续；给了 `--pdf` 时 PDF 里 `〔1〕—〔N〕` 齐全 |
| `footnotes_star` | 整数 | 自定义标记（`customMarkFollows`）脚注个数，如作者注 `*` 为 1；匿名版为 0 |
| `no_draft_markers` | 标记逗号列表 | 正文/表格/脚注/页眉页脚命中任一 → FAIL |
| `unparsed` | `fail` 或 `warn` | `outline.unparsed` 非空时的级别 |
| `role_style_consistent` | `all` 或角色列表 | 同一角色内各段的（字体、字号、加粗、对齐）一致 |
| `same_style` | `h2 = h3` | 两个角色所有段落的样式完全相同 |
| `style` | `<角色> font=… size=… bold=… align=… indent_chars=…`（键可省） | 该角色各段主样式命中所有给定键；字体大小写/常见英文别名归一（KaiTi→楷体等） |
| `abstract_cn_chars` | `min-max` | `abstract_cn` 段落去掉「摘要」标签与空白后的字符数 |
| `abstract_en_words` | `min-max` | `abstract_en` 段落去掉 `Abstract` 标签后的词数 |
| `keywords_count` | `cn=3-5, en=3-5` | 去掉「关键词 / Keywords」标签后按 `；;` 或空白切分计数 |
| `toc_matches_h1` | `true` | `toc` 段落 + `toc` 表格单元格的集合 == `h1` 段落文本集合（忽略空白） |
| `pages` | 整数 | 给了 `--pdf` 才判；否则 UNVERIFIED |
| `forbidden_text` | 词语逗号列表 | 全文（同 anonymous 的范围）命中任一 → FAIL |

### 4.4 需人工确认

自由文本，每条可带 `（R3）` 引用规则编号。`check` 一律输出 UNVERIFIED，不计入 PASS。

### 4.5 兜底

- 给了 `format.md` 但没写 `unparsed` / `no_draft_markers` / `footnotes`：未解析结构命中、草稿标记命中、脚注编号断裂仍会报 FAIL，不静默。
- 没给 `format.md`：`check` 只跑通用不变量（脚注编号、草稿标记、未解析结构），并输出一条 UNVERIFIED 说明格式规则未核对。

## 5. `docx check` 输出

```text
PASS       toc_matches_h1           目次 6 条 == 一级标题 6 条  [R1]
FAIL       footnotes                脚注未被正文引用：7  [R7]
...
UNVERIFIED 需人工确认                注释体例参照《法学引注手册》（R12）
x.docx  paragraphs=88  footnotes=40  pass=22 fail=0 warn=0 unverified=3
```

- 级别：`PASS` / `FAIL`（退出码 1）/ `WARN`（不阻断）/ `UNVERIFIED`（判不了，不算通过）。
- `source_sha256` 与原稿不符 → 只报一条 FAIL 并停止角色/断言核对（原稿被改过或 `format.md` 用错稿件）。
- 输出口径：**0 FAIL ≠ 合规**，等于「规则文件里可判定的都过了，未判定的条数在这里」。

## 6. 不在 P0 范围

- `apply`（按角色套主题、派生署名/匿名变体）：P0 由 Agent 写一次性脚本；`format.md` 的角色标注 + `outline` 已为其预留输入。
- 任意期刊规则 DSL、项目内置期刊模板（规则是用户输入，仓库不存）。
- 对 PDF 原稿改版式（PDF 是成品）。
- 判「注释体例是否规范」「引文页码是否精确」——需要外部原文或人工，进需人工确认。
