# ruff: noqa: E501  (the HTML/JS template below keeps its lines long)
"""Builds reports/who_helps_the_helper.html: a read-only viewer of the drives with the coach's labels.

Round 3 (38 drives, ids L..): label_sample3.json (page data), label_coach3.json (his labels; the private
note is dropped) and label_sample3_key.json (the driver's own defender, the man left). Round 4 (ids M..):
the drives `label_round4.helped_rows` scores (he names a helper who is not the driver's own defender),
from label_sample4.json, label_coach4.json and label_sample4_key.json. One self-contained HTML file; the
header counts are computed from the labels and must equal the two score CSVs, or the build fails.
The page opens on the drives of reports/showcase.json (the coach's clearest examples), each checked
against its case.
The main viewer plays the whole chance (reports/viewer_clips.json, from scripts/viewer_clips.py): the
provider's events are marked on the timeline and the part the coach labelled on is shaded; the measure is
drawn where that part ends. Where reports/help_chains.json has the coach's second look at a drive, every
help he sees there is drawn, numbered in order (his words and notes are never printed).
The look is the entry's video's: one dark theme, Chakra Petch and Roboto, green and orange.
`?film=1` (or `window.viewer.film(true)`) lays the court out large; `window.viewer.state()` says what was drawn.
Run: uv run python scripts/second_help_page.py
"""

from __future__ import annotations

import csv
import html
import json
import posixpath
import re
from pathlib import Path

from label_round4 import helped_rows

ROOT = Path(__file__).resolve().parents[1]
REPORTS = ROOT / "reports"
OUT = REPORTS / "who_helps_the_helper.html"
REPO_URL = "https://github.com/javiersr1996/nobody-helps-the-helper"
LABEL_FIELDS = ("type", "second", "back", "doubtful")


def _load(name: str) -> dict:
    return json.loads((REPORTS / name).read_text(encoding="utf-8"))


CHAIN_TYPES = ("corta", "last", "otra")


def man_of(matchup_start: list, helper: int, handler: int) -> int | None:
    """The first attacker (never the handler) the provider's matchup gives `helper` at the drive's start."""
    mine = [a for a, dfn in enumerate(matchup_start) if dfn == helper and a != handler]
    return mine[0] if mine else None


def chain_helps(did: str, entry: dict, matchup_start: list, handler: int) -> list[dict]:
    """The helps of one reports/help_chains.json entry, by page index; the build stops on a bad number."""
    out = []
    for h in entry["helps"]:
        nos = [h["helper_no"]] + ([] if h["covered_by_no"] is None else [h["covered_by_no"]])
        if any(not isinstance(n, int) or isinstance(n, bool) or not 1 <= n <= 5 for n in nos):
            raise SystemExit(f"help_chains: {did} names a defender outside 1-5: {nos}")
        if h["covered_by_no"] == h["helper_no"] or h["type"] not in CHAIN_TYPES:
            raise SystemExit(f"help_chains: {did} has a help that covers itself or an unknown type")
        helper = 4 + h["helper_no"]
        out.append({"h": helper, "type": h["type"],
                    "cover": None if h["covered_by_no"] is None else 4 + h["covered_by_no"],
                    "left": man_of(matchup_start, helper, handler),
                    "late": bool(h.get("late")), "sw": bool(h.get("switch"))})
    return out


def merge() -> list[dict]:
    """One dict per drive, round 3 then round 4: the long clip (viewer_clips.json), the coach's label, the
    helper, the man left, the driver's own defender and `helps`, every help to draw. No note, no source ids."""
    clips = {c["id"]: c for c in _load("viewer_clips.json")["clips"]}
    chains = _load("help_chains.json")["drives"]
    review = _load("label_coach4_review.json")
    later = {**{i: "On a second look, " + v["in_english"] for i, v in review["reviews"].items()},
             **{i: "On a second look: " + v["in_english"] for i, v in review["by_the_measure"].items()
                if "in_english" in v}}
    scored = []
    coach, key = _load("label_coach3.json"), _load("label_sample3_key.json")
    page3 = {d["id"]: d for d in _load("label_sample3.json")["drives"]}
    for k in key["drives"]:
        scored.append((3, k["id"], coach["labels"][k["id"]], page3[k["id"]]["helper_index"],
                       k["man_left_index"], k["handler_def_index"]))
    coach, key = _load("label_coach4.json"), _load("label_sample4_key.json")
    for r in helped_rows(key, coach["labels"]):
        scored.append((4, r["id"], coach["labels"][r["id"]], r["helper"], r["left"], r["hdef"]))
    if set(chains) - {i for _, i, *_ in scored}:
        raise SystemExit(f"help_chains: not drives of the page: {sorted(set(chains) - {i for _, i, *_ in scored})}")
    out = []
    for rnd, did, lab, helper, left, hdef in scored:
        c = clips[did]
        handler = next(p["index"] for p in c["players"] if p["handler"])
        if man_of(c["matchup_start"], helper, handler) != left:
            raise SystemExit(f"{did}: the clip's matchup gives another man left than the key's")
        row = {a: c[a] for a in ("id", "fps", "n_frames", "drive_start_index", "players", "ball_xy",
                                 "players_xy", "detected", "events")}
        row["win"] = c["label_window"]
        row.update({f: lab[f] for f in LABEL_FIELDS})
        row.update(helper_index=helper, man_left_index=left, handler_def_index=hdef, round=rnd,
                   chain=did in chains)
        row["later"] = later.get(did)  # his words on a look after the scores; the label is the scored one
        row["helps"] = (chain_helps(did, chains[did], c["matchup_start"], handler) if did in chains else
                        [{"h": helper, "type": lab["type"], "left": left, "late": False, "sw": False,
                          "cover": None if lab["second"] == "none" else lab["second"]}])
        out.append(row)
    return out


def unlisted() -> dict:
    """The showcase's round-5 drive (reports/showcase.json, "unlisted") as `merge` gives the others:
    a drive the provider names no drive on, with the coach's round-5 label. It is drawn, never counted."""
    c = _load("viewer_clips_round5.json")["clips"][0]
    lab = _load("label_coach5.json")["labels"][c["id"]]
    if lab["helper"] in (None, "none"):
        raise SystemExit(f"showcase: the coach names no helper on {c['id']}")
    handler = next(p["index"] for p in c["players"] if p["handler"])
    row = {a: c[a] for a in ("id", "fps", "n_frames", "drive_start_index", "players", "ball_xy",
                             "players_xy", "detected", "events")}
    row["win"] = c["label_window"]
    row.update({f: lab[f] for f in LABEL_FIELDS})
    left = man_of(c["matchup_start"], lab["helper"], handler)
    row.update(helper_index=lab["helper"], man_left_index=left,
               handler_def_index=c["matchup_start"][handler], round=5, chain=False)
    row["helps"] = [{"h": lab["helper"], "type": lab["type"], "left": left, "late": False, "sw": False,
                     "cover": None if lab["second"] == "none" else lab["second"]}]
    rot = _load("showcase.json")["unlisted"].get("rotation")
    if rot:  # the coach's note: who takes the man of the defender who took the helper's man
        of, by = 4 + rot["of_no"], 4 + rot["by_no"]
        if of != lab["second"] or by in (lab["helper"], of) or not 5 <= by <= 9:
            raise SystemExit(f"showcase: the rotation on {c['id']} does not follow the coach's second help")
        row["helps"].append({"h": of, "type": "rotation", "left": man_of(c["matchup_start"], of, handler),
                             "late": False, "sw": False, "cover": by, "rot": True})
    return row


def _inline(text: str) -> str:
    """One line of Markdown as HTML: `code`, **bold** and links; a relative link goes to the repo."""
    def link(m: re.Match) -> str:
        url = m.group(2)
        if not url.startswith("http"):
            url = f"{REPO_URL}/blob/main/{posixpath.normpath('docs/' + url)}"
        return f'<a href="{url}">{m.group(1)}</a>'
    out = html.escape(text, quote=False)
    out = re.sub(r"`([^`]+)`", r"<code>\1</code>", out)
    out = re.sub(r"\*\*([^*]+)\*\*", r"<b>\1</b>", out)
    return re.sub(r"\[([^\]]+)\]\(([^)]+)\)", link, out)


