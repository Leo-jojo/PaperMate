# AGENTS.md —— PaperMate 接入说明

本项目有两个产物：

- `skills/papermate/`：与工具无关的共读 skill（判断、流程、模板）
- `papermate/`：按页读取 PDF 的 CLI（`papermate read`），不调用模型

v0.3 起多了 `slides.md` → 可编辑 PPTX 的本地渲染（`papermate deck`），同样不调用模型；版式在 `deck_theme.py`，语法在 `docs/slides-md.md`。

v0.1 的旧 CLI 已封存在 `v0.1-final` tag；v0.2 只保留按页读取，不做 `engines/` 抽象。

## 接入方式

| 工具 | 做法 |
|---|---|
| dsh | `./install.sh` → `~/.dsh/skills/papermate/`，用 `/papermate` 或自然语言触发 |
| OpenCode | `./install.sh` → `~/.config/opencode/skills/papermate/`（`--project` → `.opencode/skills/`） |
| Codex | `./install.sh` → `~/.codex/skills/papermate/`（Codex 也扫描 `~/.agents/skills/`，不要两处都装） |
| Claude Code | `./install.sh` → `~/.claude/skills/papermate/`，用 `/papermate` 或自然语言触发 |
| 其他 / API | 把 `skills/papermate/SKILL.md` 放进系统提示或项目指令文件 |

skill 靠目录扫描发现，`dsh plugin add` 不安装 skill。`./install.sh` / `install.ps1` 会同时安装 CLI 与检测到的 harness skill；
一行远程安装：Windows PowerShell 用 `irm https://raw.githubusercontent.com/Leo-jojo/PaperMate/main/install.ps1 | iex`，
macOS / Linux / WSL 用 `curl -fsSL https://raw.githubusercontent.com/Leo-jojo/PaperMate/main/install.sh | bash`。
操作指南见 `docs/quickstart.zh-CN.md`，v0.4.0 实测见 `docs/cross-harness-test.zh-CN.md`。

## 读取流程

1. `papermate --version` 确认 CLI 可用。
2. 单篇：`papermate read <pdf> --out research-library/papers/YYYY-MM-DD__短标题`。
3. 一批：把 PDF 放进 `research-library/inbox/`，运行 `papermate scan`（幂等，重复的 PDF 会跳过）。
4. 读生成的 `text.md`：带 `<!-- Page N -->`，表格是 Markdown，图内文字单列。
5. 标了「扫描页 / 需回原 PDF 核对 / 顺序不可靠」的地方，回原文件确认，不要从残片推断。
6. 核对既有笔记：`papermate audit --library research-library`，把库里「"引文"（Page N）」的断言回查原文，非零即有不实引用。
7. 组会：`papermate deck new --matrix <matrix.md>`（或 `--paper <目录>`）生成骨架 → 补判断与证据 → `papermate deck check <slides.md> --library research-library`（0 FAIL）→ `papermate deck build`。
8. 投稿改格式：`papermate style <样例.pdf>` + `papermate docx outline <原稿.docx>` 量出样例版式与原稿结构 → Agent 读稿约/样例后写 `format.md` → 改版式（P0 由 Agent 写一次性脚本）→ `papermate docx check <原稿.docx> --format format.md --pdf <成品.pdf>`（0 FAIL 才可交付；UNVERIFIED 不计通过）。契约见 `docs/format-md.md`。

CLI 不可用时，才退回会话里的按页 PDF 工具或用户粘贴的文本。

## Agent 使用本项目时的硬性规则

1. **CLI 优先**：用 `papermate read` 生成的 `text.md`，不要临时手写脚本把 PDF 转文本。有损转换会静默丢掉表格、图注和脚注。
2. 判断基于原文，给「章节标题 + 原文短句」；页码以 `<!-- Page N -->` 为准，不确定就标「页码待核」；信息不足写「原文未提及」。
3. 表格和图是证据：表格按行列读，图内文字只作线索；读不清就说「需回原 PDF 核对」。
4. 保存判断时**追加**到 `notes.md` / `state.md`，不覆盖用户内容；`meta.md` 的受控字段保持 YAML 合法。
5. **引文必须字面可回查**：`papermate audit` 与 `papermate deck check --library` 共用 `verify.py`；引号字形与省略号（……）容忍，概括、错页码、数字转写不容忍。`deck check --library` 会把每条证据回查到 `text.md` 的指定页；核对不过就回原文抄写，不许改页码交差。
6. 数据不出本地：不上传论文或笔记到任何第三方服务。

## 维护

- 读取逻辑在 `papermate/`：`read.py`（编排）、`layout.py`（行/栏/段/脚注）、`tables.py`、`figures.py`、`render.py`。
- 图：`read.py` 把 PyMuPDF 图像层的 bbox 记进 `pages.json` 的 figure 块；`crop.py` 只按这个 bbox 裁，裁不出就放占位框。
- 引用核对：`verify.py`（单条回查）、`audit.py`（全库扫描断言的引文）、`deck_check.py` 复用同一套匹配。
- PPT 链路：`deck_new.py`（从 matrix/brief 生成骨架）、`deck_spec.py`（语法解析）、`deck_check.py`（校验＋引用核对）、`verify.py`（回查 text.md）、`textwidth.py`（无字体依赖字宽）、`deck_theme.py`（几何与排版常量的唯一真源）、`deck_build.py`（python-pptx 渲染＋重开校验）。
- 改版式只改 `deck_theme.py`；校验与渲染共用同一组矩形，不要各写一份。
- 中文字体不嵌入，只写字体名；溢出估算不读字体度量（本机可能没有中文字体）。
- 只保留一个函数级接缝 `read_pages()`；不要引入引擎注册表，除非基准测试证明单一 PyMuPDF 不够。
- 改版面逻辑后跑 `bench/regress.py`，要求：行序倒置 0、页眉残留 0、短段不显著增加。
- 溢出的第一道是估算（`textwidth.py`，不读字体度量），第二道是实证：`python bench/render_check.py <deck.pptx>` 用 LibreOffice 真渲染成 PDF，查文字重叠、贴边、页数、字体替换。改了 `deck_theme.py` 的几何必须跑一次。
- 改 deck 语法/版式/校验后跑 `bench/deck_regress.py`：`four-paper` 与 `single-paper` 必须 0 FAIL、能重开、图数相符，`negative` 必须被拦，`deck new` 两种来源都要能往返。
- 改 skill 只改 `skills/papermate/`（正文 + `templates/`）。
- 稿件格式核对（v0.4 P0）：`docx_outline.py`（倒出 docx 结构，不认识的进 `unparsed`）、`pdf_style.py`（样例/成品版式探针）、`format_spec.py`（解析 Agent 写的 `format.md`）、`format_check.py`（按可判定项核对）。CLI 只量、只验，不改稿；规则是用户输入的自然语言，仓库不内置任何期刊规则。契约在 `docs/format-md.md`。改断言/解析后跑 `bench/format_regress.py`（正例 0 FAIL、反例必须被拦、未知键必须 FAIL、文本框必须进 unparsed）。
