# PaperMate v0.4.0 跨 harness 最小实测记录

- 日期：2026-12-15
- 环境：WSL / Linux，Python 3.11，uv 0.11.26
- 被测 CLI：`papermate 0.4.0`（由 `dist/papermate-0.4.0-py3-none-any.whl` 通过 `uv tool install` 安装）
- 测试论文：中文社科 PDF 一篇（3 页，知网来源），仅读第 1 页
- 测试方式：每个 harness 在独立临时工作目录中接收同一条自然语言请求，不点名 skill：
  > 帮我读一下当前目录的 paper.pdf，只基于第 1 页做个最小粗读：告诉我论文标题、一句话概括、
  > 阅读建议（skip/skim/cautious_close_read/important_close_read），并给出你依据的页码。
  > 只做读取，不要修改其他文件。

## 结果

| Harness | 版本 | 是否自动加载 skill | 是否调用 CLI | 关键结果 | 退出码 |
|---|---|---|---|---|---|
| OpenCode | v2.5.1 | 是 | `papermate --version` → 0.4.0；`papermate read paper.pdf --pages 1 --out ...` | 正确标题；建议 `skim`；依据 Page 1 | 0 |
| Codex | 0.169.0 | 是（读取 `~/.codex/skills` 的 `SKILL.md`） | `papermate --version` → 0.4.0；`papermate read ...` | 正确标题；建议 `skim`；依据 Page 1 | 0 |
| Claude Code | 2.1.312 | 是 | 读取 `papermate read` 输出（通过 Bash） | 正确标题；建议 `skim`；依据 Page 1 | 0 |
| dsh | 0.2.2-rc.5（headless） | 是 | `papermate read ...`（临时目录受限后改用 stdout） | 正确标题；建议 `skim`；依据 Page 1 | 0 |

四个 harness 均能从自然语言请求自动触发 papermate skill，并在最后引用 `Page 1`。

## 实测中发现的问题与处理

1. **版本号不一致**：`pyproject.toml` 和 CLI 是 `0.4.0`，但 `papermate/__init__.py` 仍是 `0.3.0`。
   → 已统一从 `papermate.__version__` 读取版本。

2. **`install.sh` 只覆盖旧目录**：原来只安装到 `~/.dsh/skills` 和 `~/.agents/skills`，
   OpenCode / Codex / Claude Code 的用户级 skill 目录没有覆盖；本机旧 skill 还是 10 月的版本。
   → 默认按已安装 harness 检测并安装到各自目录；新增 `--all`；提示旧版 `~/.agents` 副本。

3. **Codex 重复列出同名 skill**：同时安装到 `~/.codex/skills` 与 `~/.agents/skills` 时，
   Codex 0.169 的技能列表出现两条 `papermate`。
   → `--all` 不再写入 `~/.agents`；默认仅检测具体 harness；保留旧目录提示。

4. **CLI 不在 PATH**：只在仓库的 `.venv` 里安装时，Agent 调用 `papermate` 会失败。
   → `install.sh` 安装后检查并提示用 `uv tool install .`；操作指南给出明确的 PATH 排查步骤。

5. **dsh 沙箱下 `/tmp` 跨命令不可见**：Agent 把 `papermate read --out` 写到 `/tmp` 后，
   下一次工具调用读不到该目录，最后改用不写 `--out` 的 stdout 输出。
   → 在 `skills/papermate/SKILL.md` 中补充：单页核对可省略 `--out` 直接输出到 stdout；
   临时目录尽量放在当前工作区内。

6. **dsh headless 缺凭证**：未设置 `DEEPSEEK_API_KEY` 时 dsh headless 报 `MISSING_CREDENTIAL`。
   → 属于 harness 自身配置，已写入操作指南的准备步骤。

## 安装器的平台检查

目标用户主要在 Windows 和 macOS，因此另做了两层检查：

- **Windows 原生**：新增 `install.ps1`（PowerShell 5.1 / 7），一行命令
  `irm .../install.ps1 | iex`；自动下载 tag zip、按需安装 uv、安装 CLI 并把 skill
  复制到检测到的 Agent 目录，自动处理用户 PATH。脚本保持纯 ASCII、无 BOM，避免
  Windows PowerShell 5.1 代码页与 `irm | iex` 的 BOM 解析问题。
  - 已在 **真实 Windows PowerShell 5.1.26100** 上通过 `irm .../main/install.ps1 | iex`
    验证：下载 tag zip、解压、复制 skill 到指定目录成功（用 `PAPERMATE_NO_CLI=1`
    与临时 target，避免改动 Windows 用户环境）。
  - CLI 安装分支另用便携版 PowerShell 7.4.6 在 Linux 上模拟验证通过（`uv tool install`、
    PATH 处理、skill 复制）。Windows 上完整的 uv/CLI 安装尚未在真实机器上执行。
- **macOS/Linux**：`install.sh` 去掉了 bash 4 才有的 `mapfile` 和 `-u`，避免 macOS
  自带 bash 3.2 报错；LTS/Linux 环境已实测本地与远程安装。

## 仍待改进（未在本次 release 中解决）

- 尚无 GitHub Actions 自动发布/跨平台测试；本次是本地 WSL + Linux 最小实测。
- Windows 上完整的 CLI（uv）安装分支未在真实 Windows 机器上跑过（skill 安装已实测）；
  macOS 未在真实 Mac 上跑过。
- 没有在真实长对话中测试组会 PPT 与投稿改格式的完整 Agent 流程（CLI 回归 `bench/` 全通过）。
- 各 harness 对 skill 的目录缓存/重载行为不同，安装/升级后统一建议重启 Agent。
