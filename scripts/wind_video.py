"""D2: the one-minute silent video of "What does a help take away?", captured from the built page.

Usage (needs the `page` and `figures` extras and the Playwright Chromium)::

    uv run --extra page --extra figures python scripts/wind_video.py [--out DIR] [--scenes 3,4]
                                                                   [--keep-frames]
    uv run --extra figures python scripts/wind_video.py --check [--out DIR]

The six scenes and their windows are read from the `[m:ss-m:ss]` headers of
`tasks/video_script_wind.md`, so the script and the cut cannot drift apart; together they must
last 60 s or less. Scenes 1-4 and 6 are the page itself (viewport 1920x1080, device scale 2, the
machine's GPU), driven from the console frame by frame (`wind.seek`, `wind.flight`, never
wall-clock playback), one screenshot per frame at 25 fps. The page frames its own cast (20q), so
the whole viewport is filmed, its controls hidden and its tags set larger by CSS injected before
the page loads (so the page's own placement sees the larger boxes).

The hook is the page's: its drive, its length T, its two slow windows (the help and the
kick-out), the hold and the rise are read off `wind.T`, `wind.hookTime`, `wind.HOLD_S` and
`wind.FLIGHT_S` and checked against `reports/help_scenes.json`, never typed. Scenes 1-2 run the
page's clock from the drive's start to the help frame, stretched over their 8 s; scene 3 holds the
help and draws a lane from the ball handler to the rim (D5) on "the easy shot"; scene 4 runs on at
the page's own pace to the release, holds, rises and lands in plan, the commit on "We fixed".
Scene 5 is a count card, then figure 1's rows 1 and 2, cut from the PNG the README carries at
`chain_links.py`'s row geometry; scene 6 the plan view under rows 3 and 5, the shares and the
claim's limit (D6), then the closing card (D7). Each overlay comes in on its words (VOICE, LEAD
before the guide voice says them). Every number on a card is a cell of
`near_help_effect_summary.csv` and every line on a card stands in the README, so a spoiled cell is
refused; each figure row's dot and interval are read back off its pixels against the summary.

Everything the video adds is CSS and DOM at capture time or drawn over the frame; neither the
page nor the template is touched. The MP4 is silent, H.264, its length read back with ffprobe.
`--check` reads every overlay back off the built MP4: present 0.3 s after its cue, absent on the
frame before, each row's estimate off its pixels, and writes a contact sheet of one frame a cue.
"""

from __future__ import annotations

import argparse
import io
import json
import math
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from chain_links import (  # noqa: E402
    CHAIN,
    CHAIN_FOOT_IN,
    CHAIN_HEADER_IN,
    CHAIN_ROW_IN,
    CHAIN_WIDTH_IN,
    chain_rows,
    nice_limit,
)

REPORTS = ROOT / "reports"
PAGE = REPORTS / "nobody_helps_the_helper.html"
SCRIPT = ROOT / "tasks" / "video_script_wind.md"
SCENES_JSON = REPORTS / "help_scenes.json"
SUMMARY = REPORTS / "near_help_effect_summary.csv"
CHAIN_PNG = REPORTS / "figures" / "help_chain_links.png"
README = ROOT / "README.md"
MP4_NAME, LOG_NAME, SHEET_NAME = "nobody_helps_the_helper.mp4", "wind_film_log.json", "wind_cues.jpg"
FPS = 25
W, H = 1920, 1080
DPR = 2
TOTAL_MIN, TOTAL_MAX = 59.0, 60.0  # a minute: not a second over

# Larger tags (the page's 13 px read at about 3 px on a phone), set before the page's own script
# measures them; the controls are not filmed.
TAG_JS = """
(() => {
  const s = document.createElement('style');
  s.textContent = '.tag{font-size:30px !important;padding:2px 7px !important}'
    + '#controls{display:none !important}html,body{overflow:hidden !important}';
  const add = () => (document.head || document.documentElement).appendChild(s);
  if (document.documentElement) add();
  else new MutationObserver((m, o) => { if (document.documentElement) { o.disconnect(); add(); } })
    .observe(document, {childList: true});
})();
"""

# What the capture adds to the page while it films: an SVG layer for the lane (D5).
INSTALL_JS = """
() => {
  const ns = 'http://www.w3.org/2000/svg';
  const svg = document.createElementNS(ns, 'svg');
  svg.id = 'vlane'; svg.setAttribute('viewBox', '0 0 1920 1080');
  Object.assign(svg.style, {position: 'fixed', left: '0', top: '0', width: '1920px', height: '1080px',
                            pointerEvents: 'none', zIndex: '40', opacity: '0'});
  const mk = (tag, id, attrs) => {
    const e = document.createElementNS(ns, tag); e.id = id;
    for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, v);
    svg.appendChild(e); return e;
  };
  mk('path', 'vlane-fill', {fill: '#fff', 'fill-opacity': '0.3', stroke: 'none'});
  mk('path', 'vlane-back', {fill: 'none', stroke: '#000', 'stroke-opacity': '0.55', 'stroke-width': '10',
                            'stroke-linejoin': 'round'});
  mk('path', 'vlane-edge', {fill: 'none', stroke: '#fff', 'stroke-width': '5', 'stroke-linejoin': 'round'});
  const t = mk('text', 'vlane-label', {'font-size': '46', 'font-weight': '800', 'text-anchor': 'start',
    'font-family': 'Segoe UI, Arial, sans-serif', fill: '#fff', stroke: '#1a1a1a', 'stroke-width': '9',
    'paint-order': 'stroke', 'stroke-linejoin': 'round'});
  t.textContent = 'the easy shot';
  document.body.appendChild(svg);
  return true;
}
"""

# One evaluate per frame: act on the page, lay the lane out from the page's own positions and
# projection, wait two animation frames, then read everything the checks need, so nothing can move
# between the action and the reading.
FRAME_JS = """
async ([S, L]) => {
  const w = window.wind, g = (i) => document.getElementById(i);
  const frames = (n) => new Promise(r => { const f = (k) => k ? requestAnimationFrame(() => f(k - 1)) : r(); f(n); });
  if (S.act === 'seek') w.seek(S.t);
  else if (S.act === 'flight') w.flight(S.p);
  else if (S.act === 'plan') { if (w.state().view !== 'plan') w.flight(1); w.seek(S.t); }
  g('top').style.opacity = String(S.top);
  g('vlane').style.opacity = String(S.lane);
  g('panel').style.opacity = String(S.panel);
  await frames(2);
  // D5: a band on the floor from the ball handler's feet to the floor under the rim, L.width feet
  // wide, its last L.head feet an arrowhead; straight lines on the floor project to straight lines
  let poly = null, label = null;
  if (S.lane > 0) {
    const a = w.state().positions.players[L.handler], dx = L.hoop - a[0], dy = -a[1];
    const len = Math.hypot(dx, dy), ux = dx / len, uy = dy / len, nx = -uy, ny = ux;
    const at = (s, o) => w.project(a[0] + ux * s + nx * o, a[1] + uy * s + ny * o, 0);
    const b = len - L.head, hw = L.width / 2;
    poly = [at(0, hw), at(b, hw), at(b, L.headw), at(len, 0), at(b, -L.headw), at(b, -hw), at(0, -hw)];
    const d = poly.map((p, i) => (i ? 'L' : 'M') + p[0].toFixed(1) + ' ' + p[1].toFixed(1)).join('') + 'Z';
    for (const id of ['vlane-fill', 'vlane-back', 'vlane-edge']) g(id).setAttribute('d', d);
    // the label right of the arrowhead's widest point, on the floor's side away from the players
    const right = poly[2][0] > poly[4][0] ? poly[2] : poly[4], lab = g('vlane-label');
    lab.setAttribute('x', (right[0] + 24).toFixed(1));
    lab.setAttribute('y', (right[1] + 16).toFixed(1));
    await frames(1);
    const bb = lab.getBBox();
    label = [bb.x, bb.y, bb.x + bb.width, bb.y + bb.height];
  }
  const st = w.state(), cam = w.camera();
  const m = (A, v) => [0,1,2,3].map(r => A[r]*v[0] + A[4+r]*v[1] + A[8+r]*v[2] + A[12+r]*v[3]);
  const [hx, hy] = st.positions.players[L.handler];
  const q = m(cam.projection, m(cam.view, m(cam.world, [hx, hy, 0, 1])));
  const indep = [(q[0]/q[3]*0.5 + 0.5) * cam.width, (1 - (q[1]/q[3]*0.5 + 0.5)) * cam.height];
  const tags = Array.from(document.querySelectorAll('#tags .tag')).map(e => {
    const b = e.getBoundingClientRect(); return [b.x, b.y, b.x + b.width, b.y + b.height]; }).filter(b => b[2] > b[0]);
  const V = cam.view, eye = [0,1,2].map(i => -(V[4*i]*V[12] + V[4*i+1]*V[13] + V[4*i+2]*V[14]));
  return {scene: st.scene, t: st.t, view: st.view, cam: cam.type, eye: eye, players: st.positions.players,
          handler_px: indep, poly: poly, label: label, tags: tags,
          top: parseFloat(g('top').style.opacity), lane: parseFloat(g('vlane').style.opacity),
          panel: parseFloat(g('panel').style.opacity)};
}
"""


