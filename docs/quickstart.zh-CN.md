# PaperMate 操作指南（文科研究生版）

PaperMate 是一个**论文共读工具**：它不自己聊天，也不调用模型，而是负责把中文社科 PDF
按页读准，再配合你正在用的 Agent（dsh / OpenCode / Codex / Claude Code）完成粗读、精读、
质量判断、文献矩阵、组会 PPT 和投稿格式核对。

论文、笔记和生成的 PPT 都保存在你自己的电脑里。CLI 不上传任何文件。

---

## 1. 适合谁

**目前主要面向**：社会管理、公共管理、基层治理等方向的中文社科研究生，尤其是需要读知网 PDF、
做组会汇报、写文献综述、按期刊稿约改格式的同学。

**也适用**：其他人文社科方向、以有文本层的中文 PDF 为主的读者。理工科论文、英文论文或扫描件
不是当前主要优化对象（扫描件没有 OCR，会明确提示需要回原 PDF 核对）。

你不需要会编程，但需要能在终端里复制、粘贴几行命令。

---

## 2. 第一次安装

### 2.1 先准备一个能正常对话的 Agent

下面四个任选一个即可（也可以都装）：

| Agent | 启动方式（示例） |
|---|---|
| dsh | `npx @deepseek-ai/dsh web` 或 `dsh tui` |
| OpenCode | `opencode` |
| Codex | `codex` |
| Claude Code | `claude` |

先确认它本身能正常回答一句话；如果 Agent 还没有登录或配置模型 API key，先把它配好。
例如 dsh 的 headless 模式需要 `DEEPSEEK_API_KEY`，或在 dsh web 的 Models 页面配置。

### 2.2 一行命令安装 PaperMate（CLI + Skill）

**Windows（PowerShell）**：在开始菜单打开 PowerShell，粘贴并执行：

```powershell
irm https://raw.githubusercontent.com/Leo-jojo/PaperMate/main/install.ps1 | iex
```

如果是在 `cmd.exe` 里，用这一行：

```bat
powershell -ExecutionPolicy Bypass -c "irm https://raw.githubusercontent.com/Leo-jojo/PaperMate/main/install.ps1 | iex"
```

**macOS / Linux / WSL**：在终端粘贴并执行：

```bash
curl -fsSL https://raw.githubusercontent.com/Leo-jojo/PaperMate/main/install.sh | bash
```

> Windows 用户不需要安装 WSL，也不需要打开 Git Bash；上面的 PowerShell 命令是原生安装。
> macOS 自带终端（zsh / bash）和 curl 即可，不需要先装 Homebrew。

安装脚本会自动完成：

1. 下载 PaperMate v0.4.0 源码包；
2. 如果电脑里没有 `uv`，自动安装 `uv`；
3. 安装 `papermate` 命令行工具（需要 Python 3.10+，`uv` 会自动处理）；
4. 检测你装过的 Agent，把 skill 放进对应目录。

不需要先 `git clone`，也不需要手动改 PATH。Windows 看到 `Installed papermate 0.4.0` 和
`Installed skill: ...`，macOS/Linux 看到 `已安装 papermate 0.4.0` 和 `已安装 skill：...`
就完成了。**然后重开终端并重启 Agent（或新开会话）。**

执行后可以检查一下：

```powershell
papermate --version        # Windows PowerShell
```

```bash
papermate --version        # macOS / Linux
```

如果提示找不到 `papermate`：先重开终端。Windows 安装脚本会把
`%USERPROFILE%\.local\bin` 加进用户 PATH；macOS/Linux 可执行 `uv tool update-shell`，
或临时 `export PATH="$HOME/.local/bin:$PATH"`。

<details>
<summary>如果一行命令不方便：下载 release 手动安装</summary>

**Windows**：解压 `papermate-0.4.0.zip` 或 release 压缩包，在解压目录打开 PowerShell：

```powershell
powershell -ExecutionPolicy Bypass -File .\install.ps1 -Force
```

**macOS / Linux**：解压 `papermate-0.4.0.tar.gz`：

```bash
tar -xzf papermate-0.4.0.tar.gz
cd papermate-0.4.0
./install.sh --force
```

脚本同样会安装 CLI 和 skill。也可以只在项目目录里安装：

```bash
./install.sh --all --force       # 安装到四个 Agent 的目录
./install.sh --project --force   # 只安装到当前文件夹的项目级 skill 目录
./install.sh --target ~/某目录   # 安装到指定目录
./install.sh --no-cli --force    # 只装 skill，不更新 CLI
```

