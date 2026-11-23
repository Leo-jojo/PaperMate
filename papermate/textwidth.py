"""无字体依赖的字宽估算。

本机可能没有任何中文字体（`fc-list :lang=zh` 为空），所以不读字体度量。
中文字形近似正方：1 个全角字符的宽度 ≈ 字号。ASCII 折半。

估算只用于排版溢出检查，宁可保守（多报）也不让文字压出版心。
"""

from __future__ import annotations

import math

# 全角区间：CJK 统一表意文字、CJK 标点、全角符号/字母、表意文字补充
_FULLWIDTH_RANGES = (
    (0x1100, 0x115F),
    (0x2E80, 0x303E),
    (0x3041, 0x33FF),
    (0x3400, 0x4DBF),
    (0x4E00, 0x9FFF),
    (0xA000, 0xA4CF),
    (0xAC00, 0xD7A3),
    (0xF900, 0xFAFF),
    (0xFE30, 0xFE6F),
    (0xFF00, 0xFF60),
    (0xFFE0, 0xFFE6),
    (0x20000, 0x2FA1F),
)

# 行距系数：中文正文常用 1.3–1.5，取 1.4
LINE_SPACING = 1.4


def is_fullwidth(char: str) -> bool:
    code = ord(char)
    return any(low <= code <= high for low, high in _FULLWIDTH_RANGES)


def fullwidth_len(text: str) -> float:
    """按全角字符折算的等效字符数（ASCII 记 0.5）。"""

    return sum(1.0 if is_fullwidth(ch) else 0.5 for ch in text if ch != "\n")


def wrap_lines(text: str, width_pt: float, size_pt: float) -> int:
    """估算文本在给定宽度/字号下占几行。"""

    if width_pt <= 0 or size_pt <= 0:
        return 1
    per_line = width_pt / size_pt
    if per_line < 1:
        return max(1, math.ceil(fullwidth_len(text)))
    total = 0.0
    for paragraph in text.split("\n"):
        total += max(1, math.ceil(fullwidth_len(paragraph) / per_line))
    return int(total)


def height_pt(text: str, width_pt: float, size_pt: float) -> float:
    """估算文本块所需高度（pt）。"""

    return wrap_lines(text, width_pt, size_pt) * size_pt * LINE_SPACING