# ---------------------------------------------------------------- the script's windows


@dataclass(frozen=True)
class Scene:
    n: int
    start: int
    end: int
    name: str
    line: str

    @property
    def frames(self) -> int:
        return (self.end - self.start) * FPS


HEADER = re.compile(r"^\*\*\[(\d+):(\d{2})-(\d+):(\d{2})\] Scene (\d+), ([^.]*)\.\*\*")


def parse_script(text: str) -> list[Scene]:
    """The scenes, in order, from the `**[m:ss-m:ss] Scene N, name.**` headers and the quoted
    lines (`>`) under each. Refuses windows that are not contiguous from 0, or a total that is
    not a minute: 59 to 60 s, never over."""
    scenes: list[Scene] = []
    for ln in text.splitlines():
        m = HEADER.match(ln)
        if m:
            a, b, c, d = (int(m.group(i)) for i in range(1, 5))
            scenes.append(Scene(int(m.group(5)), a * 60 + b, c * 60 + d, m.group(6), ""))
        elif ln.startswith(">") and scenes:
            last = scenes[-1]
            joined = (last.line + " " + ln.lstrip("> ").strip()).strip()
            scenes[-1] = Scene(last.n, last.start, last.end, last.name, joined)
    if not scenes:
        raise ValueError("no scene headers found")
    if scenes[0].start != 0:
        raise ValueError(f"the first scene starts at {scenes[0].start} s, not 0")
    for prev, nxt in zip(scenes, scenes[1:], strict=False):
        if nxt.start != prev.end:
            raise ValueError(f"scene {prev.n} ends at {prev.end} s, scene {nxt.n} starts at {nxt.start}")
    for s in scenes:
        if s.end <= s.start:
            raise ValueError(f"scene {s.n} has no length")
    total = scenes[-1].end
    if not TOTAL_MIN <= total <= TOTAL_MAX:
        raise ValueError(f"the scenes add up to {total} s, not {TOTAL_MIN} to {TOTAL_MAX}")
    return scenes


# ---------------------------------------------------------------- the voice and the README

#: The phrases that define the measure, spoken in the README's own words (owner, 2026-11-02:
#: the video and the README must say the same thing the same way).
README_PHRASES = (  # v16: the README's title, opening, source, pre-registration and "Run it"
    "what does a help take away",  # scene 1, the title
    "the off-ball defender nearest the ball can step in",  # scene 2, the opening's first sentence
    "coaches expect that help to take away the easy shot",  # scene 3
    "make the attack work for the next one: more passes", "a worse shot",  # scene 4
    "we fixed that expectation in git before computing it",  # scene 4, the hash is on the card
    "ten skillcorner games of the liga acb",  # scene 5, the source
    "where the near helper steps in and does not go back", "where he stays home",  # scene 5
    "takes away the rim", "adds a pass in about one drive in five",  # scene 5
    "drives with a shot, it comes", "after the drive starts in both groups",  # scene 6, the time
    "the rim attempt turns into a three, and the drive is worth the same",  # scene 6, the value
    "run it", "recomputes every number",  # scene 6, the call to action (the file is on the card)
)
UNSIGNED = re.compile(r"\d+(?:\.\d+)?")


def check_against_readme(scenes: list[Scene], readme: str) -> None:
    """Every number spoken is in the README and each defining phrase is said as the README says
    it (case aside). Raises ValueError naming the first that is not."""
    spoken = " ".join(s.line for s in scenes).lower()
    readme = readme.lower()
    known = set(UNSIGNED.findall(readme))
    for tok in UNSIGNED.findall(spoken):
        if tok not in known:
            raise ValueError(f"the voice says {tok}, which the README does not")
    for phrase in README_PHRASES:
        if phrase not in readme:
            raise ValueError(f"the README no longer says {phrase!r}")
        if phrase not in spoken:
            raise ValueError(f"the voice does not say {phrase!r} as the README does")


#: Where each overlay comes in: (scene, the words it lands on, when the guide voice starts them,
#: seconds into the scene). Measured 2026-11-02 on the v16 lines with the guide voice (edge-tts
#: en-GB-RyanNeural through `data/processed/voice/jury/guide_voice.py`, each phrase's first word
#: boundary; `voice_offsets` reads them from its words.json). An overlay comes in LEAD before its
#: words, never before its scene: another voice will be slower or faster, and an early cut is the
#: safer. The count card and the band have no word of their own: they come in with their scene.
VOICE = {
    "lane": (3, "the easy shot", 1.86),
    "fixed": (4, "We fixed", 5.91),
    "count": (5, "On ten SkillCorner games", 0.10),
    "row1": (5, "takes away the rim", 10.53),
    "row2": (5, "adds a pass", 14.31),
    "row3": (6, "Not the clock", 0.10),
    "band": (6, "Not the clock", 0.10),
    "row5": (6, "Not the value", 7.33),
    "shares": (6, "the rim attempt", 8.35),
    "close": (6, "Run it", 12.97),
}
LEAD = 0.2
FADE_F = 6  # frames an overlay or a cut takes to come in: whole well before 0.3 s
TITLE_FADE_F = 15  # frames the page's title band takes to leave, at the start of scene 2
CHECK_ON = round(0.3 * FPS)  # the check reads an overlay this many frames after its cue


def _words(text: str) -> list[str]:
    return [re.sub(r"[^a-z0-9.'-]", "", w) for w in text.lower().split()]


def cue_frames(scenes: list[Scene]) -> dict[str, tuple[int, int]]:
    """Each overlay's first frame, (in its scene, in the cut): LEAD before its words, never before
    its scene. Refuses a cue whose words its scene's line no longer says, or says after the next
    cue's (the overlays follow the voice in order)."""
    by = {s.n: s for s in scenes}
    out: dict[str, tuple[int, int]] = {}
    last: dict[int, int] = {}
    for name, (n, phrase, offset) in VOICE.items():
        line = _words(by[n].line)
        p = _words(phrase)
        hits = [i for i in range(len(line) - len(p) + 1) if line[i: i + len(p)] == p]
        if not hits:
            raise ValueError(f"cue {name}: scene {n} no longer says {phrase!r}")
        if hits[0] < last.get(n, 0):
            raise ValueError(f"cue {name}: {phrase!r} comes before the previous cue's words in scene {n}")
        last[n] = hits[0]
        k = math.ceil(round(max(0.0, offset - LEAD) * FPS, 6))
        if not 0 <= k < by[n].frames:
            raise ValueError(f"cue {name} at {offset} s is outside scene {n}")
        out[name] = (k, by[n].start * FPS + k)
    return out


