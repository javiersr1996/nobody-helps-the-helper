#!/usr/bin/env python
# ruff: noqa: E501  (the page's HTML keeps its lines long)
"""Builds the viewer's two subpages: reports/why_it_is_hard.html and reports/run_it.html.

Usage: uv run python scripts/notes_page.py

The public site serves them at /notes/ and /run/, one click from the viewer. The first prints
docs/HARD.md and the second the entry's part of docs/RUN.md (up to "Earlier work"), section by
section, through `second_help_page.md_html`: each page is its document, laid out, and cannot say
anything else.
The numbers of the band and of the bars are read from the committed files
(reports/drive_like_touches.json, reports/label_round5_scores.csv, label_sample4.json and the
coach's labels through `hard_cases`); no dataset is needed.

Layout: sections side by side on a wide screen (three columns of notes, two of commands), one
column on a phone; round 5 first and full width, with the share the provider names no drive on
for each way a touch ends.
"""

from __future__ import annotations

import argparse
import csv
import html
import json
import re
from pathlib import Path

from label_round6 import pooled_inside
from second_help_page import REPO_URL, md_html

ROOT = Path(__file__).resolve().parents[1]
REPORTS = ROOT / "reports"
OUT = REPORTS / "why_it_is_hard.html"
OUT_RUN = REPORTS / "run_it.html"
FEATURED = "6."  # the section shown first and full width: the drives the provider does not list


def sections(text: str, mark: str) -> tuple[str, list[tuple[str, str]]]:
    """(what stands before the first `mark` heading, [(heading, body)]) of a Markdown text."""
    parts = re.split(rf"^{re.escape(mark)} (.+)$", text, flags=re.M)
    return parts[0], [(parts[i].strip(), parts[i + 1]) for i in range(1, len(parts), 2)]


def numbers() -> dict:
    """What the band and the bars print, from the committed files."""
    count = json.loads((REPORTS / "drive_like_touches.json").read_text(encoding="utf-8"))
    with (REPORTS / "label_round5_scores.csv").open(encoding="utf-8", newline="") as f:
        rows = {r["test"]: r for r in csv.DictReader(f)}
    page = json.loads((REPORTS / "label_sample4.json").read_text(encoding="utf-8"))
    cells = [seen for d in page["drives"] for frame in d["detected"] for seen in frame]
    with (REPORTS / "label_round6_scores.csv").open(encoding="utf-8", newline="") as f:
        far = next(r for r in csv.DictReader(f) if r["band"] == "far")
    pooled = pooled_inside()
    return {"far": int(far["k"]), "far_n": int(far["n"]), "pooled": pooled[0],
            "pooled_n": pooled[1], "missed": count["not_a_drive"], "candidates": count["candidates"],
            "said": int(rows["missed_is_drive"]["k"]), "shown": int(rows["missed_is_drive"]["n"]),
            "control": int(rows["control_is_drive"]["k"]),
            "control_n": int(rows["control_is_drive"]["n"]),
            "floor": int(float(rows["missed_is_drive"]["estimate_lo"])),
            "estimated": f"{100 * (1 - sum(cells) / len(cells)):.1f} %",
            "endings": {e: v for e, v in count["not_a_drive_by_ending"].items() if e != "other"}}


def card(title: str, body: str, cls: str = "card") -> str:
    return f'<article class="{cls}"><h2>{html.escape(title, quote=False)}</h2>{md_html(body)}</article>'


def fill(body: str, title: str, description: str, tokens: dict[str, str]) -> str:
    page = HEAD.replace("__TITLE__", title).replace("__DESCRIPTION__", description) + body
    for token, val in {"__REPO__": REPO_URL, **tokens}.items():
        page = page.replace(token, val)
    if re.search(r"__[A-Z_]+__", page):
        raise SystemExit(f"{title}: a token was left unfilled")
    return page


def build_run() -> str:
    run = (ROOT / "docs" / "RUN.md").read_text(encoding="utf-8").split("\n## Earlier work")[0]
    _, commands = sections(run, "###")
    return fill(RUN_BODY, "Run it yourself: every number, the labelling kit, the list of drives",
                "How to reproduce every number of Who helps the helper? in one command, label "
                "your own team's drives, and list the drives the provider's table does not name.",
                {"__RUN__": "".join(card(t, b, "card cmd") for t, b in commands)})


