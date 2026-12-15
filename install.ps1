# PaperMate installer for Windows PowerShell 5.1 / PowerShell 7.
# One-line install (in PowerShell):
#   irm https://raw.githubusercontent.com/Leo-jojo/PaperMate/main/install.ps1 | iex
# Upgrade (overwrite existing skill):
#   $env:PAPERMATE_FORCE=1; irm https://raw.githubusercontent.com/Leo-jojo/PaperMate/main/install.ps1 | iex
# Options can also be set through environment variables:
#   PAPERMATE_FORCE=1, PAPERMATE_ALL=1, PAPERMATE_NO_CLI=1, PAPERMATE_PROJECT=1,
#   PAPERMATE_TARGET=<dir>, PAPERMATE_VERSION=<version>
# This file is intentionally ASCII-only without BOM so that both local execution on
# Windows PowerShell 5.1 and `irm ... | iex` work on every system code page.

$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"
try { [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12 } catch {}

$Version = if ($env:PAPERMATE_VERSION) { $env:PAPERMATE_VERSION } else { "0.4.0" }
$All = ($env:PAPERMATE_ALL -eq "1")
$Force = ($env:PAPERMATE_FORCE -eq "1")
$NoCli = ($env:PAPERMATE_NO_CLI -eq "1")
$Project = ($env:PAPERMATE_PROJECT -eq "1")
$CustomTarget = $env:PAPERMATE_TARGET

# Also support running as a file: .\install.ps1 -Force / -All / -Project / -NoCli / -Target DIR / -Version X
for ($i = 0; $i -lt $args.Count; $i++) {
  switch -Regex ($args[$i]) {
    '^(-|--)(all)$' { $All = $true }
    '^(-|--)(force)$' { $Force = $true }
    '^(-|--)(no-cli)$' { $NoCli = $true }
    '^(-|--)(project)$' { $Project = $true }
    '^(-|--)(version)$' { if ($i + 1 -lt $args.Count) { $i++; $Version = $args[$i] } }
    '^(-|--)(target)$' { if ($i + 1 -lt $args.Count) { $i++; $CustomTarget = $args[$i] } }
    default { throw "Unknown option: $($args[$i])" }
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
  Write-Host "Downloading PaperMate v$Version..."
  if (Test-Path -LiteralPath $SourceUrl) {
    Copy-Item -LiteralPath $SourceUrl -Destination $Archive
  } else {
    Invoke-WebRequest -UseBasicParsing -Uri $SourceUrl -OutFile $Archive
  }
  Expand-Archive -LiteralPath $Archive -DestinationPath $TempDir -Force

  $Pyproject = Get-ChildItem -Path $TempDir -Recurse -Filter "pyproject.toml" -File | Select-Object -First 1
  if (-not $Pyproject) { throw "Invalid archive: pyproject.toml not found" }
  $Root = $Pyproject.Directory.FullName
  $Src = Join-Parts $Root @("skills", "papermate")
  if (-not (Test-Path -LiteralPath (Join-Parts $Src @("SKILL.md")))) {
    throw "skills/papermate/SKILL.md not found"
  }

  # ---------- Install CLI ----------
  if (-not $NoCli) {
    $uv = Get-Command uv -ErrorAction SilentlyContinue
    if (-not $uv) {
      Write-Host "uv not found; installing uv..."
      Invoke-RestMethod -Uri "https://astral.sh/uv/install.ps1" | Invoke-Expression
      $uvBin = Join-Parts $HomeDir @(".local", "bin")
      if (Test-Path -LiteralPath $uvBin) { $env:PATH = "$uvBin$PathSep$env:PATH" }
      $uv = Get-Command uv -ErrorAction SilentlyContinue
    }
    if (-not $uv) {
      throw "uv is still not in PATH after installation. Reopen PowerShell and run this command again."
    }

    Write-Host "Installing/updating papermate CLI..."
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
          Write-Host "Added $BinDir to user PATH (reopen terminal to take effect)."
        }
      }
    }

    $pm = Get-Command papermate -ErrorAction SilentlyContinue
    if ($pm) {
      $ver = (& papermate --version) 2>$null
      Write-Host "Installed papermate $ver"
    } else {
      Write-Host "Note: CLI is installed at $BinDir, but not in current PowerShell PATH; reopen terminal."
    }
  }

  # ---------- Choose skill targets ----------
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
      Write-Host "Already exists, skipped: $Dst (set PAPERMATE_FORCE=1 or pass -Force to overwrite)"
      continue
    }
    if (Test-Path -LiteralPath $Dst) { Remove-Item -LiteralPath $Dst -Recurse -Force }
    New-Item -ItemType Directory -Force -Path (Split-Path -Parent $Dst) | Out-Null
    Copy-Item -LiteralPath $Src -Destination $Dst -Recurse -Force
    Write-Host "Installed skill: $Dst"
  }

  $Legacy = Join-Parts $HomeDir @(".agents", "skills", "papermate")
  if (Test-Path -LiteralPath $Legacy) {
    $usesLegacy = $false
    foreach ($t in $Targets) { if ($t -ieq $Legacy) { $usesLegacy = $true } }
    if (-not $usesLegacy) {
      Write-Host "Note: found legacy location $Legacy. Delete it if no other tool depends on it to avoid duplicate skills in Codex."
    }
  }

  Write-Host ""
  Write-Host "Next steps:"
  Write-Host "  Restart your Agent (or open a new session), then in the folder with your papers say:"
  Write-Host "  `"Help me read this paper.`" (dsh can also use /papermate)"
} finally {
  if (Test-Path -LiteralPath $TempDir) {
    Remove-Item -LiteralPath $TempDir -Recurse -Force -ErrorAction SilentlyContinue
  }
}