def voice_offsets(words: list[dict], scenes: list[Scene]) -> dict[str, float]:
    """Each cue's words as the guide voice times them: the start of the phrase's first word in
    guide_voice.py's words.json (one entry a scene, words as (text, start, end))."""
    by = {w["n"]: w["words"] for w in words}
    out = {}
    for name, (n, phrase, _) in VOICE.items():
        toks = [_words(w[0]) for w in by[n]]
        flat = [(i, t) for i, ts in enumerate(toks) for t in ts]
        p = _words(phrase)
        hit = next((j for j in range(len(flat) - len(p) + 1) if [t for _, t in flat[j: j + len(p)]] == p), None)
        if hit is None:
            raise ValueError(f"cue {name}: the guide voice does not say {phrase!r} in scene {n}")
        out[name] = float(by[n][flat[hit][0]][1])
    return out


def check_voice(words: list[dict], scenes: list[Scene], tol: float = 0.15) -> dict[str, float]:
    """The cue offsets typed in VOICE against a fresh guide voice; raises ValueError past `tol`."""
    got = voice_offsets(words, scenes)
    for name, (_, phrase, offset) in VOICE.items():
        if abs(got[name] - offset) > tol:
            raise ValueError(f"cue {name}: {phrase!r} at {got[name]:.2f} s on the guide voice, VOICE says {offset}")
    return got


# ---------------------------------------------------------------- what a card may say

NUMBER = re.compile(r"-?\d+(?:\.\d+)?")
COMMIT = "63ffcb2"  # the commit that fixed the expectation, as the README cites it


def check_slide_numbers(text: str, cells: dict[str, float]) -> list[str]:
    """Every number typed on a slide must equal one of the CSV cells at the precision it is
    printed with. Returns the numbers found; raises ValueError naming the first that is not."""
    found = NUMBER.findall(text)
    for tok in found:
        dec = len(tok.split(".")[1]) if "." in tok else 0
        if not any(round(v, dec) == float(tok) for v in cells.values()):
            raise ValueError(f"the slide types {tok}, which no cell of {SUMMARY.name} gives")
    return found


def summary_cells(path: Path | None = None) -> dict[str, float]:
    """The values a card may print, from near_help_effect_summary.csv's `all` stratum: the two
    groups' drives and their shares of drives ending at the rim and of first shots that are threes,
    in percent."""
    df = pd.read_csv(path or SUMMARY)
    a = df[df["stratum"] == "all"].set_index("measure")
    for m in ("rim", "three"):
        if m not in a.index:
            raise ValueError(f"{(path or SUMMARY).name}: no 'all' row for {m}")
    return {"near help drives": float(a.loc["rim", "n_committed"]),
            "stays home drives": float(a.loc["rim", "n_ref"]),
            "rim, near help": 100 * float(a.loc["rim", "committed"]),
            "rim, stays home": 100 * float(a.loc["rim", "ref"]),
            "three, near help": 100 * float(a.loc["three", "committed"]),
            "three, stays home": 100 * float(a.loc["three", "ref"])}


def plain(text: str) -> str:
    """Text as a card line is matched against the README: lowercase, no code or emphasis marks,
    one space between words."""
    return re.sub(r"\s+", " ", re.sub(r"[`*]", "", text)).strip().lower()


def card_lines(c: dict[str, float]) -> dict[str, list[tuple[str, tuple[str, ...]]]]:
    """Every line the video writes, by card: (the line, the README phrases it carries; empty when
    the whole line is one). The numbers are formatted from the summary's cells."""
    return {
        "lane": [("the easy shot", ())],
        "fixed": [(f"Fixed in git before computing: {COMMIT}", ("in git before computing", COMMIT))],
        "count": [("On ten SkillCorner games of the Liga ACB", ()),
                  (f"{c['near help drives']:.0f} drives where the near helper steps in and does not go back", ()),
                  (f"against {c['stays home drives']:.0f} where he stays home", ())],
        "rows": [("The coach's chain: near help minus stays home", ())],
        "shares": [(f"{c['rim, near help']:.0f} % of those drives end at the basket, "
                    f"against {c['rim, stays home']:.0f} %", ()),
                   (f"The first shot is a three in {c['three, near help']:.0f} % "
                    f"against {c['three, stays home']:.0f} %", ())],
        "band": [("An association, not a shown effect", ())],
        "close": [(CLOSING["title"], ()), (CLOSING["entry"], ()), (CLOSING["page"], ()),
                  (CLOSING["code"], ()),
                  (CLOSING["run"], ("run it", "scripts/check_readme.py recomputes every number")),
                  (CLOSING["fixed"], ("in git before computing", COMMIT))],
    }


def check_cards(lines: dict[str, list[tuple[str, tuple[str, ...]]]], cells: dict[str, float],
                readme: str) -> None:
    """Every number on a card a cell of the summary at its printed precision (the commit and the
    closing card's credits are not measures), and every line, or each phrase it names, word for
    word in the README. Raises ValueError naming the first that is not."""
    text = plain(readme)
    for card, rows in lines.items():
        for line, phrases in rows:
            if card != "close":
                check_slide_numbers(line.replace(COMMIT, ""), cells)
            for ph in phrases or (line,):
                if plain(ph) not in text:
                    raise ValueError(f"the {card} card says {ph!r}, which the README does not")


# ---------------------------------------------------------------- figure 1, cut by its rows

ROW_TOL = 0.015  # of the axis's span: how far a dot or an interval end read off the pixels may sit


def chain_png() -> object:
    from PIL import Image

    png = Image.open(CHAIN_PNG)
    if png.mode == "RGBA":
        flat = Image.new("RGB", png.size, "white")
        flat.paste(png, mask=png.getchannel("A"))
        return flat
    return png.convert("RGB")


def row_boxes(png) -> list[tuple[int, int, int, int]]:
    """Figure 1's five row boxes in its pixels, from chain_links.py's geometry: the dpi is the
    PNG's width over CHAIN_WIDTH_IN, and a PNG whose height is not that geometry's is refused."""
    dpi = png.width / CHAIN_WIDTH_IN
    want = (CHAIN_HEADER_IN + len(CHAIN) * CHAIN_ROW_IN + CHAIN_FOOT_IN) * dpi
    if abs(png.height - want) > 1:
        raise ValueError(f"{CHAIN_PNG.name} is {png.height} px high, chain_links.py's geometry gives {want:.0f}")
    return [(0, round((CHAIN_HEADER_IN + i * CHAIN_ROW_IN) * dpi), png.width,
             round((CHAIN_HEADER_IN + (i + 1) * CHAIN_ROW_IN) * dpi)) for i in range(len(CHAIN))]