def md_html(text: str) -> str:
    """The Markdown docs/HARD.md and docs/RUN.md use, as HTML, so the page prints the documents
    and cannot drift from them: headings (one level down, the title dropped), paragraphs, lists
    with wrapped items, fenced code."""
    out, para, items, code = [], [], [], None

    def flush() -> None:
        if para:
            out.append(f"<p>{_inline(' '.join(para))}</p>")
            para.clear()
        if items:
            out.append("<ul>" + "".join(f"<li>{_inline(i)}</li>" for i in items) + "</ul>")
            items.clear()

    for line in text.splitlines():
        if code is not None:
            if line.startswith("```"):
                out.append(f"<pre><code>{html.escape(chr(10).join(code), quote=False)}</code></pre>")
                code = None
            else:
                code.append(line)
        elif line.startswith("```"):
            flush()
            code = []
        elif not line.strip():
            flush()
        elif line.startswith("#"):
            flush()
            level = len(line) - len(line.lstrip("#"))
            if level > 1:
                out.append(f"<h{level + 1}>{_inline(line[level:].strip())}</h{level + 1}>")
        elif line.startswith("- "):
            if para:
                flush()
            items.append(line[2:].strip())
        elif items and line.startswith("  "):
            items[-1] += " " + line.strip()
        else:
            if items:
                flush()
            para.append(line.strip())
    flush()
    return "\n".join(out)


def csv_counts(name: str) -> tuple[int, int, int, int]:
    """(helped after last, last, helped after corta, corta) as the round's score CSV has them."""
    with (REPORTS / name).open(encoding="utf-8", newline="") as f:
        row = next(r for r in csv.DictReader(f)
                   if (r["test"], r["sample"]) == ("second_after_last_vs_corta", "with_doubtful"))
    return int(row["k1"]), int(row["n1"]), int(row["k2"]), int(row["n2"])


def counts(drives: list[dict]) -> dict[str, int]:
    """Header counts: drives of each type, and those where somebody helps the helper (second is not 'none')."""
    last = [d for d in drives if d["type"] == "last"]
    short = [d for d in drives if d["type"] == "corta"]
    return {
        "all": len(drives),
        "last": len(last),
        "last_helped": sum(d["second"] != "none" for d in last),
        "short": len(short),
        "short_helped": sum(d["second"] != "none" for d in short),
        "other": sum(d["type"] == "otra" for d in drives),
    }


#: What the coach's label must say for a drive to stand for its case in the showcase.
CASES = {
    "last_beaten": lambda d: d["type"] == "last" and d["second"] == d["handler_def_index"],
    "last_third": lambda d: d["type"] == "last" and d["second"] not in ("none", d["handler_def_index"]),
    "short_back": lambda d: d["type"] == "corta" and d["back"] and d["second"] == "none",
    "last_nobody": lambda d: d["type"] == "last" and d["second"] == "none" and not d["back"],
    "two_helps": lambda d: len(d["helps"]) > 1,  # optional: a fifth card, a drive of help_chains.json
}


def showcase(drives: list[dict]) -> tuple[list[dict], str]:
    """The drives of reports/showcase.json (id, title, case) and the line said above them; the build
    stops if one is not in the page or its label is not its case's."""
    doc = _load("showcase.json")
    by_id = {d["id"]: d for d in drives}
    for c in doc["drives"]:
        if c["id"] not in by_id:
            raise SystemExit(f"showcase: {c['id']} is not a drive of the page")
        if not CASES[c["case"]](by_id[c["id"]]):
            raise SystemExit(f"showcase: the coach's label of {c['id']} is not a {c['case']}")
    got = sorted(c["case"] for c in doc["drives"])
    if got not in (sorted(set(CASES) - {"two_helps"}), sorted(CASES)):
        raise SystemExit("showcase: one drive for each of the four cases, and at most one of two_helps")
    return doc["drives"], doc["meta"]["say"]


def build() -> str:
    drives = merge()
    cases, say = showcase(drives)
    # round 5's drive is in the page's data, not among its cards: /notes/ opens it by its hash
    extra = _load("showcase.json").get("unlisted")
    shown = drives + ([unlisted()] if extra else [])
    if extra and shown[-1]["id"] != extra["id"]:
        raise SystemExit("showcase: the unlisted drive is not the clip of viewer_clips_round5.json")
    tokens = {"__DATA__": json.dumps(shown, separators=(",", ":")).replace("</", "<\\/"), "__REPO__": REPO_URL,
              "__SHOWCASE__": json.dumps(cases).replace("</", "<\\/"), "__SAY__": html.escape(say),
              "__NALL__": len(drives)}
    r5 = _load("drive_like_touches.json")
    from label_round6 import facts as round6_facts  # reads committed files only
    from label_round6 import pooled_inside
    if not round6_facts()["far"].startswith("none of the 5"):
        raise SystemExit("round 6: the page says he called a drive none of the 5 far touches")
    tokens.update({"__MISSED__": r5["not_a_drive"], "__CANDIDATES__": r5["candidates"],
                   "__POOLED__": "{} of the {}".format(*pooled_inside())})
    for rnd in (3, 4):
        c = counts([d for d in drives if d["round"] == rnd])
        got = (c["last_helped"], c["last"], c["short_helped"], c["short"])
        want = csv_counts(f"label_round{rnd}_scores.csv")
        if got != want:
            raise SystemExit(f"round {rnd}: the labels give {got}, label_round{rnd}_scores.csv says {want}")
        tokens.update({f"__LAST_HELPED{rnd}__": c["last_helped"], f"__LAST{rnd}__": c["last"],
                       f"__SHORT_HELPED{rnd}__": c["short_helped"], f"__SHORT{rnd}__": c["short"],
                       f"__N{rnd}__": c["all"]})
    page = TEMPLATE
    for token, val in tokens.items():
        page = page.replace(token, str(val))
    return page


TEMPLATE = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Who helps the helper? Drives from Liga ACB, labelled by a coach</title>
<meta name="description" content="On drives the coach had never seen, somebody helps the helper after the last man's help in __LAST_HELPED4__ of __LAST4__ drives and after a short help in __SHORT_HELPED4__ of __SHORT4__; on drives seen before, in __LAST_HELPED3__ of __LAST3__ and __SHORT_HELPED3__ of __SHORT3__. A viewer of drives from SkillCorner's open tracking of Liga ACB, with one coach's labels.">
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Chakra+Petch:wght@400;700&family=Roboto:wght@400;700&display=swap">
<style>
/* The look of the entry's video: one dark theme, Chakra Petch for titles and labels, Roboto for text,
   green for what answers the question, orange for the helper. Every text holds 4.5 to one on the ground. */
:root {
  --bg: #0B0F0D; --panel: #0F1913; --fg: #DDE5DF; --muted: #AAB7AF; --faint: #7D8C83; --axes: #5F6E65;
  --rule: rgba(95,110,101,.45); --floor: #0F1913; --paint: #17251C; --court: #5F6E65;
  --green: #32FE6B; --orange: #FF8A3D; --white: #FFFFFF; --pale: 0.4;
  --display: "Chakra Petch", "Segoe UI", system-ui, "Helvetica Neue", Arial, sans-serif;
  --sans: "Roboto", system-ui, "Segoe UI", "Helvetica Neue", Arial, sans-serif;
  --mono: ui-monospace, "Cascadia Mono", "SF Mono", Consolas, "Liberation Mono", monospace;
  color-scheme: dark;
}
* { box-sizing: border-box; min-width: 0; }
[hidden] { display: none !important; }
html { -webkit-text-size-adjust: 100%; }
body { margin: 0; background: var(--bg); color: var(--fg); font: 16px/1.45 var(--sans); overflow-x: hidden; }
main { max-width: 1840px; margin: 0 auto; padding-block: 10px 28px;
  padding-left: max(16px, 1.6vw, env(safe-area-inset-left, 0px)); padding-right: max(16px, 1.6vw, env(safe-area-inset-right, 0px)); }
h1, h2 { font-family: var(--display); font-weight: 700; line-height: 1.05; margin: 0; letter-spacing: -.01em; text-wrap: balance; }
h1 { font-size: clamp(34px, 7.4vw, 64px); }
h2 { font-size: 1.15rem; }
p { margin: 0; }
a { color: var(--green); text-decoration-thickness: 1px; text-underline-offset: 2px; }
:focus-visible { outline: 3px solid var(--green); outline-offset: 2px; }
.eyebrow { font: 700 14px var(--display); letter-spacing: .08em; text-transform: uppercase; color: var(--green);
  padding-top: 11px; background: linear-gradient(var(--green), var(--green)) left top/34px 3px no-repeat; }
