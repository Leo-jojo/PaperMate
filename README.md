# PaperMate

[简体中文](README.zh-CN.md) | English

A reading toolkit for Chinese social-science papers (CNKI and similar), in two layers:

- **Skill**: reading rhythm, evaluation criteria, notes and talk structure. Owns judgment.
- **CLI**: `papermate read` turns a PDF into page-anchored `text.md` / `pages.json`. Owns fidelity.

The CLI calls no model and makes no academic judgments; the agent in the current session does. All data stays local.

## Why "CLI + Skill" instead of a bare skill or a plugin

- **A bare skill does not work on dsh**: its built-in `read` accepts UTF-8 text only, so PDF needs a plugin.
- **Plugins are not a portable layer**: dsh plugins are Cordis/Node, OpenCode has a different API. Only Markdown skills and a local CLI cross harnesses.
- **v0.1's mistake was not "having a CLI"** — it was the lossy cleaning step inside it. `cleaner.py` collapsed table 1 into "4 fragments, folded", while the model still cited Page 4 with confidence.

v0.2 inverts the contract: **every block is either parsed or explicitly marked. Nothing is dropped silently.**

- Tables → Markdown tables (merged cells are filled down)
- Figures → caption plus chart labels, marked "order unreliable, verify against the PDF"
- Footnotes → cut from the first marker at the bottom of the page, continuation lines included
- Every page keeps a `<!-- Page N -->` anchor

## Why no `engines/` abstraction

We measured 14 papers / 144 pages first (`bench/FINDINGS.md`):

| Metric | Result |
|---|---|
| Papers with images | 0 / 14 |
| Scanned pages | 0 / 14 |
| Papers with tables | 3 / 14 |
| Characters per page | 1,553 |

A single PyMuPDF path covers the corpus. The real failures are line ordering, column layout, paragraph reconstruction and footnote splitting — not the extraction engine. So there is one function-level seam:

```python
def read_pages(path, pages=None) -> Document: ...
```

If scanned PDFs show up later, add `read_pages_mineru()` with the same return type. No engine registry.

## Install

One command (recommended; installs the `papermate` CLI and the skill for detected
dsh / OpenCode / Codex / Claude Code).

**Windows (PowerShell):**

```powershell
irm https://raw.githubusercontent.com/Leo-jojo/PaperMate/main/install.ps1 | iex
```

**macOS / Linux / WSL:**

```bash
curl -fsSL https://raw.githubusercontent.com/Leo-jojo/PaperMate/main/install.sh | bash
```

The installers install `uv` if missing and require no prior `git clone`. Or install from a
local checkout: `./install.sh --force` (macOS/Linux) or
`powershell -ExecutionPolicy Bypass -File .\install.ps1 -Force` (Windows).

New to the tool? Read the Chinese guide for liberal-arts graduate students:
[`docs/quickstart.zh-CN.md`](docs/quickstart.zh-CN.md). A short smoke test across four
harnesses is recorded in [`docs/cross-harness-test.zh-CN.md`](docs/cross-harness-test.zh-CN.md).

## Usage

```bash
# 1. Parse a paper
papermate read paper.pdf --out research-library/papers/2026-10-20__short-title

# Or: drop a batch into research-library/inbox/ and scan once
papermate scan

# 2. Ask the agent
#    "which of these are worth reading"
#    "explain paper 3's method"
#    "prepare a lab-meeting talk"
```

`papermate read` produces `text.md` (for people) and `pages.json` (for programs). `--pages 1-3,5` reads a subset.
`papermate scan` is idempotent: each PDF (by sha256) is parsed once, repeats are skipped, new papers are appended to `INDEX.md`.

`papermate audit` walks `brief.md` / `critique.md` / `notes.md` / `state.md` / `matrix.md` and checks every `"quote"（Page N）` assertion against the page it names — the same lookup `deck check` uses. Quote glyphs and elisions (`……`) are tolerated; paraphrases, wrong pages and transliterated numbers are not.

## Workspace

```
research-library/
  inbox/              # drop PDFs here; `papermate scan` parses the batch
  papers/YYYY-MM-DD__short-title/
    source.pdf
    text.md        # CLI: page-anchored text, tables as Markdown
    pages.json     # CLI: structured blocks
    meta.md        # status / reading_recommendation / user_label
    notes.md       # reading notes (append-only)
    state.md       # where you stopped, open questions
    brief.md       # optional paper card
    critique.md    # optional
    slides.md      # optional, controlled Markdown for the talk
    deck.pptx      # optional, rendered from slides.md
  matrix/matrix.md
  weekly/YYYY-WXX.md
```

## Slides (v0.3)

The agent writes `slides.md`; the CLI checks it and renders an editable `.pptx`. No model is called, nothing is uploaded.

