# 安装 PaperMate CLI 与 skill（Windows PowerShell 5.1 / PowerShell 7）。
# 一行安装（在 PowerShell 里执行）：
#   irm https://raw.githubusercontent.com/Leo-jojo/PaperMate/main/install.ps1 | iex
# 更新（覆盖已有 skill）：
#   $env:PAPERMATE_FORCE=1; irm https://raw.githubusercontent.com/Leo-jojo/PaperMate/main/install.ps1 | iex
# 参数也可通过环境变量设置：PAPERMATE_FORCE=1、PAPERMATE_ALL=1、PAPERMATE_NO_CLI=1、
# PAPERMATE_PROJECT=1、PAPERMATE_TARGET=<目录>、PAPERMATE_VERSION=<版本>。

$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"
try { [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12 } catch {}

$Version = if ($env:PAPERMATE_VERSION) { $env:PAPERMATE_VERSION } else { "0.4.0" }
$All = ($env:PAPERMATE_ALL -eq "1")
$Force = ($env:PAPERMATE_FORCE -eq "1")
$NoCli = ($env:PAPERMATE_NO_CLI -eq "1")
$Project = ($env:PAPERMATE_PROJECT -eq "1")
$CustomTarget = $env:PAPERMATE_TARGET

# 也支持从文件运行：.\install.ps1 -Force / -All / -Project / -NoCli / -Target DIR / -Version X
for ($i = 0; $i -lt $args.Count; $i++) {
  switch -Regex ($args[$i]) {
    '^(-|--)(all)$' { $All = $true }
    '^(-|--)(force)$' { $Force = $true }
    '^(-|--)(no-cli)$' { $NoCli = $true }
    '^(-|--)(project)$' { $Project = $true }
    '^(-|--)(version)$' { if ($i + 1 -lt $args.Count) { $i++; $Version = $args[$i] } }
    '^(-|--)(target)$' { if ($i + 1 -lt $args.Count) { $i++; $CustomTarget = $args[$i] } }
    default { throw "未知参数：$($args[$i])" }
  }
}

$HomeDir = $HOME
if (-not $HomeDir) { $HomeDir = [Environment]::GetFolderPath("UserProfile") }
$PathSep = [IO.Path]::PathSeparator.ToString()

function Join-Parts([string]$Base, [string[]]$Parts) {
  $p = $Base
  foreach ($part in $Parts) { $p = Join-Path $p $part }
  return $p
}

$TempDir = Join-Parts ([IO.Path]::GetTempPath()) @("papermate-install-$([Guid]::NewGuid().ToString('N'))")
New-Item -ItemType Directory -Force -Path $TempDir | Out-Null

try {
  $SourceUrl = $env:PAPERMATE_TARBALL_URL
  if (-not $SourceUrl) {
    $SourceUrl = "https://github.com/Leo-jojo/PaperMate/archive/refs/tags/v$Version.zip"
  }
  $Archive = Join-Parts $TempDir @("papermate.zip")
  Write-Host "下载 PaperMate v$Version..."
  if (Test-Path -LiteralPath $SourceUrl) {
    Copy-Item -LiteralPath $SourceUrl -Destination $Archive
  } else {
    Invoke-WebRequest -UseBasicParsing -Uri $SourceUrl -OutFile $Archive
  }
  Expand-Archive -LiteralPath $Archive -DestinationPath $TempDir -Force

  $Pyproject = Get-ChildItem -Path $TempDir -Recurse -Filter "pyproject.toml" -File | Select-Object -First 1
  if (-not $Pyproject) { throw "下载的压缩包结构不对，找不到 pyproject.toml" }
  $Root = $Pyproject.Directory.FullName
  $Src = Join-Parts $Root @("skills", "papermate")
  if (-not (Test-Path -LiteralPath (Join-Parts $Src @("SKILL.md")))) {
    throw "找不到 skills/papermate/SKILL.md"
  }

  # ---------- 安装 CLI ----------
  if (-not $NoCli) {
    $uv = Get-Command uv -ErrorAction SilentlyContinue
    if (-not $uv) {
      Write-Host "未检测到 uv，正在安装 uv..."
      Invoke-RestMethod -Uri "https://astral.sh/uv/install.ps1" | Invoke-Expression
      $uvBin = Join-Parts $HomeDir @(".local", "bin")
      if (Test-Path -LiteralPath $uvBin) { $env:PATH = "$uvBin$PathSep$env:PATH" }
      $uv = Get-Command uv -ErrorAction SilentlyContinue
    }
    if (-not $uv) {
      throw "uv 安装后仍不在 PATH 中。请重开 PowerShell 后再运行本命令。"
    }

    Write-Host "安装/更新 papermate CLI..."
    & uv tool install --force --quiet $Root

    $BinDir = Join-Parts $HomeDir @(".local", "bin")
    $pathParts = $env:PATH -split [regex]::Escape($PathSep)
    if ($pathParts -notcontains $BinDir) {
      $env:PATH = "$BinDir$PathSep$env:PATH"
      if ($env:OS -eq "Windows_NT") {
        $userPath = [Environment]::GetEnvironmentVariable("Path", "User")
        $userParts = @()
        if ($userPath) { $userParts = $userPath -split [regex]::Escape($PathSep) }
        if ($userParts -notcontains $BinDir) {
          if ($userPath) {
            $newUserPath = "$userPath$PathSep$BinDir"
          } else {
            $newUserPath = $BinDir
          }
          [Environment]::SetEnvironmentVariable("Path", $newUserPath, "User")
          Write-Host "已把 $BinDir 加入用户 PATH（新开终端后生效）。"
        }
      }
    }

    $pm = Get-Command papermate -ErrorAction SilentlyContinue
    if ($pm) {
      $ver = (& papermate --version) 2>$null
      Write-Host "已安装 papermate $ver"
    } else {
      Write-Host "提示：CLI 已装在 $BinDir，但当前 PowerShell 的 PATH 还没有它；请重开终端。"
    }
  }

  # ---------- 选择 skill 安装目录 ----------
  $Targets = @()
  if ($CustomTarget) {
    $Targets += $CustomTarget
  } elseif ($Project) {
    $base = (Get-Location).Path
    $Targets += (Join-Parts $base @(".dsh", "skills", "papermate"))
    $Targets += (Join-Parts $base @(".agents", "skills", "papermate"))
    $Targets += (Join-Parts $base @(".opencode", "skills", "papermate"))
    $Targets += (Join-Parts $base @(".claude", "skills", "papermate"))
  } elseif ($All) {
    $Targets += (Join-Parts $HomeDir @(".dsh", "skills", "papermate"))
    $Targets += (Join-Parts $HomeDir @(".config", "opencode", "skills", "papermate"))
    $Targets += (Join-Parts $HomeDir @(".codex", "skills", "papermate"))
    $Targets += (Join-Parts $HomeDir @(".claude", "skills", "papermate"))
  } else {
    if ((Get-Command dsh -ErrorAction SilentlyContinue) -or (Test-Path -LiteralPath (Join-Parts $HomeDir @(".dsh")))) {
      $Targets += (Join-Parts $HomeDir @(".dsh", "skills", "papermate"))
    }
    if ((Get-Command opencode -ErrorAction SilentlyContinue) -or (Test-Path -LiteralPath (Join-Parts $HomeDir @(".config", "opencode")))) {
      $Targets += (Join-Parts $HomeDir @(".config", "opencode", "skills", "papermate"))
    }
    if ((Get-Command codex -ErrorAction SilentlyContinue) -or (Test-Path -LiteralPath (Join-Parts $HomeDir @(".codex")))) {
      $Targets += (Join-Parts $HomeDir @(".codex", "skills", "papermate"))
    }
    if ((Get-Command claude -ErrorAction SilentlyContinue) -or (Test-Path -LiteralPath (Join-Parts $HomeDir @(".claude")))) {
      $Targets += (Join-Parts $HomeDir @(".claude", "skills", "papermate"))
    }
    if ($Targets.Count -eq 0) {
      $Targets += (Join-Parts $HomeDir @(".agents", "skills", "papermate"))
    }
  }

  foreach ($Dst in $Targets) {
    if ((Test-Path -LiteralPath $Dst) -and (-not $Force)) {
      Write-Host "已存在，跳过：$Dst（设置 PAPERMATE_FORCE=1 或用 -Force 覆盖）"
      continue
    }
    if (Test-Path -LiteralPath $Dst) { Remove-Item -LiteralPath $Dst -Recurse -Force }
    New-Item -ItemType Directory -Force -Path (Split-Path -Parent $Dst) | Out-Null
    Copy-Item -LiteralPath $Src -Destination $Dst -Recurse -Force
    Write-Host "已安装 skill：$Dst"
  }

  $Legacy = Join-Parts $HomeDir @(".agents", "skills", "papermate")
  if (Test-Path -LiteralPath $Legacy) {
    $usesLegacy = $false
    foreach ($t in $Targets) { if ($t -ieq $Legacy) { $usesLegacy = $true } }
    if (-not $usesLegacy) {
      Write-Host "提示：检测到旧位置 $Legacy，可能让 Codex 列出重复 skill。确认无其他工具依赖后可删除它。"
    }
  }

  Write-Host ""
  Write-Host "下一步："
  Write-Host "  重启 Agent（或新开会话），在放论文的文件夹里直接说「帮我读一下这篇论文」。"
  Write-Host "  dsh 也可以用 /papermate 触发。"
  Write-Host "  OpenCode / Codex / Claude Code 直接说需求即可，必要时说「用 papermate 技能读这篇论文」。"
} finally {
  if (Test-Path -LiteralPath $TempDir) {
    Remove-Item -LiteralPath $TempDir -Recurse -Force -ErrorAction SilentlyContinue
  }
}