def read_row(img) -> dict[str, float]:
    """A chain row's estimate read off its pixels, at any scale, as fractions of its axis (0 at
    -limit, 1 at +limit): the axis is the longest dark run across the chart band, the interval the
    row of near-black pixels with the most of them, the dot the widest run of tall near-black
    columns on it (the grey zero line is lighter and one pixel wide)."""
    a = np.asarray(img.convert("L"), dtype=float)
    h, w = a.shape
    s = w / 1680  # 1 at the PNG's 200 dpi
    y0, x0 = int(0.30 * h), int(0.30 * w)
    band = a[y0: int(0.515 * h), x0: int(0.68 * w)]
    dark = band < 150
    sy = int(np.argmax(dark.sum(1)))
    cols = np.where(dark[max(0, sy - 1): sy + 2].any(0))[0]
    if len(cols) < 50 * s:
        raise ValueError("no axis in the row")
    runs = np.split(cols, np.where(np.diff(cols) > 1)[0] + 1)
    axis = max(runs, key=len)
    left, right = float(axis[0]), float(axis[-1] + 1)
    ink = band[: max(1, sy - 2)] < 70
    ly = int(np.argmax(ink.sum(1)))
    r = max(2, round(14 * s))
    counts = ink[max(0, ly - r): ly + r + 1].sum(0)
    cand = np.where(counts >= max(3, round(11 * s)))[0]
    if not len(cand):
        raise ValueError("no dot in the row")
    dot = max(np.split(cand, np.where(np.diff(cand) > 1)[0] + 1), key=len)
    xd = float(dot.mean()) + 0.5
    on = np.where(ink[max(0, ly - 1): ly + 2].any(0))[0]
    line = next(g for g in np.split(on, np.where(np.diff(on) > 1)[0] + 1) if g[0] <= dot[0] and g[-1] >= dot[-1])

    def frac(x: float) -> float:
        return (x - left) / (right - left)

    return {"diff": frac(xd), "low": frac(float(line[0])), "high": frac(float(line[-1] + 1))}


def check_row(img, row: dict) -> dict[str, float]:
    """The row's dot and interval, read off its pixels, against the summary's (chain_rows, in
    the unit drawn); the axis is +-nice_limit as help_figures.py draws it. Returns the values
    read; raises ValueError naming the first that is off by more than ROW_TOL of the axis."""
    lim = nice_limit(1.15 * max(abs(row["low"]), abs(row["high"])))
    got = {k: -lim + 2 * lim * v for k, v in read_row(img).items()}
    for k in ("diff", "low", "high"):
        if abs(got[k] - row[k]) > ROW_TOL * 2 * lim:
            raise ValueError(f"figure 1's {row['link']} row draws its {k} at {got[k]:+.3f}, "
                             f"the summary says {row[k]:+.3f}")
    return got


def figure_rows(summary: pd.DataFrame | None = None) -> tuple[list, list[dict]]:
    """Figure 1's five rows cut from the PNG at chain_links.py's geometry, each refused unless its
    dot and interval are the summary's; with the summary's rows."""
    png = chain_png()
    rows = chain_rows(summary if summary is not None else pd.read_csv(SUMMARY))
    crops = [png.crop(b) for b in row_boxes(png)]
    for crop, row in zip(crops, rows, strict=True):
        check_row(crop, row)
    return crops, rows


# ---------------------------------------------------------------- the cards, drawn

INK, AMBER, AMBER_INK, GREY_TXT, PAPER, BAND_INK = "#1f1f1f", "#f0a33c", "#a85a00", "#555555", "#f7f5f0", "#231d19"
BAND_H = 90  # scene 6's band at the frame's foot
ROWS5_Y = (220, 560)  # scene 5: where rows 1 and 2 sit, scaled to the frame's width
ROWS5_HEAD_Y = 120
ROWS6_XY = ((120, 40), (120, 314))  # scene 6: rows 3 and 5 at the PNG's own size, no gap between
SHARES_BOX = (120, 588, 1804, 788)  # under row 5, no gap: a page tag in a gap reads cut in half
WASH = 0.55  # scene 6: how far the plan view behind the cards fades toward paper

CLOSING = {
    "title": "What does a help take away?",
    "entry": "A PySport x SkillCorner Analytics Cup 2.0 entry",
    "page": "javiersr1996.github.io/nobody-helps-the-helper",
    "repo": "github.com/javiersr1996/nobody-helps-the-helper",
    "data": "Data: SkillCorner opendata-basketball (MIT), ten games",
    "libs": "three.js (MIT) and the Quaternius mannequin (CC0), vendored; this repository: MIT",
    # D7, the README's What ships: the claim's script
    "code": "The claim: scripts/near_help_effect.py",
    # v16, the README's "Run it" and its pre-registration (said in the voice without the names)
    "run": "Run it: scripts/check_readme.py recomputes every number",
    "fixed": f"Fixed in git before computing: {COMMIT}",
}


def font(size: int, mono: bool = False):
    import matplotlib
    from PIL import ImageFont

    name = "DejaVuSansMono-Bold.ttf" if mono else "DejaVuSans-Bold.ttf"
    return ImageFont.truetype(str(Path(matplotlib.get_data_path()) / "fonts/ttf" / name), size)


def fit_font(draw, text: str, max_w: int, start: int, mono: bool = False):
    size = start
    while size > 20 and draw.textlength(text, font=font(size, mono)) > max_w:
        size -= 2
    return font(size, mono)


def alpha(k: int, k0: int) -> float:
    """An overlay's opacity on frame k when it comes in on frame k0: whole after FADE_F frames."""
    return float(min(1.0, max(0.0, (k - k0 + 1) / FADE_F)))


def fixed_card(lines):
    """Scene 4, on "We fixed": the commit, in the page's title band's dark, top left."""
    from PIL import Image, ImageDraw

    text = lines["fixed"][0][0]
    f = font(46)
    w = round(ImageDraw.Draw(Image.new("RGB", (1, 1))).textlength(text, font=f)) + 64
    img = Image.new("RGB", (w, 96), BAND_INK)
    ImageDraw.Draw(img).text((32, 48), text, font=f, fill="white", anchor="lm")
    return img


def count_card(lines):
    from PIL import Image, ImageDraw

    source, n_line, ref_line = (t for t, _ in lines["count"])
    n, rest = n_line.split(" ", 1)
    img = Image.new("RGB", (W, H), "white")
    d = ImageDraw.Draw(img)
    d.text((W / 2, 70), source, font=font(58), fill=GREY_TXT, anchor="mt")
    d.text((W / 2, 175), n, font=font(300), fill=AMBER_INK, anchor="mt")
    d.text((W / 2, 520), rest, font=fit_font(d, rest, 1800, 62), fill=INK, anchor="mt")
    d.text((W / 2, 700), ref_line, font=fit_font(d, ref_line, 1800, 96), fill=INK, anchor="mt")
    return img


def rows5_layout(lines, rows, with_second: float):
    """Scene 5 after the count: figure 1's caption, row 1, and row 2 at opacity `with_second`."""
    from PIL import Image, ImageDraw

    img = Image.new("RGB", (W, H), "white")
    d = ImageDraw.Draw(img)
    head = lines["rows"][0][0]
    d.text((W / 2, ROWS5_HEAD_Y), head, font=font(56), fill=INK, anchor="mt")
    a, b = rows5_images(rows)
    img.paste(a, (0, ROWS5_Y[0]))
    if with_second > 0:
        box = (0, ROWS5_Y[1], W, ROWS5_Y[1] + b.height)
        img.paste(Image.blend(img.crop(box), b, with_second), box[:2])
    return img


def rows5_images(rows):
    from PIL import Image

    s = W / rows[0].width
    return [r.resize((W, round(r.height * s)), Image.LANCZOS) for r in rows[:2]]


def shares_card(lines):
    from PIL import Image, ImageDraw

    x0, y0, x1, y1 = SHARES_BOX
    img = Image.new("RGB", (x1 - x0, y1 - y0), "white")
    d = ImageDraw.Draw(img)
    d.rectangle((0, 0, img.width - 1, img.height - 1), outline="#cdc8bc", width=2)
    for i, (t, _) in enumerate(lines["shares"]):
        d.text((40, 52 + 96 * i), t, font=fit_font(d, t, img.width - 80, 52), fill=INK, anchor="lm")
    return img


def band_card(lines):
    from PIL import Image, ImageDraw

    img = Image.new("RGB", (W, BAND_H), "white")
    d = ImageDraw.Draw(img)
    d.rectangle((0, 0, W, 5), fill=AMBER)
    t = lines["band"][0][0]
    d.text((W / 2, (BAND_H + 5) / 2), t, font=font(48), fill=INK, anchor="mm")
    return img


