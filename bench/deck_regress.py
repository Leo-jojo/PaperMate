"""deck 链路回归：正例必须 0 FAIL，反例必须拦下来。

    python bench/deck_regress.py [--library research-library]

与 bench/regress.py 同一思路：不做人工判断，只看"该过的过、该拦的拦"。
"""

from __future__ import annotations

import argparse
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from papermate.crop import all_figures
from papermate.deck_build import build_deck, validate_pptx
from papermate.deck_check import check_deck, check_evidence, check_figures
from papermate.deck_new import LAYOUTS as NEW_LAYOUTS
from papermate.deck_new import from_matrix, from_paper, read_matrix
from papermate.deck_spec import parse_deck

FIXTURES = ROOT / "bench" / "deck"


def run(path: Path, library: Path | None) -> tuple[int, int, int]:
    deck, problems = parse_deck(path)
    problems += check_deck(deck)
    if library:
        problems += check_evidence(deck, library)
        problems += check_figures(deck, library)
    fails = [p for p in problems if p.level == "FAIL"]
    warns = [p for p in problems if p.level == "WARN"]
    return len(deck.slides), len(fails), len(warns)


def _pictures(path: Path) -> int:
    from pptx import Presentation

    prs = Presentation(str(path))
    return sum(
        1
        for slide in prs.slides
        for shape in slide.shapes
        if shape.shape_type is not None and int(shape.shape_type) == 13
    )


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--library", type=Path, default=ROOT / "research-library")
    args = ap.parse_args()
    library = args.library if args.library.is_dir() else None

    rows = []
    ok = True

    for path in sorted(FIXTURES.glob("*.slides.md")):
        expect_fail = path.name.startswith("negative")
        slides, fails, warns = run(path, library)
        passed = (fails > 0) if expect_fail else (fails == 0)
        ok &= passed

        note = ""
        if not expect_fail and fails == 0:
            with tempfile.TemporaryDirectory() as tmp:
                deck, _ = parse_deck(path)
                if library:
                    check_evidence(deck, library)
                out = Path(tmp) / "deck.pptx"
                build_deck(deck, out, library)
                issues = validate_pptx(
                    out, len(deck.slides), sum(1 for s in deck.slides if s.notes)
                )
                note = "reopen OK" if not issues else f"reopen: {len(issues)} issue"
                ok &= not issues
                if library and note == "reopen OK":
                    want = sum(1 for s in deck.slides if s.figures)
                    got = _pictures(out)
                    if want != got:
                        note = f"pictures {got}/{want} MISMATCH"
                        ok = False
                    else:
                        note = f"reopen OK, pictures {got}/{want}"

        rows.append(
            (
                path.name,
                slides,
                fails,
                warns,
                "expect FAIL" if expect_fail else "expect OK",
                "PASS" if passed else "FAIL",
                note,
            )
        )

    # deck new 生成的骨架必须能被自己的解析器读回去（否则骨架会静默失真）
    matrix = ROOT / "research-library" / "matrix" / "matrix.md"
    if matrix.is_file():
        skel = from_matrix(matrix, "2026-01-01", library=ROOT / "research-library")
        path = Path(tempfile.mkdtemp()) / "skel.slides.md"
        path.write_text(skel.text, encoding="utf-8")
        deck, problems = parse_deck(path)
        seen = {s.layout for s in deck.slides}
        figures = sum(1 for s in deck.slides if s.figures)
        ok_new = (
            not problems
            and len(deck.slides) >= 3
            and seen <= NEW_LAYOUTS
            and not any("讲稿" in p.message for p in problems)
        )
        ok &= ok_new
        rows.append(
            (
                "deck new --matrix",
                len(deck.slides),
                0,
                len(skel.todos),
                "roundtrip OK",
                "PASS" if ok_new else "FAIL",
                f"figures={figures} consensus={len(read_matrix(matrix).consensus)}",
            )
        )

    paper = next(
        (
            p
            for p in sorted((ROOT / "research-library" / "papers").iterdir())
            if (p / "brief.md").is_file() and all_figures(p)
        ),
        None,
    )
    if paper is not None:
        skel = from_paper(paper, "2026-01-01")
        path = Path(tempfile.mkdtemp()) / "paper.slides.md"
        path.write_text(skel.text, encoding="utf-8")
        deck, problems = parse_deck(path)
        figures = sum(1 for s in deck.slides if s.figures)
        want_figures = min(len(all_figures(paper)), 4)
        ok_new = not problems and len(deck.slides) >= 3 and figures == want_figures
        ok &= ok_new
        rows.append(
            (
                "deck new --paper",
                len(deck.slides),
                0,
                len(skel.todos),
                "roundtrip OK",
                "PASS" if ok_new else "FAIL",
                f"figures={figures} {paper.name.split('__')[-1][:10]}",
            )
        )

    width = max(len(r[0]) for r in rows) if rows else 10
    for name, slides, fails, warns, expect, verdict, note in rows:
        print(
            f"{name:<{width}}  slides={slides:<3} fails={fails:<3} warns={warns:<3} "
            f"{expect:<12} {verdict}  {note}"
        )

    print("OK" if ok else "MISMATCH")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
