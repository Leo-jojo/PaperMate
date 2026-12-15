#!/usr/bin/env bash
# 安装 PaperMate CLI 与 skill（macOS / Linux / WSL）。
# 一行安装：
#   curl -fsSL https://raw.githubusercontent.com/Leo-jojo/PaperMate/main/install.sh | bash
# Windows 请在 PowerShell 里使用 install.ps1。
# 用法：
#   ./install.sh                 安装 CLI，并安装 skill 到检测到的用户级目录
#   ./install.sh --all           安装到所有支持的用户级目录（dsh / OpenCode / Codex / Claude Code）
#   ./install.sh --project       只安装 skill 到当前项目目录
#   ./install.sh --target DIR    只安装 skill 到指定目录
#   ./install.sh --force         覆盖已存在的同名 skill
#   ./install.sh --no-cli        跳过 CLI 安装，只安装 skill
#   ./install.sh --version X.Y.Z 指定要下载的版本（远程模式）
set -eo pipefail

VERSION="0.4.0"
FORCE=0
ALL=0
NO_CLI=0
TARGETS=()

usage() {
  cat <<'EOF'
安装 PaperMate CLI 与 skill（macOS / Linux / WSL）。
用法：
  ./install.sh                 安装 CLI，并安装 skill 到检测到的用户级目录
  ./install.sh --all           安装到所有支持的用户级目录（dsh / OpenCode / Codex / Claude Code）
  ./install.sh --project       只安装 skill 到当前项目目录
  ./install.sh --target DIR    只安装 skill 到指定目录
  ./install.sh --force         覆盖已存在的同名 skill
  ./install.sh --no-cli        跳过 CLI 安装，只安装 skill
  ./install.sh --version X.Y.Z 指定要下载的版本（远程模式）
EOF
  exit "${1:-0}"
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --project)
      TARGETS+=(
        "$PWD/.dsh/skills/papermate"
        "$PWD/.agents/skills/papermate"
        "$PWD/.opencode/skills/papermate"
        "$PWD/.claude/skills/papermate"
      )
      shift
      ;;
    --all) ALL=1; shift ;;
    --target)
      [[ $# -ge 2 ]] || { echo "缺少 --target 的参数" >&2; exit 1; }
      TARGETS+=("$2")
      shift 2
      ;;
    --force) FORCE=1; shift ;;
    --no-cli) NO_CLI=1; shift ;;
    --version)
      [[ $# -ge 2 ]] || { echo "缺少 --version 的参数" >&2; exit 1; }
      VERSION="$2"
      shift 2
      ;;
    -h|--help) usage 0 ;;
    *) echo "未知参数：$1" >&2; usage 1 ;;
  esac
done

# ---------- 找到项目源码：本地模式或远程下载 ----------
SCRIPT_DIR=""
if [[ -n "${BASH_SOURCE[0]:-}" && -f "${BASH_SOURCE[0]}" ]]; then
  SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
fi

if [[ -n "$SCRIPT_DIR" && -f "$SCRIPT_DIR/skills/papermate/SKILL.md" ]]; then
  ROOT="$SCRIPT_DIR"
else
  command -v curl >/dev/null 2>&1 || { echo "远程安装需要 curl，请先安装 curl。" >&2; exit 1; }
  command -v tar >/dev/null 2>&1 || { echo "远程安装需要 tar，请先安装 tar。" >&2; exit 1; }
  TMP_DIR="$(mktemp -d "${TMPDIR:-/tmp}/papermate-install.XXXXXX")"
  trap 'rm -rf "$TMP_DIR"' EXIT

  URL="${PAPERMATE_TARBALL_URL:-https://github.com/Leo-jojo/PaperMate/archive/refs/tags/v${VERSION}.tar.gz}"
  echo "下载 PaperMate v${VERSION}..."
  curl -fsSL "$URL" -o "$TMP_DIR/papermate.tar.gz"
  tar -xzf "$TMP_DIR/papermate.tar.gz" -C "$TMP_DIR"
  PYPROJECT="$(find "$TMP_DIR" -name pyproject.toml | head -n 1)"
  [[ -n "$PYPROJECT" ]] || { echo "下载的压缩包结构不对，找不到 pyproject.toml" >&2; exit 1; }
  ROOT="${PYPROJECT%/pyproject.toml}"
fi

SRC="$ROOT/skills/papermate"
[[ -f "$SRC/SKILL.md" ]] || { echo "找不到 $SRC/SKILL.md" >&2; exit 1; }

