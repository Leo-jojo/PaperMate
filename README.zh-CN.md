# PaperMate

[English](README.md) | 简体中文

面向中文社科论文（知网等）的**共读工具**，分两层：

- **Skill**：阅读节奏、评价标准、笔记与汇报结构。负责判断。
- **CLI**：`papermate read` 把 PDF 还原成按页的 `text.md` / `pages.json`。负责"读得准"。

CLI 不调用模型，不做学术判断；所有判断由当前会话里的 Agent 完成。数据全部留在本地。

## 为什么是"CLI + Skill"，而不是纯 Skill 或插件

- **纯 Skill 在 dsh 上不成立**：dsh 内置 `read` 只接受 UTF-8 文本，打不开 PDF，必须依赖 PDF 插件。
- **插件不是通用层**：dsh 插件是 Cordis/Node，OpenCode 又是另一套；跨 harness 能用的只有 Markdown skill 和本地 CLI。
- **v0.1 的教训不是"不该有 CLI"**，而是"不该在 CLI 里做有损清洗"。当时 `cleaner.py` 把表 1 压成"4 行碎片，已折叠"，模型仍自信引用 Page 4。

v0.2 的契约反过来：**每个块要么被解析，要么被显式标记，永不静默丢弃。**

- 表格 → Markdown 表格（合并单元格做 fill-down）
- 图 → 图题 + 图内文字单列，并标"顺序不可靠，需回原 PDF 核对"
- 脚注 → 从页面下方第一条标记开始整体切出，含续行
- 每页保留 `<!-- Page N -->` 锚点

## 为什么没有 `engines/` 抽象

先跑了 14 篇、144 页的中文社科语料（`bench/FINDINGS.md`）：

| 指标 | 结果 |
|---|---|
| 含图片 | 0 / 14 |
| 扫描页 | 0 / 14 |
| 含表格 | 3 / 14 |
| 平均字符/页 | 1,553 |

单一 PyMuPDF 覆盖全部样本；真正的失败模式在**行级 block 的排序、分栏、段落重建和脚注切分**，不在抽取引擎。所以只保留一个函数级接缝：

```python
def read_pages(path, pages=None) -> Document: ...
```

将来真出现扫描件，再写 `read_pages_mineru()` 用同一返回类型替换，不建引擎注册表。

## 安装

一行命令（推荐；自动安装 `papermate` CLI，并把 skill 装到检测到的
dsh / OpenCode / Codex / Claude Code）。

**Windows（PowerShell）：**

```powershell
irm https://raw.githubusercontent.com/Leo-jojo/PaperMate/main/install.ps1 | iex
```

**macOS / Linux / WSL：**

```bash
curl -fsSL https://raw.githubusercontent.com/Leo-jojo/PaperMate/main/install.sh | bash
```

脚本会在缺少 `uv` 时自动安装 `uv`，不需要先 `git clone`。也可以从本地项目安装：
`./install.sh --force`（macOS/Linux）或
`powershell -ExecutionPolicy Bypass -File .\install.ps1 -Force`（Windows）。

第一次使用看这份中文操作指南：[`docs/quickstart.zh-CN.md`](docs/quickstart.zh-CN.md)。
v0.4.0 在四个 harness 上的最小实测记录见
[`docs/cross-harness-test.zh-CN.md`](docs/cross-harness-test.zh-CN.md)。

## 用法

```bash
# 1. 解析一篇论文
papermate read paper.pdf --out research-library/papers/2026-10-20__短标题

# 或者：把一批 PDF 放进 research-library/inbox/，一次扫完
papermate scan

# 2. 到 Agent 里说
#    "这批论文哪些值得读"
#    "第 3 篇的方法再讲讲"
#    "帮我准备组会 / 写讲稿"
```

`papermate read` 生成 `text.md`（人读）与 `pages.json`（程序读）。可选 `--pages 1-3,5` 只读部分页面。
`papermate scan` 是幂等的：同一个 PDF（按 sha256）只解析一次，重复扫描会跳过；新论文自动进 `INDEX.md`。

`papermate audit` 扫 `brief.md` / `critique.md` / `notes.md` / `state.md` / `matrix.md`，把每一处「"引文"（Page N）」断言回查到该页——和 `deck check` 用的是同一套查法。引号字形和省略号（……）容忍，概括、错页码、数字转写不容忍。

## 工作区

```
research-library/
  inbox/              # 待读 PDF 放这里，papermate scan 批量解析
  papers/YYYY-MM-DD__短标题/
    source.pdf
    text.md        # CLI：按页文本，表格为 Markdown
    pages.json     # CLI：结构化块
    meta.md        # status / reading_recommendation / user_label
    notes.md       # 阅读笔记（追加）
    state.md       # 读到哪、已形成的问题
    brief.md       # 可选，文献卡片
    critique.md    # 可选
    slides.md      # 可选，组会用的受控 Markdown
    deck.pptx      # 可选，从 slides.md 渲染
  matrix/matrix.md
  weekly/YYYY-WXX.md
```

## 组会 PPT（v0.3）

Agent 写 `slides.md`，CLI 校验并渲染成可编辑 `.pptx`。不调用模型，不上传。