def row_card(crop):
    """A figure row as a card over scene 6: the PNG's pixels, a thin rule round them."""
    from PIL import Image

    img = Image.new("RGB", (crop.width + 4, crop.height + 4), "#cdc8bc")
    img.paste(crop, (2, 2))
    return img


def closing_card():
    from PIL import Image, ImageDraw

    img = Image.new("RGB", (W, H), PAPER)
    d = ImageDraw.Draw(img)
    c = CLOSING
    d.text((W / 2, 130), c["title"], font=fit_font(d, c["title"], 1700, 150), fill=INK, anchor="mt")
    d.text((W / 2, 330), c["entry"], font=font(46), fill="#555555", anchor="mt")
    d.rectangle((W / 2 - 160, 420, W / 2 + 160, 428), fill=AMBER)
    d.text((W / 2, 470), c["page"], font=fit_font(d, c["page"], 1760, 70), fill=INK, anchor="mt")
    d.text((W / 2, 570), c["repo"], font=fit_font(d, c["repo"], 1760, 70), fill=INK, anchor="mt")
    d.text((W / 2, 680), c["code"], font=fit_font(d, c["code"], 1800, 46, mono=True), fill=AMBER_INK, anchor="mt")
    d.text((W / 2, 752), c["run"], font=fit_font(d, c["run"], 1800, 46, mono=True), fill=INK, anchor="mt")
    d.text((W / 2, 826), c["fixed"], font=fit_font(d, c["fixed"], 1800, 40, mono=True), fill="#444444", anchor="mt")
    d.text((W / 2, 900), c["data"], font=fit_font(d, c["data"], 1760, 40), fill="#444444", anchor="mt")
    d.text((W / 2, 956), c["libs"], font=fit_font(d, c["libs"], 1760, 40), fill="#444444", anchor="mt")
    return img


def overlays(lines, rows) -> dict[str, tuple[tuple[int, int, int, int], object]]:
    """Every overlay but the lane (drawn by the page), as (its box in the frame, its pixels):
    what the cut composes and what the check expects to read back."""
    a, b = rows5_images(rows)
    r3, r5 = row_card(rows[2]), row_card(rows[4])
    fx = fixed_card(lines)
    sh = shares_card(lines)

    def box(xy, img):
        return (xy[0], xy[1], xy[0] + img.width, xy[1] + img.height)

    return {"fixed": ((0, 0, fx.width, fx.height), fx),
            "count": ((0, 0, W, H), count_card(lines)),
            "row1": (box((0, ROWS5_Y[0]), a), a),
            "row2": (box((0, ROWS5_Y[1]), b), b),
            "row3": (box(ROWS6_XY[0], r3), r3),
            "row5": (box(ROWS6_XY[1], r5), r5),
            "shares": (SHARES_BOX, sh),
            "band": ((0, H - BAND_H, W, H), band_card(lines)),
            "close": ((0, 0, W, H), closing_card())}


#: The figure rows each overlay shows (figure 1's order, from 0).
ROW_OF = {"row1": 0, "row2": 1, "row3": 2, "row5": 4}


def paste(img, over, box, a: float):
    from PIL import Image

    if a <= 0:
        return img
    img = img.copy()
    if a >= 1:
        img.paste(over, box[:2])
    else:
        img.paste(Image.blend(img.crop(box), over, a), box[:2])
    return img


# ---------------------------------------------------------------- the frame plan


@dataclass
class Hook:
    """The page's hook as read off it: T, the hold and the rise (s), the two slow windows'
    centres (the help, the kick-out; clip s), the help frame (clip s) and the wall seconds at which
    the page's clock reaches it and T; `time(w)` is the page's own hookTime."""

    T: float
    hold: float
    flight: float
    centres: tuple[float, float]
    t_help: float
    w_help: float
    w_end: float
    time: object


def slow_centres(ws: np.ndarray, ts: np.ndarray) -> tuple[float, ...]:
    """The clip times where a broadcast run is slowest, from samples of its clock: the slowest
    point of each stretch where clip seconds per wall second fall below the middle of their range."""
    speed = np.gradient(ts, ws)
    slow = np.where(speed < (speed.min() + speed.max()) / 2)[0]
    if not len(slow):
        return ()
    groups = np.split(slow, np.where(np.diff(slow) > 1)[0] + 1)
    return tuple(float(ts[g[np.argmin(speed[g])]]) for g in groups)


def help_centre(hj: dict) -> float:
    """The JSON's rule for the help window's centre (the page's clockOf): the first frame at which
    the helper has covered half his path to the help frame."""
    h, n = hj["roles"]["helper"], hj["help_index"]
    path = np.array([f[h] for f in hj["xy"][: n + 1]], float)
    cum = np.concatenate([[0.0], np.cumsum(np.hypot(*np.diff(path, axis=0).T))])
    return int(np.argmax(cum >= cum[-1] / 2)) / FPS


def plan_frames(scenes: list[Scene], hook: Hook, cues: dict[str, tuple[int, int]]) -> dict[int, list[dict]]:
    """One spec per frame of each page scene: what to do on the page (seek t, a flight to p, plan
    at t), the title band's and the lane's opacity, and the view the page must report."""
    by = {s.n: s for s in scenes}

    def spec(**kw) -> dict:
        s = {"act": "seek", "t": 0.0, "p": None, "top": 0.0, "lane": 0.0, "panel": 1.0, "expect": "broadcast"}
        s.update(kw)
        return s

    out: dict[int, list[dict]] = {}
    # 1-2: the hook from the drive's start to the help frame, the page's own clock (slow at the
    # help) stretched over the two scenes; the title band up in 1, leaving at the start of 2
    n12 = by[1].frames + by[2].frames
    for n, first in ((1, 0), (2, by[1].frames)):
        out[n] = []
        for k in range(by[n].frames):
            g = first + k
            t = hook.t_help if g == n12 - 1 else float(hook.time(hook.w_help * g / (n12 - 1)))
            out[n].append(spec(t=t, top=1.0 if n == 1 else max(0.0, 1 - k / TITLE_FADE_F)))
    # 3: held at the help; the lane on "the easy shot"
    k_lane = cues["lane"][0]
    out[3] = [spec(t=hook.t_help, lane=alpha(k, k_lane)) for k in range(by[3].frames)]
    # 4: on to the release at the page's pace (slow at the kick-out), the lane leaving with the
    # kick-out; the page's hold and rise; plan to the end
    n_play = round((hook.w_end - hook.w_help) * FPS)
    n_hold, n_fl = round(hook.hold * FPS), round(hook.flight * FPS)
    if n_play + n_hold + n_fl > by[4].frames:
        raise ValueError(f"scene 4 needs {n_play + n_hold + n_fl} frames to land, it has {by[4].frames}")
    s4, k_kick = [], None
    for k in range(n_play):
        t = hook.T if k == n_play - 1 else float(hook.time(hook.w_help + (hook.w_end - hook.w_help) * (k + 1) / n_play))
        if k_kick is None and t >= hook.centres[1]:
            k_kick = k
        s4.append(spec(t=t, lane=1.0 if k_kick is None else 1 - alpha(k, k_kick)))
    s4 += [spec(t=hook.T) for _ in range(n_hold)]
    for j in range(n_fl):
        last = j + 1 == n_fl
        s4.append(spec(act="flight", t=hook.T, p=(j + 1) / n_fl, expect="plan" if last else "rising"))
    s4 += [spec(act="plan", t=hook.T, p=1.0, expect="plan") for _ in range(by[4].frames - len(s4))]
    out[4] = s4
    # 6: the plan under the cards, without the drive's panel (the cards would cut it)
    out[6] = [spec(act="plan", t=hook.T, p=1.0, panel=0.0, expect="plan") for _ in range(by[6].frames)]
    return out