</details>

各 Agent 的 skill 安装位置（Windows 把 `~` 理解为 `C:\Users\你的用户名`）：

| Agent | Skill 安装位置（用户级） |
|---|---|
| dsh | `~/.dsh/skills/papermate/` |
| OpenCode | `~/.config/opencode/skills/papermate/` |
| Codex | `~/.codex/skills/papermate/` |
| Claude Code | `~/.claude/skills/papermate/` |

> 升级提醒：旧版安装脚本曾安装到 `~/.agents/skills/papermate`。如果脚本提示存在旧位置，
> 确认没有其他工具依赖后可以删掉旧目录，避免 Codex 在技能列表里显示两份 papermate。

---

## 3. 开始使用：三步

### 第一步：建一个固定的论文工作文件夹

建议单独建一个文件夹，以后每次都在这里打开 Agent，笔记和矩阵会一直累积在同一个资料库：

```bash
mkdir -p ~/我的论文/research-library/inbox
cd ~/我的论文
```

把要读的 PDF 放进 `~/我的论文/research-library/inbox/`。

### 第二步：在这个文件夹里启动 Agent

例如：

```bash
cd ~/我的论文
opencode        # 或 dsh tui / codex / claude
```

### 第三步：直接用中文提要求

不需要记内部文件名，直接说你要什么。例如：

```text
帮我读一下 inbox 里的论文，先做 30 秒粗读
```

Agent 会先调用 `papermate` 把 PDF 转成按页的 `text.md`，然后按 30 秒粗读格式给出判断，
并停下来问你想深入哪一部分。确认后才写入笔记。

第一次验证时可以只读第 1 页，速度快、消耗少：

```text
只基于第 1 页粗读这篇论文：告诉我标题、一句话概括、阅读建议和依据页码
```

---

## 4. 常用场景速查

| 你想做什么 | 可以对 Agent 说 | 生成/保存 |
|---|---|---|
| 判断这篇值不值得读 | “这篇论文靠不靠谱？水不水？能不能引用？” | `critique.md` |
| 一起精读某一段 | “一起读这段 / 这个理论什么意思 / 帮我批判一下” | 追加 `notes.md`、`state.md` |
| 多篇横向比较 | “这几篇放一起比一比，有什么共识和分歧？” | `matrix/matrix.md` |
| 写文献综述/找选题 | “帮我写综述 / 这几篇能引出什么题目？” | `review.md` |
| 给导师汇报本周进度 | “这周读了什么，帮我整理周报” | `weekly/YYYY-WXX.md` |
| 准备组会汇报/PPT | “组会讲这篇，帮我列大纲和讲稿，做成 PPT” | `slides.md` → `deck.pptx` |
| 按期刊格式改稿 | “按这个稿约和样例，把这篇 docx 改成投稿格式” | `format.md` + 改好的 `.docx` |
| 保存某个判断 | “记一下这个想法 / 保存这个判断” | 追加 `notes.md`、`state.md` |

### 组会 PPT 的保证

Agent 写 `slides.md` 后，会运行：

```bash
papermate deck check slides.md --library research-library
papermate deck build slides.md --library research-library --out deck.pptx
```

只有 `deck check` 显示 **0 FAIL** 才会生成 PPT。它会逐条把引文回查到 `text.md` 的指定页；
页码错、把概括写成引号句、数字转写（如把「百分之九十」写成 `90%`）都会被拦下。

### 投稿改格式的边界

- 只改版式、结构标记、引注体例和元数据，**不改正文句子**。
- 规则来自你提供的稿约、样例和口头补充，仓库不内置任何期刊规则。
- 交付前运行 `papermate docx check 原稿.docx --format format.md --pdf 成品.pdf`。
- `UNVERIFIED` 不是通过：它表示 CLI 判不了，需要你按提示人工确认。

---

## 5. 如何核对结果

PaperMate 的核心承诺不是“说得像”，而是**每一句关于论文的话都指得出原文那一页的那句话**。

- `text.md` 里每页都有 `<!-- Page N -->` 页码锚点。
- 保存了笔记/卡片/矩阵后，可以让 Agent 或自己运行：

  ```bash
  papermate audit --library research-library
  ```

  返回 `failed=0` 才说明库里引号里的引文都能在对应页找到。
