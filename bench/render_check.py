"""把 pptx 渲染成 PDF，用真实排版结果核对估算。

`deck check` 的溢出是**估算**（不读字体度量），这个脚本是唯一的实证：
LibreOffice 真渲染一遍，再查文字有没有互相压住、有没有贴边、页数对不对。

    python bench/render_check.py <deck.pptx> [--soffice PATH] [--png DIR]

找不到 LibreOffice 就跳过（退出码 0），不当作失败。
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

import pymupdf

# 常见位置：PATH 里的 soffice、Windows 上的 LibreOffice、WSL 挂载的路径
CANDIDATES = (
    "soffice",
    "/usr/bin/soffice",
    "/usr/lib/libreoffice/program/soffice",
    "/mnt/c/neo/program/soffice.exe",
)

VALID_SOFFICE = "/libreoffice/program/soffice"


def find_soffice(explicit: str | None) -> str | None:
    if explicit:
        return explicit if Path(explicit).exists() or shutil.which(explicit) else None
    env = os.environ.get("PAPERMATE_SOFFICE")
    if env and Path(env).exists():
        return env
    for candidate in CANDIDATES:
        if candidate.endswith(VALID_SOFFICE) and not Path("/mnt/c").exists():
            continue
        if Path(candidate).exists() and candidate != "soffice":
            return candidate
        found = shutil.which(candidate)
        if found:
            return found
    return None


def _windows(soffice: str) -> bool:
    return soffice.endswith(".exe")


def _as_soffice_path(soffice: str, path: Path) -> str:
    """Windows 版 soffice 看不见 /tmp 和 /home，路径要换一遍。"""

    if not _windows(soffice):
        return str(path)
    result = subprocess.run(
        ["wslpath", "-w", str(path.resolve())], check=False, capture_output=True
    )
    return result.stdout.decode("utf-8", "replace").strip() or str(path)


def workdir_for(soffice: str) -> Path:
    """Windows 版要把临时目录放在 Windows 可见的位置。"""

    if not _windows(soffice):
        return Path(tempfile.mkdtemp(prefix="papermate-render-"))
    import getpass

    candidates = [
        os.environ.get("PAPERMATE_WIN_TEMP"),
        f"/mnt/c/Users/{getpass.getuser()}/AppData/Local/Temp",
        "/mnt/c/Windows/Temp",
    ]
    for candidate in candidates:
        if not candidate:
            continue
        root = Path(candidate)
        if root.is_dir() and os.access(root, os.W_OK):
            return Path(tempfile.mkdtemp(prefix="papermate-render-", dir=root))
    raise RuntimeError("Windows 上找不到可写的临时目录（设 PAPERMATE_WIN_TEMP）")


def to_pdf(soffice: str, deck: Path, outdir: Path) -> Path:
    """转 PDF。路径按 soffice 所在平台翻译。"""

    target = outdir / f"{deck.stem}.pdf"
    out = _as_soffice_path(soffice, outdir)
    # file URL 必须用正斜杠，file:///C:\... 会被 soffice 静默拒掉
    profile = "file:///" + out.replace("\\", "/").lstrip("/") + "/lo"
    args = [soffice, "--headless", f"-env:UserInstallation={profile}"]
    args += ["--convert-to", "pdf", "--outdir", out, _as_soffice_path(soffice, deck)]
    # Windows 版 soffice 往 stdout 写 GBK，不能 text=True
    result = subprocess.run(args, check=False, capture_output=True, timeout=300)
    if not target.exists():
        detail = (result.stdout + result.stderr).decode("utf-8", "replace").strip()
        raise RuntimeError(f"转换失败：{detail[:200]}")
    return target


def analyze(pdf: Path, expected_pages: int, png_dir: Path | None) -> list[str]:
    problems: list[str] = []
    doc = pymupdf.open(str(pdf))
    if doc.page_count != expected_pages:
        problems.append(f"页数不符：pptx {expected_pages} 页，渲染 {doc.page_count} 页")

    fonts: set[str] = set()
    for page_no in range(1, doc.page_count + 1):
        page = doc[page_no - 1]
        width, height = page.rect.width, page.rect.height
        for font in page.get_fonts(full=True):
            fonts.add(font[3].split("+")[-1])

        blocks = [
            (float(b[0]), float(b[1]), float(b[2]), float(b[3]), str(b[4]))
            for b in page.get_text("blocks")
            if b[6] == 0 and str(b[4]).strip()
        ]
        for x0, y0, x1, y1, text in blocks:
            if x0 < 18 or y0 < 12 or x1 > width - 18 or y1 > height - 6:
                problems.append(
                    f"P{page_no} 文字贴边或出界：{text.strip()[:18]!r} "
                    f"({x0:.0f},{y0:.0f},{x1:.0f},{y1:.0f})"
                )
        for a in range(len(blocks)):
            for b in range(a + 1, len(blocks)):
                ax0, ay0, ax1, ay1, at = blocks[a]
                bx0, by0, bx1, by1, bt = blocks[b]
                if min(ax1, bx1) - max(ax0, bx0) > 6 and min(ay1, by1) - max(ay0, by0) > 4:
                    problems.append(
                        f"P{page_no} 文字重叠：{at.strip()[:14]!r} / {bt.strip()[:14]!r}"
                    )

        if png_dir is not None:
            png_dir.mkdir(parents=True, exist_ok=True)
            pix = page.get_pixmap(matrix=pymupdf.Matrix(2, 2))
            pix.save(png_dir / f"slide-{page_no:02d}.png")

    if fonts:
        report = "、".join(sorted(fonts))
        print(f"字体：{report}")
        if not any("YaHei" in f or "Hei" in f or "Song" in f or "Noto" in f for f in fonts):
            problems.append("没有中文字体命中，可能被替换成了西文字体")
    return problems


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("deck", type=Path)
    ap.add_argument("--soffice", default=None)
    ap.add_argument("--png", type=Path, default=None, help="同时导出 PNG 到该目录")
    args = ap.parse_args()

    soffice = find_soffice(args.soffice)
    if soffice is None:
        print("没找到 LibreOffice，跳过渲染核对（可用 --soffice 指定，或设 PAPERMATE_SOFFICE）")
        return 0

    from pptx import Presentation

    expected = len(Presentation(str(args.deck)).slides._sldIdLst)

    workdir = workdir_for(soffice)
    try:
        pdf = to_pdf(soffice, args.deck, workdir)
        problems = analyze(pdf, expected, args.png)
    finally:
        shutil.rmtree(workdir, ignore_errors=True)

    for problem in problems:
        print(f"FAIL  {problem}")
    print(f"{args.deck.name}  pages={expected}  {'OK' if not problems else f'FAIL={len(problems)}'}")
    return 0 if not problems else 1


if __name__ == "__main__":
    raise SystemExit(main())