# ---------- 安装 CLI ----------
if [[ $NO_CLI -eq 0 ]]; then
  if ! command -v uv >/dev/null 2>&1; then
    command -v curl >/dev/null 2>&1 || { echo "需要 curl 来安装 uv；也可先手动安装 Python 与 uv。" >&2; exit 1; }
    echo "未检测到 uv，正在安装 uv..."
    curl -LsSf https://astral.sh/uv/install.sh | sh
    export PATH="$HOME/.local/bin:$PATH"
  fi
  command -v uv >/dev/null 2>&1 || {
    echo "uv 安装后仍不在 PATH 中。请重开终端，或手动把 ~/.local/bin 加入 PATH 后再运行。" >&2
    exit 1
  }

  echo "安装/更新 papermate CLI..."
  uv tool install --force --quiet "$ROOT"

  if [[ ":$PATH:" != *":$HOME/.local/bin:"* ]]; then
    uv tool update-shell >/dev/null 2>&1 || true
    export PATH="$HOME/.local/bin:$PATH"
    echo "已把 ~/.local/bin 加入 PATH（可能需要重开终端才生效）。"
  fi
  if command -v papermate >/dev/null 2>&1; then
    echo "已安装 papermate $(papermate --version)"
  else
    echo "提示：CLI 已装在 ~/.local/bin/papermate，但当前 shell 的 PATH 还没有它；请重开终端或执行 export PATH=\"\$HOME/.local/bin:\$PATH\"。" >&2
  fi
fi

# ---------- 选择 skill 安装目录 ----------
if [[ ${#TARGETS[@]} -eq 0 && $ALL -eq 1 ]]; then
  TARGETS=(
    "$HOME/.dsh/skills/papermate"
    "$HOME/.config/opencode/skills/papermate"
    "$HOME/.codex/skills/papermate"
    "$HOME/.claude/skills/papermate"
  )
fi

if [[ ${#TARGETS[@]} -eq 0 ]]; then
  if command -v dsh >/dev/null 2>&1 || [[ -d "$HOME/.dsh" ]]; then
    TARGETS+=("$HOME/.dsh/skills/papermate")
  fi
  if command -v opencode >/dev/null 2>&1 || [[ -d "$HOME/.config/opencode" ]]; then
    TARGETS+=("$HOME/.config/opencode/skills/papermate")
  fi
  if command -v codex >/dev/null 2>&1 || [[ -d "$HOME/.codex" ]]; then
    TARGETS+=("$HOME/.codex/skills/papermate")
  fi
  if command -v claude >/dev/null 2>&1 || [[ -d "$HOME/.claude" ]]; then
    TARGETS+=("$HOME/.claude/skills/papermate")
  fi
  if [[ ${#TARGETS[@]} -eq 0 ]]; then
    # 没检测到具体 harness 时安装到通用 .agents 目录，方便之后启用。
    TARGETS+=("$HOME/.agents/skills/papermate")
  fi
fi

for dst in "${TARGETS[@]}"; do
  if [[ -e "$dst" && $FORCE -ne 1 ]]; then
    echo "已存在，跳过：$dst（用 --force 覆盖）"
    continue
  fi
  rm -rf "$dst"
  mkdir -p "$(dirname "$dst")"
  cp -R "$SRC" "$dst"
  echo "已安装 skill：$dst"
done

# 旧版 install.sh 会装到 ~/.agents/skills；Codex 同时扫描该目录和自己的
# ~/.codex/skills，会列出两份同名 skill。只提示，不替用户删除。
if [[ -e "$HOME/.agents/skills/papermate" ]]; then
  for dst in "${TARGETS[@]}"; do
    if [[ "$dst" != "$HOME/.agents/skills/papermate" ]]; then
      echo "提示：检测到旧位置 $HOME/.agents/skills/papermate，可能让 Codex 列出重复 skill。确认无其他工具依赖后可删除它。" >&2
      break
    fi
  done
fi

if [[ $NO_CLI -eq 0 ]] && ! command -v papermate >/dev/null 2>&1; then
  cat >&2 <<'EOF'

注意：当前 PATH 里还没有 papermate CLI。重开终端后再运行 `papermate --version` 检查；
若仍找不到，执行 `uv tool update-shell`，或临时执行：
  export PATH="$HOME/.local/bin:$PATH"
EOF
fi

cat <<'EOF'

下一步：
  重启 Agent（或新开会话），在放论文的文件夹里直接说“帮我读一下这篇论文”。
  dsh 也可以用 /papermate 触发。
  OpenCode / Codex / Claude Code 直接说需求即可，必要时说“用 papermate 技能读这篇论文”。
EOF