/* the hero: the finding in numerals */
header { display: grid; gap: 10px; padding-block: 10px 14px; }
.lead { font-size: clamp(18px, 2.2vw, 21px); line-height: 1.4; max-width: 62ch; }
.duel { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 12px clamp(14px, 4vw, 56px); max-width: 860px; }
.big { font: 700 clamp(44px, 12.5vw, 124px)/1 var(--display); letter-spacing: -.02em; white-space: nowrap; font-variant-numeric: tabular-nums; }
.big small { font-size: .42em; font-weight: 400; letter-spacing: 0; color: var(--muted); }
.g { color: var(--green); } .o { color: var(--orange); }
.duel p { color: var(--muted); font-size: clamp(15px, 2vw, 18px); line-height: 1.3; }
.seen { color: var(--muted); font-size: 16px; }
.seen b { font-family: var(--display); color: var(--fg); font-size: 1.15em; white-space: nowrap; }
/* the showcase: the four clearest drives, playing */
.show { display: grid; gap: 12px; margin-bottom: 26px; }
.banner { display: grid; gap: 10px; align-items: center; border: 1px solid var(--green); border-radius: 4px; background: var(--panel); padding: 12px 16px; }
.banner p { margin: 0; }
.banner .big { font: 400 22px/1 var(--display); color: var(--muted); white-space: nowrap; }
.banner .big b { font-size: clamp(38px, 4vw, 54px); color: var(--green); font-variant-numeric: tabular-nums; }
.banner .what { color: var(--muted); } .banner .what b { color: var(--fg); font-family: var(--display); }
.banner .go { display: flex; flex-wrap: wrap; gap: 10px; }
.banner .go a { font: 700 16px/1.2 var(--display); color: var(--bg); background: var(--green); border-radius: 4px; padding: 11px 14px; text-decoration: none; }
.banner .go a + a { color: var(--green); background: none; border: 1px solid var(--green); }
@media (min-width: 1100px) { .banner { grid-template-columns: auto minmax(0, 1fr) auto; column-gap: 22px; } }
:root.film .banner { display: none; }
.say { font: 700 14px var(--display); letter-spacing: .08em; text-transform: uppercase; color: var(--muted); }
.cases { display: grid; gap: 14px; grid-template-columns: minmax(0, 1fr); }
@media (min-width: 900px) { .cases { grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 18px; } }
.case { display: grid; gap: 10px; align-content: start; text-align: left; padding: 14px; height: auto;
  background: var(--panel); border-color: var(--rule); }
.case:hover { border-color: var(--green); }
.case .title { font: 700 clamp(19px, 2vw, 25px)/1.12 var(--display); text-wrap: balance; }
.case canvas { width: 100%; display: block; border-radius: 4px; background: var(--floor); }
.case .line { font: 400 15px/1.35 var(--sans); color: var(--muted); }
.finding { display: grid; gap: 10px; padding-block: 22px; border-block: 1px solid var(--rule); margin-bottom: 26px; }
.watch { text-align: left; padding: 12px 16px; border-color: var(--green); font-size: clamp(20px, 2.4vw, 26px);
  line-height: 1.15; background: rgba(50,254,107,.07); height: auto; margin-top: 8px; max-width: 860px; }
.watch span { display: block; font: 400 16px/1.35 var(--sans); color: var(--muted); margin-top: 4px; }
.watch:hover { background: rgba(50,254,107,.14); }
h2.sec { font-size: clamp(28px, 5vw, 42px); margin: 6px 0 16px; }
/* the drive */
.layout { display: grid; gap: 16px; grid-template-columns: minmax(0, 1fr); }
@media (min-width: 960px) { .layout { grid-template-columns: minmax(0, 620px) minmax(0, 1fr); gap: 28px; align-items: start; } }
.stage, .side { display: grid; gap: 12px; }
canvas#court { width: 100%; display: block; border-radius: 4px; background: var(--floor); border: 1px solid var(--rule); }
.key { font-size: 15px; color: var(--muted); }
.key b { font-family: var(--display); }
.phase { font: 400 16px var(--display); color: var(--muted); min-height: 1.4em; font-variant-numeric: tabular-nums; }
.row { display: flex; gap: 8px; flex-wrap: wrap; align-items: center; }
button { font: 700 16px var(--display); color: var(--fg); background: transparent; border: 1px solid var(--axes);
  border-radius: 4px; min-height: 44px; min-width: 44px; padding: 0 14px; cursor: pointer; }