# ---------------------------------------------------------------- capture


def interp_xy(hj: dict, t: float, slot: int) -> np.ndarray:
    """The page's posAt for one slot: linear between the two tracking frames around t."""
    xy, end = hj["xy"], len(hj["xy"]) - 1
    f = min(max(t * FPS, 0.0), end)
    i = min(int(math.floor(f + 1e-9)), end)
    j = min(i + 1, end)
    a, b = np.array(xy[i][slot], float), np.array(xy[j][slot], float)
    return a + (b - a) * max(0.0, f - i)


def read_hook(pg, hj: dict) -> Hook:
    """T, the slow windows, the hold and the rise off the page, each checked against the JSON's
    rules (T = the shot frame / fps; the help window at help_centre, the kick-out's at the pass)."""
    T, rate, hold, flight = pg.evaluate("[wind.T, wind.RATE, wind.HOLD_S, wind.FLIGHT_S]")
    if abs(T - hj["shot_index"] / FPS) > 1e-9:
        raise SystemExit(f"the page's T is {T}, the JSON's shot frame gives {hj['shot_index'] / FPS}")
    ws = np.linspace(0, T / rate, 6001)
    ts = np.array(pg.evaluate("(ws) => ws.map(w => wind.hookTime(w))", ws.tolist()))
    centres = slow_centres(ws, ts)
    rule = (help_centre(hj), hj["pass_index"] / FPS)
    if len(centres) != 2 or max(abs(a - b) for a, b in zip(centres, rule, strict=True)) > 0.02:
        raise SystemExit(f"the page slows at {centres} s, the JSON's rules put the help and the kick-out at {rule}")

    def time(w: float) -> float:
        return float(pg.evaluate("(w) => wind.hookTime(w)", w))

    t_help = hj["help_index"] / FPS
    lo, hi = 0.0, T / rate
    for _ in range(50):  # hookTime is monotone
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if time(mid) < t_help else (lo, mid)
    return Hook(T=T, hold=hold, flight=flight, centres=centres, t_help=t_help, w_help=(lo + hi) / 2,
                w_end=T / rate, time=time)


LANE = {"width": 3.0, "head": 4.0, "headw": 2.6}  # feet: the band, its arrowhead's length and half-width