```bash
papermate deck new --matrix research-library/matrix/matrix.md --out talk.slides.md   # 生成骨架
papermate deck new --paper research-library/papers/2026-10-22__短标题 --out talk.slides.md
papermate deck check slides.md --library research-library   # 0 FAIL 才继续
papermate deck build slides.md --library research-library --out deck.pptx
```

`deck new` 还会把 `pages.json` 里已有的图直接做成 `figure` 页（图注原样搬运，必然对得上），每份 deck 最多 4 张，多出来的打印出来而不是丢掉。

讲稿也有种子：`deck new --paper` 会从 `brief.md` 里抽对应小节（研究问题、方法、风险……）写成 `讲稿提示：…`——是待改写的提示，不是成品讲稿。

`bench/deck/` 下有两份金样：`four-paper.slides.md`（多篇综合 14 页）、`single-paper.slides.md`（组会单篇 13 页，含 2 张图）；`negative.slides.md` 必须被拦下。

`deck new` 只搬结构、不搬判断：矩阵共识表每一行成为一页 `claim`（四篇各自的说法成为 bullet），每条分歧轴成为一页 `comparison`，搬不过来的内容（比如 2×2 定位图）直接打印出来，不静默丢弃。缺证据处写成 `待补 | Page ? | 待补`，所以骨架必然卡在 `deck check`，直到有人回 PDF 抄原文。

`deck check` 除了字数和溢出，真正卡住的是两件事：

- `claim` / `bullets` / `quote` / `comparison` 页必须有 `证据：` 块，格式 `来源 | Page N | 原文短句`；
- 带 `--library` 时，**每条引文都要回查到那篇论文 `text.md` 的指定页**。概括被写成引号句、页码错、数字被转写（`90%` 与「百分之九十」）都会让构建失败；
- 写了「原文未提及」「页码待核」直接阻断，不会带病出稿。

`figure` 页会把原图贴进来：区域取自 `pages.json` 里图像层的 bbox（`read.py` 用 PyMuPDF 算出的真实范围），并与该页图注交叉核对。该页没有可用图像层时，放虚线占位框写「需回原 PDF 核对」，不拿"看起来像图"的区块充数。

所以这个工具的保证不是"版式好看"，而是"每一句关于论文的话，都指得出那一页的那句话"。语法见 [`docs/slides-md.md`](docs/slides-md.md)。

## 投稿改格式（v0.4 P0）

用户给原稿 `.docx`、稿约（PDF/DOCX）和样例刊文（PDF）；规则源是自然语言，**仓库不内置任何期刊规则**。Agent 读懂后写 `format.md`，CLI 只量、只验，不改稿：

```bash
papermate docx outline 原稿.docx --out <目录>       # outline.md/json：段落/字体字号/脚注/页眉页脚/元数据/unparsed
papermate style 样例.pdf                             # 样例的字体、字号、版心边距（≈）
papermate docx check 原稿.docx --format format.md --pdf 成品.pdf
```

`format.md` 四块：规则清单（每条带依据）/ 角色标注 / 可判定项 / 需人工确认。`check` 输出 `PASS / FAIL / WARN / UNVERIFIED`：未知键 FAIL，判不了的报 UNVERIFIED，**0 FAIL ≠ 合规**；`--pdf` 才核对页数与脚注显示编号。`apply` 不在 P0（由 Agent 写一次性脚本改版式）。契约见 [`docs/format-md.md`](docs/format-md.md)。

## 已知边界

- **扫描件**：没有 OCR，页面会被标记为"扫描页，需 OCR"，不会假装读过。
- **图**：只把图内文字分离出来，不做图像理解；数字需回原 PDF 核对。
- **复杂表格**：合并单元格只补首列；跨页表、无框线表仍可能出错，标出来而不是猜。
- **不联网**：不调用任何模型 API，不上传论文。
- **PPT**：图只贴原图、不提取图内数据；无主题库、不导出 PDF。字体只写字体名，不嵌入，由打开方替换。

## 基准

- `bench/probe.py`：单篇版面探针
- `bench/run.py`：语料结构分数表
- `bench/regress.py`：v0.2 回归（段落/标题/表/图/脚注/行序/页眉残留）
- `bench/render_check.py`：用 LibreOffice 真渲染，核对估算没算出来的排版问题（重叠、贴边、字体替换）
- `bench/deck_regress.py`：deck 链路回归（正例必须能构建，反例必须被拦）
- `bench/format_regress.py`：format 链路回归（正例 0 FAIL、反例被拦、未知键 FAIL、未解析结构必须报出）
- `bench/FINDINGS.md`：结论与决定

## 文档

- [`docs/quickstart.zh-CN.md`](docs/quickstart.zh-CN.md)：面向文科研究生的安装与操作指南
- [`docs/cross-harness-test.zh-CN.md`](docs/cross-harness-test.zh-CN.md)：v0.4.0 跨 harness 最小实测与问题记录
- [`docs/slides-md.md`](docs/slides-md.md)：`slides.md` 语法、布局与校验规则（P0 契约）
- [`docs/format-md.md`](docs/format-md.md)：投稿改格式的 `format.md` 契约、可判定项与输出口径
- [`docs/papermate-v0.3-ppt-research.md`](docs/papermate-v0.3-ppt-research.md)：v0.3 PPT 生成的调研与架构选择

## 许可

MIT