button:hover { border-color: var(--fg); }
button:disabled { opacity: .4; cursor: default; }
button[aria-pressed="true"] { border-color: var(--green); color: var(--green); box-shadow: inset 0 0 0 1px var(--green); }
.speed button { min-width: 60px; font-weight: 400; }
input[type=range] { width: 100%; accent-color: var(--green); min-height: 32px; margin: 0; }
.track { position: relative; height: 24px; }
.track { margin-top: 2px; }
.winbar { position: absolute; top: 0; height: 8px; background: rgba(50,254,107,.28); border-inline: 2px solid var(--green); border-radius: 2px; }
.winlab { position: absolute; top: 9px; font: 400 14px var(--display); color: var(--green); white-space: nowrap; }
.ev { position: absolute; top: -2px; width: 3px; height: 12px; margin-left: -1px; background: var(--muted); border-radius: 1px; }
.ev.shot, .ev.end { background: var(--fg); } .ev.drive { background: var(--orange); }
.now { font: 400 16px/1.35 var(--sans); color: var(--fg); min-height: 1.35em; }
.events { border: 1px solid var(--rule); border-radius: 4px; background: var(--panel); }
.events summary { font: 700 16px var(--display); padding: 12px 16px; cursor: pointer; min-height: 44px; }
.events ol { list-style: none; margin: 0; padding: 0 10px 10px; display: grid; gap: 6px; }
.events button { width: 100%; text-align: left; font: 400 15px/1.3 var(--sans); height: auto; padding: 8px 10px; }
.events button b { font-family: var(--display); color: var(--muted); margin-right: 8px; font-variant-numeric: tabular-nums; }
.chain { margin: 0; padding-left: 1.2em; display: grid; gap: 4px; font: 700 clamp(17px, 2vw, 20px)/1.25 var(--display); }
.scored { color: var(--muted); font-size: 15px; }
.card { background: var(--panel); border: 1px solid var(--rule); border-radius: 4px; padding: 14px 16px; display: grid; gap: 8px; }
.drive-id { font: 700 15px var(--display); letter-spacing: .08em; text-transform: uppercase; color: var(--green); }
.drive-id::after { content: " · the coach\27s label"; }
.verdict { font: 700 clamp(20px, 2.6vw, 26px)/1.2 var(--display); text-wrap: balance; }
.measure { color: var(--muted); font-size: 16px; }
.measure b { font-family: var(--display); color: var(--fg); white-space: nowrap; }
.filters { display: flex; gap: 8px; flex-wrap: wrap; }
.chips { display: grid; grid-template-columns: repeat(auto-fill, minmax(44px, 1fr)); gap: 6px; }
.chip { padding: 0; font-weight: 400; }
.chip.cur { background: var(--green); color: var(--bg); border-color: var(--green); font-weight: 700; }
.how { margin-left: auto; }
.how[open] { flex-basis: 100%; }
.how p { color: var(--muted); font-size: 15px; padding: 0 16px 10px; }
@media (min-width: 1100px) { .how[open] { columns: 3; column-gap: 12px; } .how summary { column-span: all; } }
.chips { padding: 0 10px 10px; }
.foot { color: var(--muted); font-size: 14px; margin-top: 18px; padding-top: 10px; border-top: 1px solid var(--rule); }
.evhead { display: flex; gap: 6px 18px; align-items: baseline; flex-wrap: wrap; margin-bottom: 10px; }
.status { display: grid; gap: 2px; }
#evidence { scroll-margin-top: 6px; }
@media (pointer: fine) { button { min-height: 38px; } .events summary { min-height: 38px; padding-block: 8px; } }
/* A computer's screen: every block fits the window's height, across its whole width. */
@media (min-width: 1100px) {
  .top { display: grid; grid-template-columns: minmax(0, 5fr) minmax(0, 7fr); gap: 12px 48px; align-items: start; margin-bottom: 12px; padding-top: 14px; }
  h1 { font-size: clamp(40px, 4vw, 60px); }
  header { padding-block: 0; }
  .top .lead { font-size: 18px; }
  .finding { border: 0; padding: 0; margin: 0; gap: 6px; grid-template-columns: minmax(0, 1fr) auto; align-items: end; }
  .finding > .lead, .finding > .seen { grid-column: 1 / -1; }
  .finding .duel { gap: 4px 36px; }
  .big { font-size: clamp(48px, 4.6vw, 80px); }
  .duel p { font-size: 15px; }
  .seen { font-size: 15px; }
  .watch { margin: 0; font-size: 19px; padding: 8px 14px; max-width: 420px; }
  .watch span { font-size: 14px; }
  .show { margin-bottom: 14px; gap: 8px; }
  .cases { grid-template-columns: repeat(var(--ncases, 4), minmax(0, 1fr)); gap: 14px; }
  .case { padding: 10px 12px; gap: 6px; }
  .case .title { font-size: 19px; min-height: calc(1.12em * var(--title-lines, 2)); }
  .case .line { font-size: 14px; }
  .case canvas { width: min(100%, calc((100vh - 470px) * var(--card-ratio, 1.2))); margin-inline: auto; }
  h2.sec { font-size: 28px; margin: 0; }
  .layout { grid-template-columns: auto minmax(0, 1fr); gap: 28px; }
  .stage { width: clamp(360px, calc((100vh - 264px) / 1.055), 58vw); gap: 8px; }
  .side { gap: 10px; }
  .card { padding: 10px 14px; gap: 6px; }
  .verdict { font-size: 22px; }
  .key { font-size: 14px; }
  .now { min-height: 2.7em; font-size: 15px; }
}
/* Film mode: the court as tall as the window, the label beside it in large type, nothing else. */
:root.film main { max-width: none; padding-block: 24px; }
:root.film header, :root.film .show, :root.film .finding, :root.film #evidence > .eyebrow, :root.film h2.sec, :root.film .key, :root.film .ctl, :root.film .now, :root.film .events, :root.film .scored, :root.film .filters, :root.film .nav, :root.film .chips, :root.film .how, :root.film .foot { display: none; }
:root.film .layout { grid-template-columns: auto minmax(0, 1fr); gap: 44px; align-items: center; }
:root.film canvas#court { width: calc((100vh - 48px) / 1.055); max-width: 62vw; }
:root.film .card { padding: 30px 34px; gap: 16px; border: 0; background: none; }
:root.film .drive-id { font-size: 26px; }
:root.film .verdict { font-size: 52px; line-height: 1.12; }
:root.film .measure { font-size: 30px; line-height: 1.3; }
:root.film .side { gap: 28px; }
:root.film .stage { position: relative; }
:root.film .phase { position: absolute; left: calc(100% + 78px); bottom: 0; white-space: nowrap; font-size: 30px; }
@media (prefers-reduced-motion: reduce) { * { scroll-behavior: auto; } }
</style>
</head>
<body>
<main>
  <div class="top">
    <header>
      <p class="eyebrow">Liga ACB · SkillCorner open tracking · one coach's labels</p>
      <h1>Who helps the helper?</h1>
      <p class="lead">A defender steps out to stop a drive and leaves his own man. Four ways it ends:</p>
    </header>
    <section class="finding">
      <p class="lead">On drives the coach had never seen, somebody took the man the helper left in</p>
      <div class="duel">
        <div><div class="big g">__LAST_HELPED4__ <small>of</small> __LAST4__</div><p>after the last man's help</p></div>
        <div><div class="big o">__SHORT_HELPED4__ <small>of</small> __SHORT4__</div><p>after a short help</p></div>
      </div>
      <p class="seen">On drives he had seen before: <b>__LAST_HELPED3__ of __LAST3__</b> against <b>__SHORT_HELPED3__ of __SHORT3__</b>. His expectation was in git before the labels. <a href="__REPO__">Code and method on GitHub</a>.</p>
      <button type="button" class="watch" id="watch"></button>
    </section>
  </div>

  <section class="show" aria-labelledby="say">
    <p class="say" id="say">__SAY__</p>
    <div class="cases" id="cases"></div>
    <div class="banner">
      <p class="big"><b>__MISSED__</b> of <b>__CANDIDATES__</b></p>
      <p class="what"><b>For the data provider, a difference of definition.</b> Touches that fit the coach's idea of a drive and carry none in SkillCorner's table. Over two rounds of unmarked clips he called a drive __POOLED__ of them, and none of 5 control touches far from those numbers.</p>
      <p class="go"><a href="notes/">Why a help is hard to see, and what the data misses &rarr;</a><a href="run/">Run it yourself &rarr;</a></p>
    </div>
  </section>

  <section id="evidence" aria-labelledby="evH">
    <div class="evhead">
      <p class="eyebrow">The evidence</p>
      <h2 class="sec" id="evH">All __NALL__ labelled helps</h2>
      <details class="events how">
        <summary>How to read it</summary>
        <p>Positions and events come from SkillCorner's open tracking, 25 frames per second. The clip is the whole chance, from the ball reaching the frontcourt to the chance's end, with the provider's events on the timeline: screens with its own coverage words, passes, shots, fouls, rebounds. On the court, a white ring and the provider's word mark who is setting a screen, handing off, passing or shooting while it happens, with a line to the teammate it is for. The green stretch is the part the coach labelled on: from 0.5 s before the drive to the first shot, or to 2 s after the first pass. Where it ends, the measure draws two distances to the man left: the helper's and the nearest other defender's.</p>
        <p>Where the tags are numbered, the coach looked again after the scores and saw more than one help, or a help his one-help label could not hold; the card lists them in order and keeps the label that was scored.</p>
        <p>The labels are one coach's, made on a page that shows positions only, with his expectation in git before he labelled: the helper, the type of help, who takes the man the helper left (or nobody), and whether the helper goes back. "Never seen" are 60 drives drawn at random; the page shows those where he named a helper other than the driver's own defender. The four examples on top are his choice; every count comes from all the labelled drives.</p>
      </details>
    </div>
    <div class="layout">
      <div class="stage">
        <div class="row ctl">
          <button id="play" type="button">Play</button>
          <div class="row speed" role="group" aria-label="Speed">
            <button type="button" data-speed="0.25">0.25x</button>
            <button type="button" data-speed="0.5" aria-pressed="true">0.5x</button>
            <button type="button" data-speed="1">1x</button>
          </div>
          <button id="measureBtn" type="button" aria-pressed="true">Measure</button>
          <button id="wholeBtn" type="button" aria-pressed="false">Whole possession</button>
        </div>
        <canvas id="court" role="img" aria-label="Top view of the drive: the basket at the top, defenders as light discs numbered 1 to 5, attackers as rings"></canvas>
        <div class="ctl">
          <input type="range" id="scrub" min="0" max="100" step="1" value="0" aria-label="Moment of the drive">
          <div class="track" id="track"></div>
        </div>
        <div class="status">
          <div class="phase" id="phase" aria-live="off"></div>
          <p class="now" id="now"></p>
        </div>
      </div>

      <div class="side">
        <section class="card" aria-labelledby="driveId">
          <h2 class="drive-id" id="driveId"></h2>
          <p class="verdict" id="verdict"></p>
          <ol class="chain" id="chain" hidden></ol>
          <p class="scored" id="scored" hidden></p>
          <p class="measure" id="measure"></p>
        </section>
        <div class="filters" id="rounds" role="group" aria-label="Round of labels">
          <button type="button" data-round="4">Never seen (__N4__ helps)</button>
          <button type="button" data-round="3">Seen before (__N3__ helps)</button>
        </div>
        <div class="filters" id="filters" role="group" aria-label="Filter the drives by type of help"></div>
        <div class="row nav">
          <button type="button" id="prev">Previous</button>
          <button type="button" id="next">Next</button>
          <span class="phase" id="pos"></span>
        </div>
        <p class="key"><b>Light disc with a number:</b> defender. <b>Ring:</b> attacker. <b class="o">Orange:</b> the helper. <b class="g">Green:</b> the man he left, and whoever takes him. <b>White dot:</b> ball. Faded, or with a dashed outline: a position the provider estimated. A number on a tag: the order of the helps, where the coach saw more than one.</p>
        <details class="events"><summary>Go to a drive by its number</summary><div class="chips" id="chips" role="group" aria-label="Go to a drive"></div></details>
        <details class="events"><summary id="evSum">Events of this possession</summary><ol id="evList"></ol></details>
      </div>
    </div>
  </section>
  <footer class="foot">Positions and events: SkillCorner open data (<a href="https://github.com/SkillCorner/opendata-basketball">opendata-basketball</a>), MIT License, copyright (c) 2026 SkillCorner. Labels, code and this page: MIT License, <a href="__REPO__">on GitHub</a>.</footer>