def capture(scenes: list[Scene], frames_dir: Path, out: Path, only: set[int] | None) -> dict[int, int]:
    from drive_wind_page import CHROMIUM_ARGS
    from PIL import Image
    from playwright.sync_api import sync_playwright

    js = json.loads(SCENES_JSON.read_text(encoding="utf-8"))
    hj = js["hook"]
    roles = hj["roles"]
    cells = summary_cells()
    lines = card_lines(cells)
    check_cards(lines, cells, README.read_text(encoding="utf-8"))
    rows, _ = figure_rows()
    ov = overlays(lines, rows)
    cues = cue_frames(scenes)
    by = {s.n: s for s in scenes}
    L = dict(LANE, handler=roles["handler"], hoop=js["hoop_x"])
    counts: dict[int, int] = {}
    log: dict = {"cues": {k: v[1] for k, v in cues.items()}, "keyframes": []}
    with sync_playwright() as p:
        browser = p.chromium.launch(args=CHROMIUM_ARGS)
        ctx = browser.new_context(viewport={"width": W, "height": H}, device_scale_factor=DPR)
        ctx.add_init_script(TAG_JS)
        pg = ctx.new_page()
        errors: list[str] = []
        pg.on("pageerror", lambda e: errors.append(str(e)))
        pg.goto(PAGE.as_uri(), wait_until="load")
        pg.wait_for_function("window.wind && wind.state && document.getElementById('play')", timeout=30000)
        # the page plays its hook on load: stop it, wait out a rise already under way, back to t = 0
        pg.wait_for_function("wind.state().view !== 'rising'", timeout=30000)
        pg.evaluate("wind.pause(); wind.view('broadcast'); wind.seek(0)")
        renderer = pg.evaluate(
            "(() => { const c = document.createElement('canvas').getContext('webgl');"
            " const e = c.getExtension('WEBGL_debug_renderer_info');"
            " return e ? c.getParameter(e.UNMASKED_RENDERER_WEBGL) : 'unknown'; })()")
        if re.search(r"swiftshader|software|llvmpipe", renderer, re.I):
            raise SystemExit(f"software renderer ({renderer}): the video must be filmed on the GPU")
        print(f"renderer: {renderer}; device scale {pg.evaluate('devicePixelRatio')}")
        pg.evaluate(INSTALL_JS)
        hook = read_hook(pg, hj)
        print(f"T {hook.T} s; slow at {hook.centres[0]:.2f} and {hook.centres[1]:.2f} s; help frame "
              f"{hook.t_help:.2f} s at wall {hook.w_help:.3f} of {hook.w_end:.2f} s; hold {hook.hold}, rise {hook.flight}")
        log.update(renderer=renderer, T=hook.T, centres=hook.centres, t_help=hook.t_help,
                   w_help=hook.w_help, w_end=hook.w_end)
        specs = plan_frames(scenes, hook, cues)

        def scene5(k: int):
            k1, k2 = cues["row1"][0], cues["row2"][0]
            count = ov["count"][1]
            if k < k1:
                return count
            img = rows5_layout(lines, rows, alpha(k, k2))
            return Image.blend(count, img, alpha(k, k1)) if k < k1 + FADE_F else img

        def scene6(k: int, plan):
            base = Image.blend(plan, Image.new("RGB", (W, H), PAPER), WASH)
            for name in ("row3", "band", "row5", "shares"):
                base = paste(base, ov[name][1], ov[name][0], alpha(k, cues[name][0]))
            if k >= cues["close"][0]:
                base = Image.blend(base, ov["close"][1], alpha(k, cues["close"][0]))
            return base

        last = None
        prev_eye = None
        for sc in scenes:
            if only and sc.n not in only:
                continue
            g0 = sc.start * FPS
            if sc.n == 5:
                for k in range(sc.frames):
                    img = scene5(k)
                    if k < FADE_F and last is not None:
                        img = Image.blend(last, img, alpha(k, 0))
                    img.save(frames_dir / f"{g0 + k:05d}.png", compress_level=1)
                    last = img
                counts[5] = sc.frames
                continue
            held = None
            for k, s in enumerate(specs[sc.n]):
                key = json.dumps({a: s[a] for a in ("act", "t", "top", "lane", "panel", "p")})
                if held and held[0] == key:
                    page, tags = held[1], held[2]
                else:
                    r = pg.evaluate(FRAME_JS, [s, L])
                    verify_frame(sc, k, s, r, hj, prev_eye)
                    prev_eye = r["eye"][1] if s["expect"] == "rising" else None
                    if sc.n == 3 and s["lane"] >= 1 and "lane" not in log:
                        log["lane"] = {"poly": r["poly"], "label": r["label"]}
                    if k in (0, sc.frames // 2, sc.frames - 1):
                        log["keyframes"].append(f"scene {sc.n} frame {k}: t={r['t']:.3f} view={r['view']} "
                                                f"cam={r['cam']} eye_h={r['eye'][1]:.1f} p={s['p']} lane={r['lane']}")
                    shot = pg.screenshot(type="jpeg", quality=95)
                    page = Image.open(io.BytesIO(shot)).convert("RGB").resize((W, H), Image.LANCZOS)
                    tags = r["tags"]
                    held = (key, page, tags)
                # no page tag cut in half by a card's edge
                on = [n for n in {4: ("fixed",), 6: ("row3", "band", "row5", "shares", "close")}.get(sc.n, ())
                      if alpha(k, cues[n][0]) > 0]
                cut = tag_cut(tags, [ov[n][0] for n in on])
                if cut:
                    raise SystemExit(f"scene {sc.n} frame {k}: a card ({', '.join(on)}) cuts the tag at {cut}")
                img = page
                if sc.n == 4:
                    img = paste(img, ov["fixed"][1], ov["fixed"][0], alpha(k, cues["fixed"][0]))
                if sc.n == 6:
                    img = scene6(k, page)
                    if k < FADE_F:
                        prev = last if last is not None else scene5(by[5].frames - 1)
                        img = Image.blend(prev, img, alpha(k, 0))
                img.save(frames_dir / f"{g0 + k:05d}.png", compress_level=1)
                last = img
            counts[sc.n] = sc.frames
        if errors:
            raise SystemExit("page errors while filming: " + "; ".join(errors[:2]))
        browser.close()
    print("\n".join(log["keyframes"]))
    if not only:
        (out / LOG_NAME).write_text(json.dumps(log, indent=1), encoding="utf-8")
    return counts


def boxes_meet(a, b) -> bool:
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


def tag_cut(tags, cards) -> list | None:
    """The first page tag a card's edge cuts: some of the tag under the cards and some not
    (sampled on a 5 x 5 grid of its box). None when every tag is wholly covered or wholly clear."""
    for t in tags:
        pts = [(t[0] + (t[2] - t[0]) * i / 4, t[1] + (t[3] - t[1]) * j / 4) for i in range(5) for j in range(5)]
        under = [any(c[0] <= x <= c[2] and c[1] <= y <= c[3] for c in cards) for x, y in pts]
        if any(under) and not all(under):
            return t
    return None


def verify_frame(sc: Scene, k: int, s: dict, r: dict, hj: dict, prev_eye) -> None:
    """The state machine, the drawing and the overlays, asserted per frame from what the page
    itself reported."""
    where = f"scene {sc.n} frame {k}"
    roles = hj["roles"]
    if r["scene"] != 0:
        raise SystemExit(f"{where}: page scene {r['scene']}, want 0 (the hook)")
    if r["view"] != s["expect"]:
        raise SystemExit(f"{where}: view {r['view']}, want {s['expect']}")
    if abs(r["t"] - s["t"]) > 1e-6:
        raise SystemExit(f"{where}: t {r['t']}, want {s['t']}")
    if (r["cam"] == "orthographic") != (s["expect"] == "plan"):
        raise SystemExit(f"{where}: camera {r['cam']} in view {s['expect']}")
    if any(abs(r[k] - s[k]) > 1e-6 for k in ("top", "lane", "panel")):
        raise SystemExit(f"{where}: title, lane and panel at {r['top']}, {r['lane']}, {r['panel']}, "
                         f"want {s['top']}, {s['lane']}, {s['panel']}")
    # the page draws the JSON: the ball handler and the helper where the tracking puts them
    for role in ("handler", "helper"):
        want = interp_xy(hj, r["t"], roles[role])
        if math.hypot(*(np.array(r["players"][roles[role]]) - want)) > 0.01:
            raise SystemExit(f"{where}: {role} at {r['players'][roles[role]]}, the JSON has {want.tolist()}")
    if abs(s["t"] - hj["shot_index"] / FPS) < 1e-9:
        rel = np.array(hj["xy"][hj["shot_index"]][roles["handler"]], float)
        if math.hypot(*(np.array(r["players"][roles["handler"]]) - rel)) > 1e-6:
            raise SystemExit(f"{where}: at T the handler is not at the shot frame's position")
    if s["expect"] == "rising" and prev_eye is not None and r["eye"][1] < prev_eye - 1e-6:
        raise SystemExit(f"{where}: the camera went down during the rise")
    tags = r["tags"]
    if s["expect"] != "rising":
        for i, a in enumerate(tags):
            if a[0] < -1 or a[1] < -1 or a[2] > W + 1 or a[3] > H + 1:
                raise SystemExit(f"{where}: a tag at {a} leaves the frame")
            for b in tags[i + 1:]:
                if boxes_meet(a, b):
                    raise SystemExit(f"{where}: tags {a} and {b} overlap")
    if s["lane"] > 0:
        # the lane starts at the handler's feet as the camera's matrices project them, stays in the
        # frame, and its label meets no tag
        poly, lab = r["poly"], r["label"]
        start = ((poly[0][0] + poly[-1][0]) / 2, (poly[0][1] + poly[-1][1]) / 2)
        if math.hypot(start[0] - r["handler_px"][0], start[1] - r["handler_px"][1]) > 0.5:
            raise SystemExit(f"{where}: the lane starts at {start}, the handler's feet are at {r['handler_px']}")
        for x, y in poly + [(lab[0], lab[1]), (lab[2], lab[3])]:
            if not (0 <= x <= W and 0 <= y <= H):
                raise SystemExit(f"{where}: the lane or its label at ({x:.0f}, {y:.0f}) leaves the frame")
        for b in tags:
            if boxes_meet(lab, b):
                raise SystemExit(f"{where}: the lane's label {lab} meets a tag {b}")


# ---------------------------------------------------------------- ffmpeg


def probe(mp4: Path, entry: str, *extra: str) -> str:
    out = subprocess.run(["ffprobe", "-v", "error", *extra, "-show_entries", entry,
                          "-of", "default=nw=1:nk=1", str(mp4)], capture_output=True, text=True)
    return out.stdout.strip()


def assemble(frames_dir: Path, mp4: Path, total_frames: int) -> None:
    cmd = ["ffmpeg", "-y", "-framerate", str(FPS), "-i", str(frames_dir / "%05d.png"),
           "-vf", "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p",
           "-c:v", "libx264", "-profile:v", "high", "-preset", "slow", "-crf", "17", "-g", "50",
           "-x264-params", "colorprim=bt709:transfer=bt709:colormatrix=bt709",
           "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-an",
           "-movflags", "+faststart", str(mp4)]
    done = subprocess.run(cmd, capture_output=True, text=True)
    if done.returncode != 0:
        raise SystemExit(done.stderr[-800:])
    dur = float(probe(mp4, "format=duration"))
    nb = int(probe(mp4, "stream=nb_read_frames", "-count_frames", "-select_streams", "v:0"))
    size = probe(mp4, "stream=width,height", "-select_streams", "v:0").replace("\n", "x")
    print(f"wrote {mp4} ({mp4.stat().st_size / 1e6:.1f} MB): ffprobe {dur:.3f} s, {nb} frames, {size}")
    if not TOTAL_MIN <= dur <= TOTAL_MAX or nb != total_frames:
        raise SystemExit(f"length {dur:.3f} s / {nb} frames, want {TOTAL_MIN} to {TOTAL_MAX} s / {total_frames}")


# ---------------------------------------------------------------- the built video, read back

#: A card is present where the luma of its box differs from its own pixels by less than ON_MAX on
#: every 15 px patch, and absent where some patch differs by more than OFF_MIN: one glyph changed
#: is a patch past OFF_MIN. First build (2026-11-03): present at most 5, absent at least 178.
ON_MAX, OFF_MIN = 30.0, 60.0
LANE_MIN, CALM_MAX = 12.0, 12.0  # the lane: mean luma it adds inside itself; codec noise elsewhere


def extract(mp4: Path, frames: list[int]) -> dict[int, object]:
    """Decoded frames of the MP4 by index, in one pass."""
    import tempfile

    from PIL import Image

    want = sorted(set(frames))
    with tempfile.TemporaryDirectory() as tmp:
        sel = "+".join(f"eq(n\\,{n})" for n in want)
        done = subprocess.run(["ffmpeg", "-v", "error", "-i", str(mp4), "-vf",
                               f"select={sel},scale=in_color_matrix=bt709:in_range=tv,format=rgb24",
                               "-fps_mode", "passthrough", str(Path(tmp) / "%04d.png")],
                              capture_output=True, text=True)
        if done.returncode != 0:
            raise SystemExit(done.stderr[-800:])
        files = sorted(Path(tmp).glob("*.png"))
        if len(files) != len(want):
            raise SystemExit(f"ffmpeg gave {len(files)} frames for {len(want)} asked")
        return {n: Image.open(f).convert("RGB") for n, f in zip(want, files, strict=True)}


def patch_diff(frame, box, want) -> tuple[float, float]:
    """Mean and worst 15 px patch of the luma difference between a frame's box and `want`."""
    from PIL import ImageChops, ImageFilter, ImageStat

    d = ImageChops.difference(frame.crop(box).convert("L"), want.convert("L"))
    return ImageStat.Stat(d).mean[0], float(d.filter(ImageFilter.BoxBlur(7)).getextrema()[1])


def lane_read(on, off, poly, label) -> dict[str, float]:
    """What the lane adds between the frame before its cue and the frame after (scene 3 is held,
    so nothing else moves): mean luma added inside the band and the label, and the codec's noise
    elsewhere (99.9th percentile of the change)."""
    from PIL import Image, ImageDraw

    a = np.asarray(on.convert("L"), float) - np.asarray(off.convert("L"), float)
    band = Image.new("L", (W, H), 0)
    ImageDraw.Draw(band).polygon([tuple(p) for p in poly], fill=255)
    inside = np.asarray(band) > 0
    lab = np.zeros((H, W), bool)
    x0, y0, x1, y1 = (int(round(v)) for v in label)
    lab[max(0, y0): y1, max(0, x0): x1] = True
    near = np.zeros((H, W), bool)
    xs, ys = [p[0] for p in poly] + [x0, x1], [p[1] for p in poly] + [y0, y1]
    near[max(0, int(min(ys)) - 24): int(max(ys)) + 24, max(0, int(min(xs)) - 24): int(max(xs)) + 24] = True
    return {"band": float(a[inside].mean()), "label": float(np.abs(a[lab]).mean()),
            "calm": float(np.percentile(np.abs(a[~near]), 99.9))}


def check_film(scenes: list[Scene], out: Path, sheet: Path | None = None) -> list[tuple[bool, str]]:
    """Every overlay read back off the built MP4 at its cue: present CHECK_ON frames after the
    frame it comes in on, absent on the frame before; each figure row's dot and interval read off
    the frame against the summary. One row a check; optionally a contact sheet of the frames read."""
    log = json.loads((out / LOG_NAME).read_text(encoding="utf-8"))
    cues = cue_frames(scenes)
    cells = summary_cells()
    lines = card_lines(cells)
    check_cards(lines, cells, README.read_text(encoding="utf-8"))
    rows, chain = figure_rows()
    ov = overlays(lines, rows)
    frames = extract(out / MP4_NAME, [n for _, g in cues.values() for n in (g - 1, g + CHECK_ON)])
    res: list[tuple[bool, str]] = []
    for name, (_, g) in cues.items():
        on, off = frames[g + CHECK_ON], frames[g - 1]
        at = f"{name} ({VOICE[name][1]!r}) at {g / FPS:.2f} s"
        if name == "lane":
            got_on = lane_read(on, off, log["lane"]["poly"], log["lane"]["label"])
            ok = got_on["band"] > LANE_MIN and got_on["label"] > LANE_MIN and got_on["calm"] < CALM_MAX
            res.append((ok, f"{at}: adds {got_on['band']:.1f} in the band, {got_on['label']:.1f} at the label, "
                            f"noise elsewhere {got_on['calm']:.1f}"))
            continue
        box, want = ov[name]
        m_on, p_on = patch_diff(on, box, want)
        m_off, p_off = patch_diff(off, box, want)
        res.append((p_on < ON_MAX, f"{at}: present {g + CHECK_ON}, worst patch {p_on:.1f} (mean {m_on:.1f})"))
        res.append((p_off > OFF_MIN, f"{at}: absent {g - 1}, worst patch {p_off:.1f} (mean {m_off:.1f})"))
        if name in ROW_OF:
            row = chain[ROW_OF[name]]
            inner = (box[0] + 2, box[1] + 2, box[2] - 2, box[3] - 2) if name in ("row3", "row5") else box
            try:
                got = check_row(on.crop(inner), row)
                res.append((True, f"{at}: {row['link']} read {got['diff']:+.3f} ({got['low']:+.3f} to "
                                  f"{got['high']:+.3f}), summary {row['diff']:+.3f} ({row['low']:+.3f} to {row['high']:+.3f})"))
            except ValueError as e:
                res.append((False, f"{at}: {e}"))
    if sheet is not None:
        contact_sheet([(g, frames[g + CHECK_ON], VOICE[n][1]) for n, (_, g) in cues.items()], sheet)
    return res


def contact_sheet(items: list[tuple[int, object, str]], path: Path) -> None:
    """One frame a cue, labelled with the cue's time and its words."""
    from PIL import Image, ImageDraw

    tw, th, lab, cols = 640, 360, 56, 4
    rows_n = math.ceil(len(items) / cols)
    sheet = Image.new("RGB", (cols * tw, rows_n * (th + lab)), "white")
    d = ImageDraw.Draw(sheet)
    for i, (g, img, words) in enumerate(items):
        x, y = (i % cols) * tw, (i // cols) * (th + lab)
        sheet.paste(img.resize((tw, th), Image.LANCZOS), (x, y))
        d.text((x + 10, y + th + lab / 2), f"{g / FPS:.2f} s  “{words}”", font=font(26), fill=INK, anchor="lm")
    sheet.save(path, quality=88)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", type=Path, default=ROOT / "reports" / "video")
    ap.add_argument("--scenes", default="", help="comma list: film only these scenes, no MP4")
    ap.add_argument("--keep-frames", action="store_true")
    ap.add_argument("--check", action="store_true", help="read the overlays back off the built MP4")
    args = ap.parse_args()
    scenes = parse_script(SCRIPT.read_text(encoding="utf-8"))
    check_against_readme(scenes, README.read_text(encoding="utf-8"))
    if args.check:
        res = check_film(scenes, args.out, args.out / SHEET_NAME)
        for ok, line in res:
            print(f"{'PASS' if ok else 'FAIL'}  {line}")
        print(f"{sum(ok for ok, _ in res)}/{len(res)} passed; contact sheet {args.out / SHEET_NAME}")
        return 0 if all(ok for ok, _ in res) else 1
    if subprocess.run(["git", "cat-file", "-e", f"{COMMIT}^{{commit}}"], cwd=ROOT).returncode != 0:
        raise SystemExit(f"{COMMIT} is not a commit of this repository")
    only = {int(x) for x in args.scenes.split(",") if x} or None
    frames_dir = args.out / "wind_frames"
    shutil.rmtree(frames_dir, ignore_errors=True)
    frames_dir.mkdir(parents=True)
    for sc in scenes:
        print(f"scene {sc.n}: {sc.start}-{sc.end} s, {sc.frames} frames, {sc.name}")
    for name, (k, g) in cue_frames(scenes).items():
        print(f"cue {name}: {VOICE[name][1]!r}, frame {g} ({g / FPS:.2f} s), scene {VOICE[name][0]} + {k / FPS:.2f} s")
    counts = capture(scenes, frames_dir, args.out, only)
    print("frames per scene:", counts)
    if only:
        return 0
    total = sum(s.frames for s in scenes)
    written = len(list(frames_dir.glob("*.png")))
    if written != total or counts != {s.n: s.frames for s in scenes}:
        raise SystemExit(f"{written} frames written, {total} planned")
    assemble(frames_dir, args.out / MP4_NAME, total)
    if not args.keep_frames:
        shutil.rmtree(frames_dir)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