def build() -> str:
    hard = (ROOT / "docs" / "HARD.md").read_text(encoding="utf-8")
    intro, notes = sections(hard, "##")
    first = [n for n in notes if n[0].startswith(FEATURED)]
    if len(first) != 1:
        raise SystemExit(f"docs/HARD.md: one section must start with {FEATURED!r}")
    n = numbers()
    top = max(k / t for k, t in n["endings"].values())
    bars = "".join(
        f'<div class="bar"><span class="name">ends in a {e}</span>'
        f'<span class="track"><span class="fill" style="width:{100 * k / t / top:.1f}%"></span></span>'
        f'<span class="val"><b>{k}</b> of {t}</span></div>' for e, (k, t) in n["endings"].items())
    tiles = [(f"{n['missed']} of {n['candidates']}",
              "touches that look like a drive carry no drive in the provider's table"),
             (f"{n['pooled']} of {n['pooled_n']}",
              "of those the coach saw, unmarked, over two rounds, fit his definition of a drive"),
             (f"{n['far']} of {n['far_n']}",
              "control touches far from those numbers did: he does say no"),
             (n["estimated"], "of player positions in round 4's clips are the provider's estimates")]
    tokens = {
        "__INTRO__": md_html(intro.split("\n", 1)[1]),
        "__TILES__": "".join(f'<div class="tile"><b>{html.escape(a)}</b><span>{html.escape(b)}</span></div>'
                             for a, b in tiles),
        "__FEATURED__": md_html(first[0][1]),
        "__FEATURED_TITLE__": html.escape(first[0][0].split(". ", 1)[1], quote=False),
        "__BARS__": bars,
        "__NOTES__": "".join(card(t, b) for t, b in notes if not t.startswith(FEATURED)),
    }
    return fill(NOTES_BODY, "Why a help is hard to see in tracking data: a coach's notes",
                "A basketball coach's notes on labelling help defence from SkillCorner's open "
                "tracking of Liga ACB: what makes a help hard to see, and the drives the "
                "provider's table does not list.", tokens)


HEAD = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>__TITLE__</title>
<meta name="description" content="__DESCRIPTION__">
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Chakra+Petch:wght@400;700&family=Roboto:wght@400;700&display=swap">
<style>
/* The viewer's look: one dark theme, Chakra Petch for titles and numbers, Roboto for text, green for
   what answers the question. Wide screens read across: notes in three columns, commands in two. */
