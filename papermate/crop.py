"""从源 PDF 裁出图体区域。

只裁 `pages.json` 里记下来的 bbox（`read.py` 用 PyMuPDF 的图像层算出来的真实区域），
认不出图体就返回 None，由渲染层放占位框——不靠"看起来像图"去猜。
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pymupdf

PAD = 4.0  # 留白，避免把图框线切掉
DEFAULT_SCALE = 3.0  # 约 216 dpi

EMPTY_BBOX = (0.0, 0.0, 0.0, 0.0)


def has_bbox(bbox) -> bool:
    return bool(bbox) and (bbox[2] - bbox[0] > 4) and (bbox[3] - bbox[1] > 4)


def crop_png(
    pdf: Path, page: int, bbox, scale: float = DEFAULT_SCALE
) -> bytes | None:
    """裁剪成功返回 PNG 字节，失败（无 bbox / 越界 / 损坏）返回 None。"""

    if not has_bbox(bbox):
        return None
    if not pdf.is_file():
        return None

    try:
        with pymupdf.open(pdf) as doc:
            if not 1 <= page <= doc.page_count:
                return None
            pdf_page = doc[page - 1]
            clip = pymupdf.Rect(
                bbox[0] - PAD, bbox[1] - PAD, bbox[2] + PAD, bbox[3] + PAD
            ) & pdf_page.rect
            if clip.is_empty or clip.width < 8 or clip.height < 8:
                return None
            pix = pdf_page.get_pixmap(
                clip=clip, matrix=pymupdf.Matrix(scale, scale), alpha=False
            )
            return pix.tobytes("png")
    except (pymupdf.FileDataError, RuntimeError, ValueError):
        return None


def lookup(paper_dir: Path, page: int, caption: str) -> tuple | None:
    """在 pages.json 里找到该页 caption 对应的图块 bbox。"""

    path = paper_dir / "pages.json"
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None

    from .verify import squash

    want = squash(caption)
    for page_doc in data.get("pages", []):
        if page_doc.get("page") != page:
            continue
        for block in page_doc.get("blocks", []):
            if block.get("kind") != "figure":
                continue
            have = squash(block.get("caption", ""))
            if want and (want in have or have in want):
                return block.get("bbox")
    return None


def all_figures(paper_dir: Path) -> list[tuple[int, str]]:
    """按页序列出 (页码, 图注)；用于生成骨架。"""

    path = paper_dir / "pages.json"
    if not path.is_file():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    out: list[tuple[int, str]] = []
    for page_doc in data.get("pages", []):
        for block in page_doc.get("blocks", []):
            if block.get("kind") == "figure" and block.get("caption"):
                out.append((int(page_doc.get("page", 0)), block["caption"]))
    return out


def png_size(data: bytes) -> tuple[int, int]:
    if data[:8] != b"\x89PNG\r\n\x1a\n" or len(data) < 24:
        return (0, 0)
    return int.from_bytes(data[16:20], "big"), int.from_bytes(data[20:24], "big")


def page_number(page: str) -> int | None:
    match = re.search(r"(\d+)", page)
    return int(match.group(1)) if match else None