```bash
papermate deck new --matrix research-library/matrix/matrix.md --out talk.slides.md   # scaffold
papermate deck new --paper research-library/papers/2026-10-22__short-title --out talk.slides.md
papermate deck check slides.md --library research-library   # 0 FAIL or stop
papermate deck build slides.md --library research-library --out deck.pptx
```

`deck new` also turns every figure already recorded in `pages.json` into a `figure` page (caption copied verbatim, so it cannot disagree with the source), up to 4 per deck; the rest is reported, not dropped.

Speaker notes get a seed too: `deck new --paper` pulls the matching section out of `brief.md` (research question, method, risks…) and writes it as `讲稿提示：…` — a prompt to rewrite, never a finished script.

Two golden decks live in `bench/deck/`: `four-paper.slides.md` (cross-paper synthesis, 14 pages) and `single-paper.slides.md` (lab-meeting profile, 13 pages, both figures). `negative.slides.md` must be blocked.

`deck new` moves structure, not judgment: each row of the matrix consensus table becomes a `claim` slide with the four papers' positions as bullets, each disagreement axis becomes a `comparison` table, and anything it could not carry over (e.g. a 2×2 positioning diagram) is printed out rather than dropped. Missing evidence is written as `待补 | Page ? | 待补`, so the scaffold fails `deck check` until someone goes back to the PDF.

What `deck check` actually enforces, beyond word counts and overflow:

- every `claim` / `bullets` / `quote` / `comparison` slide must carry an `证据：` block of `source | Page N | 原文短句`;
- with `--library`, **each quote is looked up in that paper's `text.md` on that exact page** — a paraphrased quote, a wrong page, or a transliterated number (`90%` instead of `百分之九十`) fails the build;
- `原文未提及` / `页码待核` markers abort the build instead of shipping into the deck.

`figure` pages embed the actual chart, cropped from the source PDF using the image-layer bbox recorded in `pages.json`, and cross-checked against that page's caption. When a page has no usable image layer, the deck gets a dashed placeholder saying "verify against the original PDF" — never a guess at which region "looks like a chart".

So the guarantee is not "the layout is pretty" — it is "every claim about a paper points at a page where that sentence exists". Grammar: [`docs/slides-md.md`](docs/slides-md.md).

## Journal format checks (v0.4 P0)

The user provides a `.docx` manuscript, a journal's guidelines (PDF/DOCX) and a sample article (PDF).
Rules are natural language and the repository ships none of its own. The agent reads them and writes
`format.md`; the CLI only measures and checks, never edits the manuscript:

```bash
papermate docx outline manuscript.docx --out <dir>   # paragraph/font/footnote/metadata/unparsed dump
papermate style sample.pdf                           # sample font sizes and margins (approx.)
papermate docx check manuscript.docx --format format.md --pdf final.pdf
```

`check` reports `PASS / FAIL / WARN / UNVERIFIED`: unknown keys FAIL, undecidable items are UNVERIFIED,
and 0 FAIL is not a claim of full compliance. P0 has no `papermate format apply`; the agent writes a
one-off script for the layout changes. Contract: [`docs/format-md.md`](docs/format-md.md).

## Known limits

- **Scanned PDFs**: no OCR. The page is flagged as needing OCR instead of pretending to read it.
- **Figures**: labels are separated, but there is no image understanding. Verify numbers against the PDF.
- **Complex tables**: merged cells are filled for the first column only; borderless and cross-page tables can still fail. They are flagged, not guessed.
- **Offline**: no model API calls, no uploads.
- **Slides**: figures are pasted as-is from the PDF (no data extraction from charts), no theme gallery, no PDF export. Fonts are referenced by name, not embedded — the viewer supplies them.

## Benchmarks

- `bench/probe.py`: single-paper layout probe
- `bench/run.py`: corpus structure scorecard
- `bench/regress.py`: v0.2 regression (paragraphs, headings, tables, figures, notes, line order, header leaks)
- `bench/render_check.py`: render a deck with LibreOffice and check the real layout (text collisions, edge overflow, font substitution) against the estimator
- `bench/deck_regress.py`: deck chain regression (positive fixture must build, negative must be blocked)
- `bench/FINDINGS.md`: results and decisions

## Docs

- [`docs/quickstart.zh-CN.md`](docs/quickstart.zh-CN.md): step-by-step guide for Chinese liberal-arts graduate students
- [`docs/cross-harness-test.zh-CN.md`](docs/cross-harness-test.zh-CN.md): v0.4.0 smoke test across dsh / OpenCode / Codex / Claude Code
- [`docs/slides-md.md`](docs/slides-md.md): `slides.md` grammar, layouts and validation rules (P0 contract)
- [`docs/format-md.md`](docs/format-md.md): `format.md` contract for submission formatting checks
- [`docs/papermate-v0.3-ppt-research.md`](docs/papermate-v0.3-ppt-research.md): v0.3 PPT-generation research and architecture rationale

## License

MIT
