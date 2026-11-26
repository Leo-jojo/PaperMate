"""版面几何与排版常量：校验器和渲染器的唯一真源。

单位统一用 pt（1/72 英寸）。16:9 = 960 x 540 pt。

校验器（deck_check）按这里的文本框算溢出，渲染器（deck_build）按同一组矩形摆放，
所以两者不会互相漂移。改版式只改这里。
"""

from __future__ import annotations

from dataclasses import dataclass

PAGE_W = 960.0
PAGE_H = 540.0

MARGIN_L = 64.0
MARGIN_R = 64.0
CONTENT_W = PAGE_W - MARGIN_L - MARGIN_R

FOOTER_Y = 500.0
FOOTER_H = 16.0


@dataclass(frozen=True)
class Box:
    name: str
    x: float
    y: float
    w: float
    h: float
    size: float  # pt


@dataclass(frozen=True)
class Layout:
    name: str
    boxes: tuple[Box, ...]
    footer: bool = True


TITLE = Box("title", MARGIN_L, 180, CONTENT_W, 112, 40)
SUBTITLE = Box("subtitle", MARGIN_L, 300, CONTENT_W, 44, 20)
BYLINE = Box("byline", MARGIN_L, 440, CONTENT_W, 32, 14)

HEAD = Box("title", MARGIN_L, 56, CONTENT_W, 56, 28)
BODY = Box("bullets", MARGIN_L, 132, CONTENT_W, 300, 20)
LEAD = Box("quote", MARGIN_L, 132, CONTENT_W, 120, 26)
BODY_LOW = Box("bullets", MARGIN_L, 270, CONTENT_W, 180, 19)
QUOTE_MAIN = Box("quote", MARGIN_L, 140, CONTENT_W, 180, 24)
TABLE = Box("table", MARGIN_L, 132, CONTENT_W, 300, 13)
STEPS = Box("bullets", MARGIN_L, 160, CONTENT_W, 260, 18)
FIG_AREA = Box("figure", MARGIN_L, 124, CONTENT_W, 296, 13)
CAPTION = Box("caption", MARGIN_L, 426, CONTENT_W, 20, 11)

LAYOUTS: dict[str, Layout] = {
    "title": Layout("title", (TITLE, SUBTITLE, BYLINE), footer=False),
    "section": Layout(
        "section",
        (Box("title", MARGIN_L, 220, CONTENT_W, 90, 34), Box("quote", MARGIN_L, 320, CONTENT_W, 60, 18)),
    ),
    "claim": Layout("claim", (HEAD, LEAD, BODY_LOW)),
    "bullets": Layout("bullets", (HEAD, BODY)),
    "quote": Layout("quote", (HEAD, QUOTE_MAIN, Box("source", MARGIN_L, 340, CONTENT_W, 40, 14))),
    "comparison": Layout("comparison", (HEAD, TABLE)),
    "timeline": Layout("timeline", (HEAD, STEPS)),
    "figure": Layout("figure", (HEAD, FIG_AREA, CAPTION)),
}

# 证据区（除 title / section 外统一放在页面底部）
EVIDENCE = Box("evidence", MARGIN_L, 446, CONTENT_W, 48, 10.5)
EVIDENCE_MAX = 3

# 标题长度上限（全角字符）
TITLE_MAX = 24
BULLET_MAX = 60
BULLETS_MIN = 2
BULLETS_MAX = 4

# 页脚
FOOTER_SIZE = 10
FONT = "微软雅黑"


def box(layout: str, name: str) -> Box:
    for b in LAYOUTS[layout].boxes:
        if b.name == name:
            return b
    raise KeyError(f"{layout} 没有 {name}")