</main>

<script id="payload" type="application/json">__DATA__</script>
<script id="showcase" type="application/json">__SHOWCASE__</script>
<script>
(() => {
  const $ = (id) => document.getElementById(id);
  const W = 49.21, X0 = -45.93, VX0 = -47.8, RIM_X = -40.76;
  const C = { bg: "#0B0F0D", floor: "#0F1913", paint: "#17251C", court: "#5F6E65", fg: "#DDE5DF", muted: "#AAB7AF",
    faint: "#7D8C83", green: "#32FE6B", orange: "#FF8A3D", white: "#FFFFFF" };
  const DISPLAY = '"Chakra Petch", "Segoe UI", system-ui, sans-serif';
  const TYPE_NAME = { corta: "Short help", last: "Last man's help", otra: "Other help" };
  const KIND = { corta: "short", last: "last man", otra: "other" };
  const FILTERS = [["all", "All", () => true], ["chain", "More than one help", (d) => d.helps.length > 1],
    ["alone", "The drives to watch", (d) => d.type === "last" && d.second === "none"],
    ["last", "Last man's help", (d) => d.type === "last"],
    ["corta", "Short help", (d) => d.type === "corta"], ["otra", "Other", (d) => d.type === "otra"]];
  const data = JSON.parse($("payload").textContent), cases = JSON.parse($("showcase").textContent);
  const reduced = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  let round = 4, filter = "all", cur = data.findIndex((d) => d.round === 4), f = 0, playing = false, speed = 0.5;
  let film = false, measureOn = true, whole = false, drawn = { tags: [], dots: [], measure: false };

  const fmt = (t) => t.toFixed(1);
  const drive = () => data[cur];
  const inFilter = (d) => d.round === round && FILTERS.find((x) => x[0] === filter)[2](d);
  // The drives to watch come clearest first: by how far the helper ends from the man he left.
  const helperGap = (d) => { const m = measureOf(d); return m ? m.helper : -1; };
  const shown = () => {
    const list = data.map((d, k) => k).filter((k) => inFilter(data[k]));
    return filter === "alone" ? list.sort((a, b) => helperGap(data[b]) - helperGap(data[a])) : list;
  };
  const dist = (p, q) => Math.hypot(p[0] - q[0], p[1] - q[1]);
  const hit = (a, b) => a.x < b.x + b.w && b.x < a.x + a.w && a.y < b.y + b.h && b.y < a.y + a.h;

  // A stage is one canvas and the stretch of court it shows: from behind the baseline to x1 (ft; 0 is
  // the half-court line). Court coordinates: x along the court, attacked rim at x = RIM_X, +y the attack's
  // left. Screen: basket at the top, the attack's left on the screen's left.
  function stage(canvas, x1) { return { canvas, ctx: canvas.getContext("2d"), x1, pad: 10, scale: 7, cssW: 0, cssH: 0 }; }
  function resizeStage(S) {
    S.cssW = S.canvas.clientWidth;
    S.scale = (S.cssW - 2 * S.pad) / W;
    S.cssH = Math.round(2 * S.pad + (S.x1 - VX0) * S.scale);
    const dpr = window.devicePixelRatio || 1;
    S.canvas.width = Math.round(S.cssW * dpr); S.canvas.height = Math.round(S.cssH * dpr);
    S.canvas.style.height = S.cssH + "px";
    S.ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  }
  function arcPts(cx, cy, r, a0, a1, n = 48) {
    const out = [];
    for (let k = 0; k <= n; k++) { const a = a0 + (a1 - a0) * k / n; out.push([cx + r * Math.cos(a), cy + r * Math.sin(a)]); }
    return out;
  }

  // The role of a player in this drive: its colour and the words next to it. One help: "helper", "takes
  // him", "man left". Where the coach looked again (d.chain), every help is numbered in order.
  function roleOf(d, k) {
    const words = []; let colour = null;
    const nums = (test) => d.helps.map((h, i) => (test(h) ? i + 1 : 0)).filter(Boolean);
    Object.keys(KIND).forEach((type) => {
      const n = nums((h) => h.h === k && h.type === type);
      if (n.length) { words.push(d.chain ? `help ${n.join(" + ")} \u00b7 ${KIND[type]}` : "helper"); colour = C.orange; }
    });
    d.helps.forEach((h, i) => {
      if (h.cover !== k) return;
      words.push((h.rot ? `takes no. ${h.h - 4}'s man` : d.chain ? `takes ${i + 1}'s man` : "takes him") + (h.late ? " \u00b7 late" : "") + (h.sw ? " \u00b7 switch" : ""));
      colour = colour || C.green;
    });
    d.helps.forEach((h) => { if (h.rot && h.left === k) { words.push(`no. ${h.h - 4}'s man`); colour = colour || C.green; } });
    const left = nums((h) => h.left === k && !h.rot);
    if (left.length) { words.push(d.chain ? `${left.join(" + ")}'s man` : "man left"); colour = colour || C.green; }
    if (!words.length) return d.players[k].handler ? [C.white, ["driver"]] : null;
    return [colour, words];  // one tag a word, each placed on its own
  }
  data.forEach((d) => { d.roles = d.players.map((p, k) => roleOf(d, k)); });
  const role = (d, k) => d.roles[k];
  // Where the labelled part ends: the helper's distance to the man left and the nearest other defender's (ft).
  function measureOf(d) {
    if (d.man_left_index === null || d.man_left_index === undefined) return null;
    const p = d.players_xy[d.win[1]], left = p[d.man_left_index];
    let other = -1;
    for (let k = 5; k < 10; k++) if (k !== d.helper_index && (other < 0 || dist(p[k], left) < dist(p[other], left))) other = k;
    return { helper: dist(p[d.helper_index], left), other: dist(p[other], left), k: other };
  }

  const EVENT_S = 1.0;  // an event stays marked on the court this long after it (after its end, for a pass or a shot)
  // Draws frame `fr` of drive `d` on stage S; returns what it drew (tags, discs, whether the measure).
  function render(S, d, fr, opt) {
    const ctx = S.ctx, scale = S.scale, cssW = S.cssW, cssH = S.cssH;
    const sx = (y) => S.pad + (W / 2 - y) * scale, sy = (x) => S.pad + (x - VX0) * scale;
    const poly = (pts, close) => {
      ctx.beginPath();
      pts.forEach(([x, y], k) => (k ? ctx.lineTo(sx(y), sy(x)) : ctx.moveTo(sx(y), sy(x))));
      if (close) ctx.closePath();
    };
    // the court
    ctx.fillStyle = C.floor; ctx.fillRect(0, 0, cssW, cssH);
    const half = W / 2, keyHalf = 8.04, keyLen = 19.03;
    ctx.fillStyle = C.paint;
    poly([[X0, keyHalf], [X0 + keyLen, keyHalf], [X0 + keyLen, -keyHalf], [X0, -keyHalf]], true); ctx.fill();
    ctx.strokeStyle = C.court; ctx.lineWidth = 1.4;
    poly([[X0, half], [0, half], [0, -half], [X0, -half]], true); ctx.stroke();
    poly([[X0, keyHalf], [X0 + keyLen, keyHalf], [X0 + keyLen, -keyHalf], [X0, -keyHalf]], false); ctx.stroke();
    poly(arcPts(X0 + keyLen, 0, 5.91, 0, 2 * Math.PI), true); ctx.stroke();
    poly(arcPts(0, 0, 5.91, Math.PI / 2, 3 * Math.PI / 2), false); ctx.stroke();
    const R3 = 22.15, side3 = 21.65, a3 = Math.asin(side3 / R3);
    poly([[X0, side3], [RIM_X + Math.sqrt(R3 * R3 - side3 * side3), side3]], false); ctx.stroke();
    poly([[X0, -side3], [RIM_X + Math.sqrt(R3 * R3 - side3 * side3), -side3]], false); ctx.stroke();
    poly(arcPts(RIM_X, 0, R3, -a3, a3), false); ctx.stroke();
    poly(arcPts(RIM_X, 0, 4.1, -Math.PI / 2, Math.PI / 2), false); ctx.stroke();
    ctx.strokeStyle = C.muted; ctx.lineWidth = 2.4; poly([[X0 + 3.94, 2.95], [X0 + 3.94, -2.95]], false); ctx.stroke();
    ctx.lineWidth = 2; poly(arcPts(RIM_X, 0, 0.75, 0, 2 * Math.PI, 20), true); ctx.stroke();

    const r = Math.max(8, 1.3 * scale), pos = (g, k) => d.players_xy[g][k];
    // Trails that fade: 0.8 s for everybody, twice that and glowing for the four that matter.
    for (let k = 0; k < 10; k++) {
      const ro = role(d, k), len = Math.round((ro ? 1.6 : 0.8) * d.fps), from = Math.max(0, fr - len);
      ctx.strokeStyle = ro ? ro[0] : C.faint; ctx.lineWidth = ro ? 3 : 1.5; ctx.lineCap = "round";
      ctx.shadowColor = ro ? ro[0] : "transparent"; ctx.shadowBlur = ro ? 10 : 0;
      for (let g = from; g < fr; g++) {
        ctx.globalAlpha = (ro ? 0.85 : 0.5) * (g - from + 1) / (fr - from);
        poly([pos(g, k), pos(g + 1, k)], false); ctx.stroke();
      }
    }
    ctx.globalAlpha = 1; ctx.shadowBlur = 0;
    const tags = [], dots = [], m = measureOf(d), out = { measure: false, marks: [] };
    // What the provider says is happening now: a ring on who does it, a line to who it is done with or to, its words.
    if (opt.events) d.events.forEach((e) => {
      if (!e.who.length || e.kind === "drive" || fr < e.frame || fr > Math.max(e.end || 0, e.frame) + EVENT_S * d.fps) return;
      const A = pos(fr, e.who[0]), AX = sx(A[1]), AY = sy(A[0]);
      ctx.strokeStyle = C.white; ctx.lineWidth = 2;
      if (e.who.length > 1) {
        const B = pos(fr, e.who[1]);
        ctx.globalAlpha = 0.7; ctx.setLineDash(e.kind === "pass" ? [3, 6] : []);
        ctx.beginPath(); ctx.moveTo(AX, AY); ctx.lineTo(sx(B[1]), sy(B[0])); ctx.stroke();
        ctx.setLineDash([]); ctx.globalAlpha = 1;
      }
      ctx.beginPath(); ctx.arc(AX, AY, r + 7, 0, 2 * Math.PI); ctx.stroke();
      const text = e.text.replace(/ \(.*\)$/, "").toLowerCase();
      tags.push({ X: AX, Y: AY, r: r + 9, text, colour: C.white });
      out.marks.push(text);
    });
    if (m && opt.measure && fr === d.win[1]) {
      const L = pos(fr, d.man_left_index), LX = sx(L[1]), LY = sy(L[0]);
      [[d.helper_index, C.orange, m.helper, [7, 6]], [m.k, C.green, m.other, []]].forEach(([k, colour, ft, dash]) => {
        const P = pos(fr, k), PX = sx(P[1]), PY = sy(P[0]);
        ctx.strokeStyle = colour; ctx.lineWidth = 2.5; ctx.setLineDash(dash);
        ctx.beginPath(); ctx.moveTo(PX, PY); ctx.lineTo(LX, LY); ctx.stroke(); ctx.setLineDash([]);
        tags.push({ X: (PX + LX) / 2, Y: (PY + LY) / 2, r: 2, text: fmt(ft) + " ft", colour });
      });
      out.measure = true;
    }
    const roleTags = [];
    for (let k = 0; k < 10; k++) {
      const [x, y] = pos(fr, k), det = d.detected[fr][k], p = d.players[k], ro = role(d, k);
      const X = sx(y), Y = sy(x), rr = p.side === "defense" ? r : r * 0.85;
      ctx.globalAlpha = det || ro ? 1 : 0.4;  // an estimated bystander fades; a role keeps its colour
      if (ro) { ctx.shadowColor = ro[0]; ctx.shadowBlur = 14; }
      if (p.side === "defense") {
        ctx.fillStyle = ro ? ro[0] : C.fg; ctx.beginPath(); ctx.arc(X, Y, rr, 0, 2 * Math.PI); ctx.fill();
        ctx.shadowBlur = 0;
        ctx.fillStyle = C.bg; ctx.font = `700 ${Math.round(rr * 1.25)}px ${DISPLAY}`;
        ctx.textAlign = "center"; ctx.textBaseline = "middle"; ctx.fillText(String(k - 4), X, Y + 1);
      } else {
        ctx.fillStyle = C.floor; ctx.strokeStyle = ro ? ro[0] : C.muted; ctx.lineWidth = ro ? 4 : 2.5;
        ctx.beginPath(); ctx.arc(X, Y, rr, 0, 2 * Math.PI); ctx.fill(); ctx.stroke();
        ctx.shadowBlur = 0;
      }
      let box = rr + 3;
      if (ro && !det) {  // the provider's estimate: a dashed outline in the role's colour
        ctx.strokeStyle = ro[0]; ctx.lineWidth = 2; ctx.setLineDash([4, 4]);
        ctx.beginPath(); ctx.arc(X, Y, rr + 6, 0, 2 * Math.PI); ctx.stroke(); ctx.setLineDash([]);
        box = rr + 8;
      }
      ctx.globalAlpha = 1;
      dots.push({ x: X - box, y: Y - box, w: 2 * box, h: 2 * box });
      if (ro) ro[1].forEach((text) => roleTags.push({ X, Y, r: box, text, colour: ro[0] }));
    }
    const b = d.ball_xy[fr];
    if (b) { ctx.fillStyle = C.white; ctx.strokeStyle = C.bg; ctx.lineWidth = 1.5; ctx.beginPath();
      ctx.arc(sx(b[1]), sy(b[0]), Math.max(4, 0.55 * scale), 0, 2 * Math.PI); ctx.fill(); ctx.stroke(); }

    // Short words next to the players, placed so they stay on the court and off every disc and each other.
    const fs = Math.round(Math.max(14, Math.min(opt.big ? 30 : 18, scale * 1.5)));
    ctx.font = `700 ${fs}px ${DISPLAY}`; ctx.textBaseline = "middle";
    const placed = dots.slice(); out.tags = [];
    roleTags.concat(tags).forEach((t) => {
      const w = ctx.measureText(t.text).width, h = fs + 4, cands = [];
      for (const mm of [8, 30, 54, 80, 110, 145, 185, 230, 280]) {
        const R = t.r + mm;
        cands.push([t.X + R, t.Y - h / 2], [t.X - R - w, t.Y - h / 2], [t.X - w / 2, t.Y - R - h], [t.X - w / 2, t.Y + R],
          [t.X + R, t.Y - h - 4], [t.X - R - w, t.Y - h - 4], [t.X + R, t.Y + 4], [t.X - R - w, t.Y + 4],
          [t.X, t.Y - R - h], [t.X - w, t.Y - R - h], [t.X, t.Y + R], [t.X - w, t.Y + R]);
      }
      let best = null, far = false;
      for (let c = 0; c < cands.length; c++) {
        const [x, y] = cands[c], q = { x, y, w, h };
        if (x < 2 || y < 2 || x + w > cssW - 2 || y + h > cssH - 2) continue;
        if (!placed.some((p) => hit(p, q))) { best = q; far = c >= 12; break; }
      }
      if (!best) best = { x: Math.max(2, Math.min(cssW - w - 2, cands[0][0])), y: Math.max(2, Math.min(cssH - h - 2, cands[0][1])), w, h };
      placed.push(best); out.tags.push(best);
      if (far) { ctx.strokeStyle = t.colour; ctx.lineWidth = 1.5; ctx.beginPath(); ctx.moveTo(t.X, t.Y); ctx.lineTo(best.x + w / 2, best.y + h / 2); ctx.stroke(); }
      ctx.textAlign = "left"; ctx.lineJoin = "round"; ctx.lineWidth = 5; ctx.strokeStyle = C.floor;
      ctx.strokeText(t.text, best.x, best.y + h / 2 + 1);
      ctx.fillStyle = t.colour; ctx.fillText(t.text, best.x, best.y + h / 2 + 1);
    });
    out.dots = dots;
    out.overlaps = out.tags.filter((t) => dots.some((o) => hit(t, o))).length;
    return out;
  }

  function verdict(d) {
    const second = d.second === "none" ? "nobody takes his man"
      : d.second === d.handler_def_index ? "the beaten defender takes his man"
      : "a third defender (no. " + (d.second - 4) + ") takes his man";
    return `${TYPE_NAME[d.type]} · ${second} · ${d.back ? "the helper goes back" : "the helper does not go back"}` +
      d.helps.filter((h) => h.rot).map((h) => ` \u00b7 no. ${h.cover - 4} takes no. ${h.h - 4}'s man`).join("") +
      (d.doubtful ? " (the coach marked it doubtful)" : "");
  }

  // One help of a second look, in words.
  function helpLine(h) {
    const cover = h.cover === null ? "nobody takes his man"
      : `no. ${h.cover - 4} takes his man` + (h.late ? ", late" : "") + (h.sw ? ", a switch" : "");
    return `${TYPE_NAME[h.type]} by no. ${h.h - 4} \u00b7 ${cover}`;
  }

  // ---- the main viewer: the whole chance, playing by default around the part the coach labelled on
  const main = stage($("court"), 0.8);
  const lo = () => (whole ? 0 : Math.max(0, drive().win[0] - drive().fps));
  const hi = () => (whole ? drive().n_frames - 1 : drive().win[1]);
  function resize() { resizeStage(main); draw(); }
  function eventAt(d, fr) {  // the provider's last event, for two seconds after it
    let e = null;
    d.events.forEach((x) => { if (x.frame <= fr && fr - x.frame <= 2 * d.fps) e = x; });
    return e;
  }
  function draw() {
    const d = drive(), fr = Math.min(d.n_frames - 1, Math.max(0, Math.round(f)));
    drawn = render(main, d, fr, { measure: measureOn, big: film, events: true });
    const t = (fr - d.drive_start_index) / d.fps;
    const ph = fr < d.win[0] ? "before the labelled part" : fr > d.win[1] ? "after the labelled part" : t < 0 ? "before the drive" : "the drive";
    $("phase").textContent = `${t < 0 ? "-" : ""}${fmt(Math.abs(t))} s \u00b7 ${ph}`;
    const e = eventAt(d, fr);
    drawn.event = e ? e.text : "";
    $("now").textContent = drawn.event;
    $("scrub").value = String(fr);
  }
  function buildTrack() {
    const d = drive(), n = d.n_frames - 1, tr = $("track"), pc = (fr) => (100 * fr / n) + "%";
    tr.textContent = "";
    const bar = document.createElement("span"); bar.className = "winbar";
    bar.style.left = pc(d.win[0]); bar.style.width = pc(d.win[1] - d.win[0]); tr.appendChild(bar);
    const lab = document.createElement("span"); lab.className = "winlab"; lab.textContent = "labelled on this part";
    if (d.win[0] / n > 0.5) { lab.style.right = (100 - 100 * d.win[1] / n) + "%"; } else lab.style.left = pc(d.win[0]);
    tr.appendChild(lab);
    const list = $("evList"); list.textContent = "";
    d.events.forEach((e) => {
      const m = document.createElement("span"); m.className = "ev " + e.kind; m.style.left = pc(e.frame); m.title = e.text; tr.appendChild(m);
      const li = document.createElement("li"), b = document.createElement("button"), tm = document.createElement("b");
      const t = (e.frame - d.drive_start_index) / d.fps;
      tm.textContent = `${t < 0 ? "-" : ""}${fmt(Math.abs(t))} s`; b.type = "button"; b.append(tm, e.text);
      b.addEventListener("click", () => { play(false); f = e.frame; draw(); });
      li.appendChild(b); list.appendChild(li);
    });
    $("evSum").textContent = `Events of this possession (${d.events.length})`;
    $("scrub").max = String(n);
  }
  function renderUI() {
    const d = drive(), list = shown(), at = list.indexOf(cur), m = measureOf(d);
    $("driveId").textContent = "Drive " + d.id;
    $("verdict").textContent = d.chain ? (d.helps.length > 1 ? `On a second look, ${d.helps.length} helps in this drive` : "On a second look, the coach sees") : verdict(d);
    const ol = $("chain"); ol.textContent = ""; ol.hidden = !d.chain;
    if (d.chain) d.helps.forEach((h) => { const li = document.createElement("li"); li.textContent = helpLine(h); ol.appendChild(li); });
    $("scored").hidden = !(d.chain || d.later);
    $("scored").textContent = d.chain ? "The label that was scored: " + verdict(d) : d.later ? d.later + ". The label is the one that was scored." : "";
    const me = $("measure"); me.textContent = "";
    if (m) {
      const b = (t) => { const e = document.createElement("b"); e.textContent = t; return e; };
      me.append("Where the labelled part ends, the helper is ", b(fmt(m.helper) + " ft"), " from his man; the nearest other defender, ", b(fmt(m.other) + " ft"), ".");
    }
    $("pos").textContent = `${at + 1} of ${list.length}`;
    $("prev").disabled = at <= 0; $("next").disabled = at < 0 || at === list.length - 1;
    document.querySelectorAll(".chip").forEach((c) => {
    const order = shown();
      const k = Number(c.dataset.k);
      c.hidden = !inFilter(data[k]); c.classList.toggle("cur", k === cur);
      c.style.order = filter === "alone" ? String(order.indexOf(k)) : "";
      c.setAttribute("aria-current", k === cur ? "true" : "false");
    });
    document.querySelectorAll("#filters button").forEach((b) => {
      b.setAttribute("aria-pressed", String(b.dataset.f === filter));
      const test = FILTERS.find((x) => x[0] === b.dataset.f);
      b.textContent = `${test[1]} (${data.filter((x) => x.round === round && test[2](x)).length})`;
    });
    document.querySelectorAll("#rounds button").forEach((b) => b.setAttribute("aria-pressed", String(Number(b.dataset.round) === round)));
    $("measureBtn").setAttribute("aria-pressed", String(measureOn));
    $("wholeBtn").setAttribute("aria-pressed", String(whole));
  }
  function goto(k) { cur = Math.max(0, Math.min(data.length - 1, k)); f = lo(); buildTrack(); renderUI(); draw(); play(!reduced); }
  function setFilter(name) {
    filter = name;
    if (!inFilter(drive())) {
      const list = shown();
      if (!list.length) { filter = "all"; renderUI(); return; }
      cur = list[0]; f = lo(); buildTrack(); draw(); play(!reduced);
    }
    renderUI();
  }
  function setWhole(on) { whole = !!on; renderUI(); if (playing) { f = lo(); } draw(); }
  function setRound(n) { round = n; filter = "all"; setFilter("all"); }
  function setFilm(on) { film = !!on; document.documentElement.classList.toggle("film", film); resize(); }
  function setMeasure(on) { measureOn = !!on; renderUI(); draw(); }
  function select(id) {
    const k = data.findIndex((d) => d.id === id); if (k < 0) return false;
    play(false); round = data[k].round; if (!inFilter(data[k])) filter = "all";
    cur = k; f = lo(); buildTrack(); renderUI(); draw(); return true;
  }
  function play(on) {
    playing = on;
    if (on && (f >= hi() || f < lo())) f = lo();
    $("play").textContent = playing ? "Pause" : "Play";
    kick();
  }

  // ---- the showcase: four drives on a loop, each on its own small stage
  const HOLD = 1.6;  // seconds a card rests on its last frame, where the measure is drawn
  const cards = cases.map((c) => {
    const d = data.find((x) => x.id === c.id);
    const el = document.createElement("button"); el.type = "button"; el.className = "case"; el.dataset.id = c.id;
    const title = document.createElement("span"); title.className = "title"; title.textContent = c.title;
    const canvas = document.createElement("canvas"); canvas.setAttribute("role", "img"); canvas.setAttribute("aria-label", "The drive, from above");
    const line = document.createElement("span"); line.className = "line";
    // the label that was scored, also where he looked again: the second look is in the viewer below
    line.textContent = `Drive ${c.id} \u00b7 the coach's label: ${verdict(d)}` + (d.chain ? " \u00b7 he looked again after the scores: see it below" : "") +
      (d.round === 5 ? " \u00b7 round 5, not one of the __NALL__" : "");
    el.append(title, canvas, line); $("cases").appendChild(el);
    el.addEventListener("click", () => { select(c.id); $("evidence").scrollIntoView({ behavior: reduced ? "auto" : "smooth", block: "start" }); play(!reduced); });
    return { id: c.id, d, el, S: null, canvas, f: reduced ? d.win[1] : d.win[0], hold: 0, visible: false, ticks: 0, drawn: null };
  });
  // every card shows the same stretch of court: as deep as the four that matter ever stand in the four
  // clips plus two steps, and never past 37 ft from the baseline; whoever is beyond is out of the picture
  let deep = -22;
  cards.forEach((c) => c.d.players_xy.slice(c.d.win[0], c.d.win[1] + 1).forEach((fr) => fr.forEach((p, k) => { if (role(c.d, k) && p[0] > deep) deep = p[0]; })));
  cards.forEach((c) => { c.S = stage(c.canvas, Math.min(-9, deep + 5)); });
  $("cases").style.setProperty("--ncases", String(cards.length));
  $("cases").style.setProperty("--title-lines", cards.length > 4 ? "3" : "2");  // narrower cards wrap a line more
  function drawCard(c) { c.drawn = render(c.S, c.d, Math.min(c.d.win[1], Math.max(c.d.win[0], Math.round(c.f))), { measure: true, big: false }); }
  function resizeCards() { cards.forEach((c) => { resizeStage(c.S); drawCard(c); }); }
  if (window.IntersectionObserver) {
    const io = new IntersectionObserver((es) => {
      es.forEach((e) => { cards.find((x) => x.canvas === e.target).visible = e.isIntersecting; });
      kick();
    });
    cards.forEach((c) => io.observe(c.canvas));
  } else cards.forEach((c) => { c.visible = true; });

  // ---- one loop for everything that moves
  let running = false, last = 0;
  function kick() { if (!running && (playing || (!reduced && cards.some((c) => c.visible)))) { running = true; last = performance.now(); requestAnimationFrame(loop); } }
  function loop(now) {
    const dt = Math.min(0.1, (now - last) / 1000); last = now;
    if (playing) {
      f += dt * drive().fps * speed;
      if (f >= hi()) { f = hi(); playing = false; $("play").textContent = "Play"; }
      draw();
    }
    if (!reduced) cards.forEach((c) => {
      if (!c.visible) return;
      const end = c.d.win[1];
      if (c.f >= end) { c.hold += dt; if (c.hold >= HOLD) { c.f = c.d.win[0]; c.hold = 0; } }
      else c.f = Math.min(end, c.f + dt * c.d.fps * 0.5);
      c.ticks++; drawCard(c);
    });
    running = playing || (!reduced && cards.some((c) => c.visible));
    if (running) requestAnimationFrame(loop);
  }

  // ---- wiring
  $("scrub").addEventListener("input", (e) => { play(false); f = Number(e.target.value); draw(); });
  $("play").addEventListener("click", () => play(!playing));
  $("measureBtn").addEventListener("click", () => setMeasure(!measureOn));
  $("wholeBtn").addEventListener("click", () => setWhole(!whole));
  document.querySelectorAll(".speed button").forEach((bt) => bt.addEventListener("click", () => {
    speed = Number(bt.dataset.speed);
    document.querySelectorAll(".speed button").forEach((o) => o.setAttribute("aria-pressed", String(o === bt)));
  }));
  $("prev").addEventListener("click", () => { const l = shown(), at = l.indexOf(cur); if (at > 0) goto(l[at - 1]); });
  $("next").addEventListener("click", () => { const l = shown(), at = l.indexOf(cur); if (at >= 0 && at < l.length - 1) goto(l[at + 1]); });
  const alone = (rnd) => data.filter((d) => d.round === rnd && FILTERS.find((x) => x[0] === "alone")[2](d)).length;
  const wb = $("watch"), ws = document.createElement("span");
  wb.textContent = `The drives to watch: ${alone(4) + alone(3)}`;
  ws.textContent = `The last man stepped out and nobody took his man: ${alone(4)} on drives never seen, ${alone(3)} on drives seen before. Ordered by how far the helper ends from his man.`;
  wb.appendChild(ws);
  wb.addEventListener("click", () => { setFilter("alone"); $("evidence").scrollIntoView({ behavior: reduced ? "auto" : "smooth", block: "start" }); });
  const onResize = () => { resize(); resizeCards(); };
  window.addEventListener("resize", onResize);
  // A scrollbar that appears after the first draw narrows the courts: redraw.
  if (window.ResizeObserver) new ResizeObserver(() => {
    if (main.canvas.clientWidth !== main.cssW || cards.some((c) => c.canvas.clientWidth !== c.S.cssW)) onResize();
  }).observe(main.canvas);
  if (document.fonts && document.fonts.ready) document.fonts.ready.then(() => { if (!playing) draw(); cards.forEach(drawCard); });

  FILTERS.forEach(([name]) => {
    const b = document.createElement("button"); b.type = "button"; b.dataset.f = name;
    b.addEventListener("click", () => setFilter(name)); $("filters").appendChild(b);
  });
  document.querySelectorAll("#rounds button").forEach((b) => b.addEventListener("click", () => setRound(Number(b.dataset.round))));
  data.forEach((d, k) => {
    const c = document.createElement("button"); c.type = "button"; c.className = "chip"; c.dataset.k = String(k);
    c.textContent = d.id.slice(1); c.setAttribute("aria-label", "Drive " + d.id); c.addEventListener("click", () => goto(k));
    $("chips").appendChild(c);
  });

  // For a film recorder and for tests: select and seek draw synchronously; state() and cards() say what was
  // drawn. seek() indexes the whole chance; window() is the part the coach labelled on; a card's frames
  // count from the start of that part.
  // A link can name a drive: /#N30 opens round 5's drive, which is in no list.
  function fromHash() {
    const id = location.hash.slice(1);
    if (!id || !select(id)) return;
    $("evidence").scrollIntoView({ behavior: "auto", block: "start" }); play(!reduced);
  }
  window.addEventListener("hashchange", fromHash); fromHash();
  window.viewer = {
    select,
    seek(frame) { play(false); f = Math.max(0, Math.min(drive().n_frames - 1, frame)); draw(); },
    play(on) { play(!!on); },
    ids() { return data.map((d) => d.id); },
    film(on) { setFilm(on); },
    measure(on) { setMeasure(on); },
    state() {
      const d = drive();
      return { id: d.id, frame: Math.round(f), frames: d.n_frames, round, filter, playing, measure: drawn.measure,
        tags: drawn.tags, dots: drawn.dots, overlaps: drawn.overlaps, cssH: main.cssH, cssW: main.cssW,
        window: d.win.slice(), whole, range: [lo(), hi()], event: drawn.event, events: d.events.length, marks: drawn.marks,
        helps: d.helps.length, chain: d.chain, words: d.roles.filter(Boolean).flatMap((r) => r[1]) };
    },
    window() { return drive().win.slice(); },
    whole(on) { setWhole(on); },
    cards() {
      return cards.map((c) => ({ id: c.id, frame: c.f - c.d.win[0], frames: c.d.win[1] - c.d.win[0] + 1, ticks: c.ticks, visible: c.visible,
        measure: c.drawn.measure, overlaps: c.drawn.overlaps, tags: c.drawn.tags.length, cssW: c.S.cssW,
        backing: c.canvas.width / (window.devicePixelRatio || 1) }));
    },
    cardSeek(id, frame) { const c = cards.find((x) => x.id === id); c.f = Math.max(c.d.win[0], Math.min(c.d.win[1], c.d.win[0] + frame)); drawCard(c); },
  };

  if (/[?&]film=1\b/.test(location.search)) document.documentElement.classList.add("film"), film = true;
  f = lo();
  resizeStage(main); resizeCards(); buildTrack(); renderUI(); draw(); play(!reduced);
})();
</script>
</body>
</html>
"""


if __name__ == "__main__":
    OUT.write_text(build(), encoding="utf-8")
    print(f"wrote {OUT} ({OUT.stat().st_size // 1024} KiB)")
