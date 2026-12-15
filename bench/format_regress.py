"""format 链路回归：正例应 0 FAIL，反例应被拦住。

    python bench/format_regress.py

用例清单见 `bench/format/cases.md`（文件不存在则跳过该条）。另外跑两条自造反例：
未知可判定项键、原稿含 outline 不认识的结构（文本框）。

与 `bench/deck_regress.py` 同一思路：不做人工判断，只看"该过的过、该拦的拦"。
"""

from __future__ import annotations

import argparse
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from papermate.docx_outline import outline_docx
from papermate.format_check import check_format
from papermate.format_spec import parse_format
from papermate.pdf_style import style_probe

CASES = ROOT / "bench" / "format" / "cases.md"


def parse_cases(path: Path) -> list[dict]:
    cases = []
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or not line.startswith("- "):
            continue
        line = line[2:].strip()
        parts = [p.strip().strip("`") for p in line.split("|")]
        if len(parts) < 4:
            continue
        cases.append(
            {
                "docx": parts[0],
                "format": parts[1],
                "pdf": parts[2] or None,
                "expect": parts[3],
                "note": parts[4] if len(parts) > 4 else "",
            }
        )
    return cases


def run_case(case: dict) -> tuple[bool, str]:
    docx = ROOT / case["docx"]
    fmt = ROOT / case["format"]
    pdf = ROOT / case["pdf"] if case["pdf"] else None
    if not docx.exists() or not fmt.exists() or (pdf and not pdf.exists()):
        return True, "skip（文件不在）"
    outline = outline_docx(docx)
    spec = parse_format(fmt)
    pdf_data = style_probe(pdf) if pdf else None
    results = check_format(outline, spec, pdf_data)
    fails = [r for r in results if r.level == "FAIL"]
    passed = (len(fails) == 0) if case["expect"] == "pass" else (len(fails) > 0)
    return passed, f"fails={len(fails)} expect={case['expect']}"


def test_unknown_key() -> tuple[bool, str]:
    with tempfile.TemporaryDirectory() as tmp:
        fmt = Path(tmp) / "bad.format.md"
        fmt.write_text(
            "---\npaper: x\n---\n\n## 可判定项\n\n- not_a_real_key: 1 | R1\n",
            encoding="utf-8",
        )
        spec = parse_format(fmt)
        fails = [p for p in spec.problems if p.level == "FAIL"]
        return len(fails) > 0, f"unknown key fails={len(fails)}"


def test_unparsed() -> tuple[bool, str]:
    """往 docx 正文里塞一个文本框标记，outline 必须报 UNPARSED，check 必须 FAIL。"""
    src = ROOT / "tmp" / "数字法院与社会治理战略转型的未来进路_交大法学投稿版_匿名.docx"
    if not src.exists():
        return True, "skip（样例 docx 不在）"
    with tempfile.TemporaryDirectory() as tmp:
        bad = Path(tmp) / "textbox.docx"
        with zipfile.ZipFile(src) as zin, zipfile.ZipFile(bad, "w", zipfile.ZIP_DEFLATED) as zout:
            for item in zin.infolist():
                data = zin.read(item.filename)
                if item.filename == "word/document.xml":
                    text = data.decode("utf-8")
                    # 放在 </w:body> 前，避免段落序号错位干扰断言
                    text = text.replace(
                        "<w:sectPr",
                        "<w:p><w:r><w:txbxContent/></w:r></w:p><w:sectPr",
                        1,
                    )
                    data = text.encode("utf-8")
                zout.writestr(item, data)
        outline = outline_docx(bad)
        kinds = [u["kind"] for u in outline["unparsed"]]
        spec = parse_format(ROOT / "tmp" / "交大法学.format.md")
        fmt = Path(tmp) / "no_sha.format.md"
        text = (ROOT / "tmp" / "交大法学.format.md").read_text(encoding="utf-8")
        fmt.write_text(
            "\n".join(l for l in text.splitlines() if not l.startswith("source_sha256")),
            encoding="utf-8",
        )
        spec = parse_format(fmt)
        results = check_format(outline, spec)
        fails = [r for r in results if r.level == "FAIL"]
        ok = "textbox" in kinds and len(fails) > 0
        return ok, f"unparsed={kinds} fails={len(fails)}"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cases", type=Path, default=CASES)
    args = ap.parse_args()

    rows: list[tuple[str, bool, str]] = []
    if args.cases.exists():
        for case in parse_cases(args.cases):
            ok, note = run_case(case)
            rows.append((case["note"] or case["docx"], ok, note))
    rows.append(("format.md 未知键必须 FAIL", *test_unknown_key()))
    rows.append(("docx 文本框必须进 unparsed 并被拦住", *test_unparsed()))

    width = max(len(name) for name, _, _ in rows)
    ok_all = True
    for name, ok, note in rows:
        ok_all &= ok
        print(f"{'OK  ' if ok else 'FAIL'}  {name:<{width}}  {note}")
    print(f"cases={len(rows)} {'ALL OK' if ok_all else 'FAILED'}")
    return 0 if ok_all else 1


if __name__ == "__main__":
    raise SystemExit(main())
