"""PaperMate CLI：读取、核对、幻灯片与稿件格式检查。

    python -m papermate read <pdf> [--pages 1-3] [--out DIR]
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import __version__
from .audit import scan as audit_scan
from .deck_build import build_deck, validate_pptx
from .deck_check import check_deck, check_evidence, check_figures, summarize
from .deck_new import check_layouts, from_matrix, from_paper, today
from .deck_spec import Problem, parse_deck
from .docx_outline import outline_docx, render_outline_markdown
from .format_check import check_format, check_generic, summarize as summarize_format
from .format_spec import parse_format
from .pdf_style import render_style_markdown, style_probe
from .read import read_pages
from .render import render_json, render_markdown
from .scan import scan


def cmd_read(args: argparse.Namespace) -> int:
    document = read_pages(args.pdf, pages=args.pages)
    markdown = render_markdown(document)

    if args.out:
        out = Path(args.out)
        out.mkdir(parents=True, exist_ok=True)
        (out / "text.md").write_text(markdown, encoding="utf-8")
        (out / "pages.json").write_text(render_json(document), encoding="utf-8")
        print(f"text.md   {out / 'text.md'}")
        print(f"pages.json {out / 'pages.json'}")
        print(
            f"pages={document.page_count} "
            f"blocks={sum(len(p.blocks) for p in document.pages)} "
            f"tables={sum(p.flags.get('tables', 0) for p in document.pages)} "
            f"notes={sum(p.flags.get('notes', 0) for p in document.pages)}"
        )
    else:
        sys.stdout.write(markdown)
    return 0


def cmd_scan(args: argparse.Namespace) -> int:
    inbox = args.inbox or (args.library / "inbox")
    if not inbox.is_dir():
        print(f"找不到 inbox：{inbox}（先建目录并放入 PDF）", file=sys.stderr)
        return 1

    result = scan(inbox, args.library, force=args.force)
    added = [e for e in result["added"] if not e.get("in_place")]
    refreshed = [e for e in result["added"] if e.get("in_place")]
    for entry in added:
        print(f"added     {entry['slug']}")
    for entry in refreshed:
        print(f"refreshed {entry['slug']}")
    for name, error in result["errors"]:
        print(f"error     {name}: {error}", file=sys.stderr)
    print(
        f"added={len(added)} refreshed={len(refreshed)} "
        f"skipped={result['skipped']} errors={len(result['errors'])} "
        f"library={result['library']}"
    )
    return 0


def _figure_without_library(deck, library) -> list[Problem]:
    """有图块但没给 --library：图只能放占位框，早点说清楚。"""

    if library is not None:
        return []
    count = sum(len(s.figures) for s in deck.slides)
    if not count:
        return []
    return [
        Problem("WARN", "文件", f"{count} 个图块未核对（没给 --library），构建时会放占位框")
    ]


def cmd_deck_check(args: argparse.Namespace) -> int:
    deck, problems = parse_deck(args.slides)
    problems += check_deck(deck)
    if args.library:
        problems += check_evidence(deck, args.library)
        problems += check_figures(deck, args.library)
    problems += _figure_without_library(deck, args.library)
    for problem in problems:
        print(problem)
    print(
        f"{args.slides}  pages={len(deck.slides)}  {summarize(problems)}"
    )
    return 1 if any(p.level == "FAIL" for p in problems) else 0


def cmd_deck_build(args: argparse.Namespace) -> int:
    deck, problems = parse_deck(args.slides)
    problems += check_deck(deck)
    if args.library:
        problems += check_evidence(deck, args.library)
        problems += check_figures(deck, args.library)
    problems += _figure_without_library(deck, args.library)
    for problem in problems:
        print(problem)

    fails = [p for p in problems if p.level == "FAIL"]
    if fails:
        print(f"拒绝构建：{len(fails)} 条 FAIL", file=sys.stderr)
        return 1

    out = args.out or args.slides.with_suffix(".pptx")
    build_deck(deck, out, args.library)
    issues = validate_pptx(
        out, len(deck.slides), sum(1 for s in deck.slides if s.notes)
    )
    for issue in issues:
        print(f"INVALID  {issue}", file=sys.stderr)
    print(
        f"{out}  slides={len(deck.slides)}  notes={sum(1 for s in deck.slides if s.notes)}  "
        f"{'OK' if not issues else f'INVALID={len(issues)}'}"
    )
    return 0 if not issues else 1


def cmd_audit(args: argparse.Namespace) -> int:
    checked, findings = audit_scan(args.library)
    for item in findings:
        rel = item.file.relative_to(args.library)
        print(f"FAIL  {rel}:{item.line}  {item.page}  {item.reason}")
        print(f"      {item.quote[:60]}")
    print(f"checked={checked} failed={len(findings)} library={args.library}")
    return 1 if findings else 0


def cmd_deck_new(args: argparse.Namespace) -> int:
    if bool(args.matrix) == bool(args.paper):
        print("需要且只需要一个来源：--matrix <matrix.md> 或 --paper <论文目录>", file=sys.stderr)
        return 2

    stamp = args.date or today()
    if args.matrix:
        library = args.library or _default_library(args.matrix)
        skeleton = from_matrix(args.matrix, stamp, author=args.author, library=library)
        source = args.matrix.parent.name
    else:
        skeleton = from_paper(args.paper, stamp, author=args.author)
        source = args.paper.name.split("__")[-1][:20]

    out = args.out or Path(f"{_slug(source)}.slides.md")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(skeleton.text, encoding="utf-8")

    deck, problems = parse_deck(out)
    fails = sum(1 for p in problems + check_deck(deck) if p.level == "FAIL")
    bad_layouts = check_layouts(skeleton)
    for layout in bad_layouts:
        print(f"BAD LAYOUT  {layout}", file=sys.stderr)

    print(f"{out}  pages={len(deck.slides)}  FAIL={fails}（骨架，待补是正常的）")
    for item in skeleton.todos:
        print(f"  待补  {item}")
    return 0 if not bad_layouts else 1


def cmd_docx_outline(args: argparse.Namespace) -> int:
    data = outline_docx(args.docx)
    markdown = render_outline_markdown(data)
    if args.out:
        out = Path(args.out)
        out.mkdir(parents=True, exist_ok=True)
        (out / "outline.md").write_text(markdown, encoding="utf-8")
        (out / "outline.json").write_text(
            __import__("json").dumps(data, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        s = data["stats"]
        print(f"outline.md   {out / 'outline.md'}")
        print(f"outline.json {out / 'outline.json'}")
        print(
            f"paragraphs={s['paragraphs']} tables={s['tables']} figures={s['figures']} "
            f"footnotes={s['footnotes']} chars={s['chars_body_no_space']}"
        )
        if data["unparsed"]:
            kinds = ", ".join(u["kind"] for u in data["unparsed"])
            print(f"UNPARSED  {kinds}")
    else:
        sys.stdout.write(markdown)
    return 0


def cmd_docx_check(args: argparse.Namespace) -> int:
    data = outline_docx(args.docx)
    pdf = style_probe(args.pdf) if args.pdf else None
    if args.format:
        spec = parse_format(args.format)
        results = check_format(data, spec, pdf)
    else:
        results = check_generic(data, pdf)
    for result in results:
        print(result)
    print(
        f"{args.docx}  paragraphs={data['stats']['paragraphs']}  "
        f"footnotes={data['stats']['footnotes']}  {summarize_format(results)}"
    )
    return 1 if any(r.level == "FAIL" for r in results) else 0


def cmd_style(args: argparse.Namespace) -> int:
    data = style_probe(args.pdf)
    if args.json:
        import json

        data = dict(data)
        data.pop("pages_text", None)
        print(json.dumps(data, ensure_ascii=False, indent=2))
    else:
        sys.stdout.write(render_style_markdown(data))
    return 0


def _default_library(matrix: Path) -> Path | None:
    """matrix.md 一般放在 <library>/matrix/ 下，默认就去那儿找 papers/。"""

    candidate = matrix.parent.parent
    return candidate if (candidate / "papers").is_dir() else None


def _slug(text: str) -> str:
    keep = [ch for ch in text if ch.isalnum() or ch in "-_"]
    return ("".join(keep) or "deck") + ""


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="papermate",
        description="PaperMate：中文社科 PDF 的按页读取，以及可核对的组会 PPTX。",
    )
    parser.add_argument("--version", action="version", version=__version__)
    sub = parser.add_subparsers(dest="command", required=True)

    read = sub.add_parser("read", help="读取 PDF，输出 text.md / pages.json")
    read.add_argument("pdf", type=Path)
    read.add_argument("--pages", default=None, help='页码范围，如 "1-3,5"')
    read.add_argument("--out", default=None, help="输出目录（省略则打印到 stdout）")
    read.set_defaults(func=cmd_read)

    scan = sub.add_parser("scan", help="批量解析 inbox 里的 PDF，更新 INDEX.md")
    scan.add_argument(
        "inbox",
        nargs="?",
        type=Path,
        default=None,
        help="PDF 目录（默认 <library>/inbox）",
    )
    scan.add_argument(
        "--library", type=Path, default=Path("research-library"), help="工作区目录"
    )
    scan.add_argument("--force", action="store_true", help="重新解析已扫描过的 PDF")
    scan.set_defaults(func=cmd_scan)

    audit = sub.add_parser("audit", help="核对库里的「引文（Page N）」断言")
    audit.add_argument(
        "--library", type=Path, default=Path("research-library"), help="工作区目录"
    )
    audit.set_defaults(func=cmd_audit)

    deck = sub.add_parser("deck", help="把受控 slides.md 转成可编辑 PPTX")
    deck_sub = deck.add_subparsers(dest="deck_command", required=True)

    deck_check = deck_sub.add_parser("check", help="校验 slides.md（证据、字数、溢出）")
    deck_check.add_argument("slides", type=Path)
    deck_check.add_argument(
        "--library", type=Path, default=None, help="回查证据到该库的 text.md（如 research-library）"
    )
    deck_check.set_defaults(func=cmd_deck_check)

    deck_build = deck_sub.add_parser("build", help="渲染为可编辑 PPTX（校验失败则拒绝）")
    deck_build.add_argument("slides", type=Path)
    deck_build.add_argument("--out", type=Path, default=None, help="输出 .pptx（默认同名）")
    deck_build.add_argument(
        "--library", type=Path, default=None, help="回查证据到该库的 text.md"
    )
    deck_build.set_defaults(func=cmd_deck_build)

    deck_new = deck_sub.add_parser("new", help="从 matrix.md / brief.md 生成 slides.md 骨架")
    source = deck_new.add_mutually_exclusive_group()
    source.add_argument("--matrix", type=Path, default=None, help="从文献矩阵生成")
    source.add_argument("--paper", type=Path, default=None, help="从某篇论文目录（brief.md）生成")
    deck_new.add_argument("--out", type=Path, default=None, help="输出 .slides.md")
    deck_new.add_argument("--author", default="", help="汇报人（写进封面）")
    deck_new.add_argument(
        "--library", type=Path, default=None, help="资料库目录（用于把矩阵行解析到论文、取图）"
    )
    deck_new.add_argument("--date", default=None, help="日期 YYYY-MM-DD（默认今天）")
    deck_new.set_defaults(func=cmd_deck_new)

    docx = sub.add_parser("docx", help="倒出 docx 结构，并按 format.md 核对（只量/只验，不改）")
    docx_sub = docx.add_subparsers(dest="docx_command", required=True)

    docx_outline = docx_sub.add_parser("outline", help="导出 outline.md / outline.json")
    docx_outline.add_argument("docx", type=Path)
    docx_outline.add_argument("--out", type=Path, default=None, help="输出目录（省略则打印 Markdown）")
    docx_outline.set_defaults(func=cmd_docx_outline)

    docx_check = docx_sub.add_parser("check", help="按 format.md 核对 docx")
    docx_check.add_argument("docx", type=Path)
    docx_check.add_argument("--format", type=Path, default=None, help="format.md（模型读稿约/样例后的底稿）")
    docx_check.add_argument("--pdf", type=Path, default=None, help="渲染后的 PDF（核对页数、脚注显示编号）")
    docx_check.set_defaults(func=cmd_docx_check)

    style = sub.add_parser("style", help="量样例/成品 PDF 的字体、字号与版心边距（估算）")
    style.add_argument("pdf", type=Path)
    style.add_argument("--json", action="store_true", help="输出 JSON")
    style.set_defaults(func=cmd_style)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