:root {
  --bg: #0B0F0D; --panel: #0F1913; --fg: #DDE5DF; --muted: #AAB7AF; --rule: rgba(95,110,101,.45);
  --paint: #17251C; --green: #32FE6B; --orange: #FF8A3D;
  --display: "Chakra Petch", "Segoe UI", system-ui, "Helvetica Neue", Arial, sans-serif;
  --sans: "Roboto", system-ui, "Segoe UI", "Helvetica Neue", Arial, sans-serif;
  --mono: ui-monospace, "Cascadia Mono", "SF Mono", Consolas, "Liberation Mono", monospace;
  color-scheme: dark;
}
* { box-sizing: border-box; }
body { margin: 0; background: var(--bg); color: var(--fg); font: 16px/1.5 var(--sans); overflow-x: hidden; }
main { max-width: 1840px; margin: 0 auto; padding: 14px clamp(14px, 1.6vw, 24px) 32px; display: grid; gap: 18px; }
a { color: var(--green); }
h1, h2 { font-family: var(--display); font-weight: 700; margin: 0; letter-spacing: -.01em; text-wrap: balance; }
h1 { font-size: clamp(30px, 4.2vw, 54px); line-height: 1.05; }
h2 { font-size: 20px; line-height: 1.2; }
p, ul { margin: 0 0 10px; } ul { padding-left: 20px; } li { margin-bottom: 6px; }
.back { font: 700 14px var(--display); letter-spacing: .08em; text-transform: uppercase; text-decoration: none; }
.head { display: grid; gap: 14px; }
.head .lead { color: var(--muted); font-size: 18px; }
.head .lead p { margin: 0; }
.band { display: grid; gap: 12px; grid-template-columns: repeat(2, minmax(0, 1fr)); }
.tile { background: var(--panel); border: 1px solid var(--rule); border-radius: 4px; padding: 12px 14px; display: grid; gap: 4px; align-content: start; }
.tile b { font: 700 clamp(26px, 2.7vw, 40px)/1 var(--display); color: var(--green); font-variant-numeric: tabular-nums; }
.tile span { color: var(--muted); }
.featured { background: var(--panel); border: 1px solid var(--green); border-radius: 4px; padding: 16px 18px; display: grid; gap: 18px; }
.featured .eyebrow, .sec { font: 700 14px var(--display); letter-spacing: .08em; text-transform: uppercase; color: var(--green); margin: 0; }
.featured h2 { font-size: clamp(22px, 2.2vw, 30px); margin-top: 4px; }
.featured .text { columns: 1; column-gap: 28px; }
.featured .text p { break-inside: avoid; }
.bars { display: grid; gap: 10px; align-content: start; }
.bars h3 { font: 700 17px/1.25 var(--display); margin: 0 0 2px; }
.bar { display: grid; grid-template-columns: 9.5em minmax(0, 1fr) 5.5em; gap: 10px; align-items: center; }
.bar .track { height: 14px; background: var(--paint); border-radius: 2px; }
.bar .fill { display: block; height: 100%; background: var(--green); border-radius: 2px; }
.bar .val { font-family: var(--display); font-variant-numeric: tabular-nums; }
.bars .foot { color: var(--muted); margin: 4px 0 0; }
.grid { display: grid; gap: 14px; grid-template-columns: minmax(0, 1fr); }
.card { background: var(--panel); border: 1px solid var(--rule); border-radius: 4px; padding: 14px 16px; }
.card h2 { margin-bottom: 8px; }
.card > :last-child, .featured .text > :last-child { margin-bottom: 0; }
code { font: 400 14px var(--mono); background: var(--paint); padding: 1px 4px; border-radius: 3px; }
pre { overflow-x: auto; background: var(--paint); border-radius: 4px; padding: 10px 12px; margin: 0 0 12px; }
pre code { background: none; padding: 0; white-space: pre; }
.foot { color: var(--muted); border-top: 1px solid var(--rule); padding-top: 12px; }
@media (min-width: 760px) {
  .band { grid-template-columns: repeat(4, minmax(0, 1fr)); }
  .grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
}
@media (min-width: 1180px) {
  .head { grid-template-columns: minmax(0, 5fr) minmax(0, 7fr); align-items: end; column-gap: 28px; }
  .head .back { grid-column: 1 / -1; }
  .featured { grid-template-columns: minmax(0, 2fr) minmax(0, 1fr); column-gap: 30px; }
  .featured .title { grid-column: 1 / -1; }
  .featured .text { columns: 2; }
  .grid.notes { grid-template-columns: repeat(3, minmax(0, 1fr)); }
}
.next { display: inline-block; font: 700 16px var(--display); border: 1px solid var(--green); border-radius: 4px; padding: 10px 14px; text-decoration: none; justify-self: start; }
</style>
</head>
"""

FOOT = """  <footer class="foot">Positions and events: SkillCorner open data (<a href="https://github.com/SkillCorner/opendata-basketball">opendata-basketball</a>), MIT License, copyright (c) 2026 SkillCorner. Labels, code and this page: MIT License, <a href="__REPO__">on GitHub</a>.</footer>
</main>
</body>
</html>
"""

RUN_BODY = """<body>
<main>
  <header class="head">
    <a class="back" href="../">&larr; The drives, with the coach's labels</a>
    <h1>Run it yourself</h1>
    <div class="lead"><p>Every number in one command and no dataset; the labelling page for your own team's drives (<a href="../label/">try it on 60 drives</a>); and the list of touches that look like a drive and that the provider names no drive on. <a href="../notes/">Why a help is hard to see</a>.</p></div>
  </header>
  <section class="grid" aria-label="Run it">__RUN__</section>
""" + FOOT

NOTES_BODY = """<body>
<main>
  <header class="head">
    <a class="back" href="../">&larr; The drives, with the coach's labels</a>
    <h1>Why a help is hard to see in tracking data</h1>
    <div class="lead">__INTRO__</div>
  </header>
  <section class="band" aria-label="Four numbers">__TILES__</section>
  <section class="featured" aria-labelledby="featH">
    <div class="title"><p class="eyebrow">For the data provider: a difference of definition</p><h2 id="featH">__FEATURED_TITLE__</h2></div>
    <div class="text">__FEATURED__</div>
    <div class="bars" role="group" aria-label="Touches the provider names no drive on, by how they end">
      <h3>The provider names no drive on</h3>
      __BARS__
      <p class="foot">Touches that look like a drive, by how they end. <a href="__REPO__/blob/main/reports/drive_like_touches.csv">The list, touch by touch</a>. One of them, with two rotations behind the last man's help, is the <a href="../">fifth drive of the viewer</a>.</p>
    </div>
  </section>
  <p class="sec">A coach's notes</p>
  <section class="grid notes" aria-label="A coach's notes">__NOTES__</section>
  <a class="next" href="../run/">Run it yourself: every number, the labelling kit, the list &rarr;</a>
""" + FOOT


def main() -> int:
    argparse.ArgumentParser(description=__doc__.split("\n", 1)[0]).parse_args()
    for out, page in ((OUT, build()), (OUT_RUN, build_run())):
        out.write_text(page, encoding="utf-8", newline="\n")
        print(f"wrote {out} ({out.stat().st_size // 1024} KiB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