- 引文必须字面可回查。自己想概括的内容不要加引号；不确定的位置写「页码待核」；
  原文没说的写「原文未提及」。

### 已知边界

- **扫描件**：没有 OCR，会被标成“扫描页，需 OCR”，不会假装读过。
- **图和复杂表格**：图和表格结构可能不完整，关键数字请回原 PDF 核对，不要只信提取文本。
- **不替代你读论文**：它适合做初筛、定位证据、整理结构和格式检查，最终学术判断仍由你负责。
- **隐私**：PaperMate CLI 本身不联网、不上传；但 Agent 对话仍会经过你所选模型服务商，
  未发表稿件或匿名评审材料请按学校/期刊要求处理。

---

## 6. 四个 Agent 的使用差异

下面是 v0.4.0 在 WSL 中做的最小实测（版本与结果见
[`docs/cross-harness-test.zh-CN.md`](cross-harness-test.zh-CN.md)）：

| Agent | 实测版本 | Skill 目录 | 触发方式 | 备注 |
|---|---|---|---|---|
| dsh | 0.2.2-rc.5 | `~/.dsh/skills/` | `/papermate` 或直接说需求 | headless 模式需配置 API key；`/tmp` 在单次命令沙箱里可能不共享 |
| OpenCode | v2.5.1 | `~/.config/opencode/skills/` | 直接说需求 | 本机已实测自动加载 papermate skill |
| Codex | 0.169.0 | `~/.codex/skills/` | 直接说需求 | 同时扫描 `~/.agents/skills/`，不要两处都装 |
| Claude Code | 2.1.312 | `~/.claude/skills/` | `/papermate` 或直接说需求 | `--allowedTools` 需允许 Bash 才能调用 CLI |

共同点：它们都读取标准 `SKILL.md`，再通过终端调用同一个本地 `papermate` 命令。这也是为什么
PaperMate 选择 **CLI + Skill**，而不是为每个 Agent 写插件：skill 和命令行可以跨 harness 复用；
插件接口各家不同，换一个 Agent 往往要重写。

代价是：需要单独安装 CLI，并且 Agent 需要被允许执行终端命令。第一次若 Agent 没有调用 skill，
直接说“用 papermate 技能来读这篇论文”即可。

---

## 7. 常见问题

**Windows 一定要装 WSL 吗？**

不需要。Windows 10/11 自带的 PowerShell 就可以运行 `install.ps1`，CLI 也是原生 Windows 版。
只有当你使用的 Agent 本身安装在 WSL 里时，才在 WSL 终端里用 macOS/Linux 那条命令；
注意此时 skill 装在 WSL 的用户目录里，供 WSL 中的 Agent 使用。

**Agent 好像没发现 papermate skill**

1. 确认安装路径里有 `SKILL.md`：`ls ~/.config/opencode/skills/papermate/SKILL.md`（其他 Agent 换对应路径）。
2. 重启 Agent / 新开会话。
3. 直接说：“请使用 papermate skill 读 paper.pdf”。

**提示 `papermate: command not found`**

先运行 `uv tool update-shell` 并重开终端，或临时 `export PATH="$HOME/.local/bin:$PATH"`；
再执行 `papermate --version` 确认是 `0.4.0`。

**Agent 说找不到 PDF 或生成到奇怪的地方**

确认你是在放论文的那个文件夹里启动 Agent 的；把 PDF 放进该目录下的
`research-library/inbox/`，再让 Agent 运行 `papermate scan` 或直接读 PDF。

**引用核对失败**

按报错回到 `text.md` 对应页，原文抄写；常见原因是页码差一页、把概括写成引号句、
把「百分之九十」写成 `90%`。不要靠改页码交差。

**上下文太长 / 对话变慢**

让 Agent 把当前状态写进 `state.md`，然后新开会话继续；不要在一个会话里硬撑读完整批论文。

**更新 PaperMate**

Windows（PowerShell）重新执行一行命令并覆盖已有 skill：

```powershell
$env:PAPERMATE_FORCE=1; irm https://raw.githubusercontent.com/Leo-jojo/PaperMate/main/install.ps1 | iex
```

macOS / Linux 重新执行一行命令并加上 `--force`：

```bash
curl -fsSL https://raw.githubusercontent.com/Leo-jojo/PaperMate/main/install.sh | bash -s -- --force
```

如果你是从 Git 仓库本地安装的：

```bash
cd PaperMate
git pull
./install.sh --force
```
