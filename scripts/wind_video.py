"""D2: the one-minute silent video of "What does a help take away?", captured from the built page.

Usage (needs the `page` and `figures` extras and the Playwright Chromium)::

    uv run --extra page --extra figures python scripts/wind_video.py [--out DIR] [--scenes 3,4]
                                                                   [--frame-stats]

The six scenes and their windows are read from the `[m:ss-m:ss]` headers of
`tasks/video_script_wind.md`, so the script and the cut cannot drift apart; together they must
last 60 s or less. Scenes 1-4 and 6 are the page itself (viewport 1920x1080, device scale 2, the
machine's GPU), driven from the console frame by frame (`wind.seek`, `wind.flight`,
`wind.view`, never wall-clock playback), one screenshot per frame at 25 fps. For the phone, the
video is framed and not only filmed: in scenes 1-4 each frame is cropped to the tightest 16:9
window that holds the seven story players (handler, his defender, helper, man left, the three
others; feet to head; `--all-ten` adds the off-ball attackers, which pins the zoom at 1.00x because
they stand at the frame edge), their tags, the ring and, while it shows, the
title card, plus a margin, smoothed in time and never zoomed past 2x; the tags are set larger
by CSS injected before the page loads (so the page's own placement sees the larger boxes).
Scene 5 is figure 2, from the PNG the README carries and not redrawn, as two held crops cut on
the line (court panel, then the interval panel), under a caption whose numbers are checked
against their CSV. Everything the video adds is CSS and DOM at capture time; neither the page
nor the template is touched. The MP4 is silent, H.264, and its length is read back with
ffprobe.
"""

from __future__ import annotations

import argparse
import io
import json
import math
import re
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
REPORTS = ROOT / "reports"
PAGE = REPORTS / "nobody_helps_the_helper.html"
SCRIPT = ROOT / "tasks" / "video_script_wind.md"
FIGURE_2 = REPORTS / "figures" / "wind_figure_2_who_covers.png"
SUMMARY = REPORTS / "help_kinds_summary.csv"
FPS = 25
W, H = 1920, 1080
DPR = 2
TOTAL_MIN, TOTAL_MAX = 59.0, 60.0  # a minute: not a second over
T_END = 1.52  # the measure's frame, 38 / 25 s: the page's T, asserted when the page is up
ZOOM_MAX, MARGIN, SIGMA = 2.0, 40.0, 12  # the crop: 2x at most, px of margin, frames of smoothing

# Larger tags (1.5x the previous build), set before the page's own script measures them.
TAG_JS = """
(() => {
  const s = document.createElement('style');
  s.textContent = '.tag{font-size:36px !important;padding:3px 9px !important}'
    + '.tag.other{font-size:39px !important}';
  const add = () => (document.head || document.documentElement).appendChild(s);
  if (document.documentElement) add();
  else new MutationObserver((m, o) => { if (document.documentElement) { o.disconnect(); add(); } })
    .observe(document, {childList: true});
})();
"""

# What the capture adds to the page, only while it films: no controls, no live caption line, the
# page's own measure block hidden (the bars and the result are drawn large by the video itself),
# the title card faded by script, an SVG layer for the ring and the helper-to-man-left line.
VIDEO_CSS = """
html, body { overflow: hidden !important; }
#controls { display: none !important; }
#stage-caption { visibility: hidden !important; }
#measure { visibility: hidden !important; }
#vring { position: fixed; left: 0; top: 0; width: 1920px; height: 1080px;
  pointer-events: none; z-index: 40; }
"""

INSTALL_JS = """
([css]) => {
  const st = document.createElement('style'); st.textContent = css; document.head.appendChild(st);
  const ns = 'http://www.w3.org/2000/svg';
  const svg = document.createElementNS(ns, 'svg');
  svg.id = 'vring'; svg.setAttribute('viewBox', '0 0 1920 1080');
  const mk = (id, w, c, o) => {
    const p = document.createElementNS(ns, 'path');
    p.id = id; p.setAttribute('fill', 'none'); p.setAttribute('stroke', c);
    p.setAttribute('stroke-width', w); p.setAttribute('stroke-opacity', o);
    p.setAttribute('stroke-linejoin', 'round'); p.setAttribute('stroke-linecap', 'round');
    svg.appendChild(p);
  };
  mk('vring-back', 13, '#000', 0.55); mk('vring-front', 6, '#fff', 1);
  mk('vline-back', 16, '#000', 0.6); mk('vline-front', 8, '#f0a33c', 1);
  mk('vlead-back', 9, '#000', 0.6); mk('vlead-front', 4, '#fff', 1);
  const t = document.createElementNS(ns, 'text');
  t.id = 'vline-label'; t.setAttribute('font-size', '46'); t.setAttribute('font-weight', '800');
  t.setAttribute('font-family', 'Segoe UI, Arial, sans-serif'); t.setAttribute('text-anchor', 'middle');
  t.setAttribute('fill', '#fff'); t.setAttribute('stroke', '#1a1a1a'); t.setAttribute('stroke-width', '9');
  t.setAttribute('paint-order', 'stroke'); t.setAttribute('stroke-linejoin', 'round');
  svg.appendChild(t);
  document.body.appendChild(svg);
  return true;
}
"""

# One evaluate per frame: act on the page, lay the overlays out, wait two animation frames,
# then read everything the checks and the framing need, so nothing can move between the action
# and the reading. The ten players are projected at the feet and at head height (6.5 ft).
FRAME_JS = """
async ([S, left, radius, helper]) => {
  const w = window.wind, g = (i) => document.getElementById(i);
  if (S.act === 'seek') {
    if (w.state().view === 'rising') w.flight(0);
    if (w.state().view !== 'broadcast') w.view('broadcast');
    w.seek(S.t);
  }
  else if (S.act === 'drift') { w.flight(0); w.seek(S.t); w.flight(S.p); }
  else if (S.act === 'flight') { w.flight(S.p); }
  else if (S.act === 'plan') { if (w.state().view !== 'plan') w.flight(1); w.seek(S.t); }
  g('top').style.opacity = String(S.top);
  await new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)));
  const st = w.state(), cam = w.camera();
  const [x, y] = st.positions.players[left];
  const pr = w.project(x, y, 0);
  const R = radius * (1 + 0.1 * Math.sin(2 * Math.PI * S.clock));
  let d = '', rb = [1e9, 1e9, -1e9, -1e9];
  for (let i = 0; i < 72; i++) {
    const a = 2 * Math.PI * i / 72, q = w.project(x + R * Math.cos(a), y + R * Math.sin(a), 0);
    d += (i ? 'L' : 'M') + q[0].toFixed(1) + ' ' + q[1].toFixed(1);
    rb = [Math.min(rb[0], q[0]), Math.min(rb[1], q[1]), Math.max(rb[2], q[0]), Math.max(rb[3], q[1])];
  }
  for (const k of ['back', 'front']) {
    g('vring-' + k).setAttribute('d', d + 'Z');
    g('vring-' + k).style.opacity = String(S.ring);
  }
  // the helper-to-man-left line on the floor, with its length in feet read off the page's own state
  const hp = st.positions.players[helper], dist = Math.hypot(hp[0] - x, hp[1] - y);
  const ph = w.project(hp[0], hp[1], 0), dline = 'M' + ph[0].toFixed(1) + ' ' + ph[1].toFixed(1)
    + 'L' + pr[0].toFixed(1) + ' ' + pr[1].toFixed(1);
  for (const k of ['back', 'front']) {
    g('vline-' + k).setAttribute('d', dline);
    g('vline-' + k).style.opacity = String(S.line);
  }
  const lab = g('vline-label');
  lab.textContent = dist.toFixed(1) + ' ft';
  // the label sits below and to the right of the pair, in the clear court, on a leader from the
  // line's middle: the tags are above the players and the hoop is below them, so neither is touched
  const mx = (ph[0] + pr[0]) / 2, my = (ph[1] + pr[1]) / 2;
  const lx = mx + 160, ly = Math.max(ph[1], pr[1]) + 170;
  lab.setAttribute('x', lx.toFixed(1));
  lab.setAttribute('y', ly.toFixed(1));
  for (const k of ['back', 'front']) {
    g('vlead-' + k).setAttribute('d', 'M' + mx.toFixed(1) + ' ' + my.toFixed(1)
      + 'L' + (lx - 72).toFixed(1) + ' ' + (ly - 18).toFixed(1));
    g('vlead-' + k).style.opacity = String(S.line);
  }
  lab.style.opacity = String(S.line);
  const bar = (id) => { const e = g(id); return e ? Number(e.getAttribute('data-value')) : null; };
  const bars = [1, 2, 3].map(i => [bar('bar-toward-' + i), bar('bar-placebo-' + i)]);
  const m = (a, v) => [0,1,2,3].map(r => a[r]*v[0] + a[4+r]*v[1] + a[8+r]*v[2] + a[12+r]*v[3]);
  const q = m(cam.projection, m(cam.view, m(cam.world, [x, y, 0, 1])));
  const indep = [(q[0]/q[3]*0.5 + 0.5) * cam.width, (1 - (q[1]/q[3]*0.5 + 0.5)) * cam.height];
  const box = (e) => { const b = e.getBoundingClientRect(); return [b.x, b.y, b.x + b.width, b.y + b.height]; };
  const tg = document.querySelector('#tags .left'), tr = tg ? tg.getBoundingClientRect() : null;
  const tags = Array.from(document.querySelectorAll('#tags .tag')).map(box).filter(b => b[2] > b[0]);
  const pts = st.positions.players.flatMap(p => [w.project(p[0], p[1], 0), w.project(p[0], p[1], 6.5)]);
  const V = cam.view, eye = [0,1,2].map(i => -(V[4*i]*V[12] + V[4*i+1]*V[13] + V[4*i+2]*V[14]));
  return {scene: st.scene, t: st.t, view: st.view, phase: st.phase, cam: cam.type, eye: eye,
          man: [x, y], proj: pr, indep: indep, tag: tr ? [tr.x + tr.width / 2, tr.y, tr.width] : null,
          pts: pts, tags: tags, ringbox: rb, card: box(g('top')), ring: [d.length, S.ring],
          dist: dist, lineop: parseFloat(g('vline-front').style.opacity), line: [ph, pr], label: lab.textContent, bars: bars};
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


# ---------------------------------------------------------------- numbers typed on a slide


def caption_cells() -> dict[str, float]:
    """The values a caption may quote, each read from help_kinds_summary.csv: since the review
    of 2026-10-31 the committed near help's own 1.5 s mean (the claim), not its contrast."""
    df = pd.read_csv(SUMMARY)
    c = df[(df.measure == "paired_diff") & (df.kind == "near_committed")
           & (df.variant == "primary") & np.isclose(df.horizon, 1.52)]
    if len(c) != 1:
        raise ValueError("help_kinds_summary.csv: no single near_committed primary row at 1.52 s")
    r = c.iloc[0]
    n_all = df[(df.measure == "count") & (df.kind == "drives") & (df.variant == "resolved")]
    one = df[(df.measure == "scale") & (df.kind == "near_committed") & (df.variant == "one_rotates")
             & np.isclose(df.horizon, 1.52)]
    if len(one) != 1:
        raise ValueError("help_kinds_summary.csv: no single one_rotates scale row at 1.52 s")
    long = df[(df.measure == "count") & (df.kind == "flag") & (df.variant == "long")]
    return {"flagged drives": float(r.n), "resolved drives": float(n_all.n.iloc[0]),
            "long help": float(long.n.iloc[0]),
            "mean": float(r["mean"]), "ci low": float(r.ci_low), "ci high": float(r.ci_high),
            "one rotation": float(one.iloc[0]["mean"]), "horizon": float(r.horizon)}


NUMBER = re.compile(r"-?\d+(?:\.\d+)?")


def check_slide_numbers(text: str, cells: dict[str, float]) -> list[str]:
    """Every number typed on a slide must equal one of the CSV cells at the precision it is
    printed with. Returns the numbers found; raises ValueError naming the first that is not."""
    found = NUMBER.findall(text)
    for tok in found:
        dec = len(tok.split(".")[1]) if "." in tok else 0
        if not any(round(v, dec) == float(tok) for v in cells.values()):
            raise ValueError(f"the slide types {tok}, which no cell of {SUMMARY.name} gives")
    return found


README = ROOT / "README.md"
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


def caption_text() -> str:
    c = caption_cells()
    text = (f"{c['flagged drives']:.0f} of {c['resolved drives']:.0f} drives have a near help"
            f"      {c['mean']:.2f} ft (CI {c['ci low']:+.2f} to {c['ci high']:+.2f})")
    check_slide_numbers(text, c)
    return text


# ---------------------------------------------------------------- the voice's cuts

#: Seconds into each scene at which something comes in, read off the guide voice's word boundaries
#: (edge-tts, en-GB-RyanNeural), each 0.2 s before the word, since another voice will be slower or
#: faster and an early cut is the safer. v13: scene 4 (the bars from "each defender's move", 1.27 s,
#: as the voice defines what they show), scene 5 ("the three move" 3.92 s; "One rotation" 8.18 s;
#: "the data rule out" 12.95 s). v14, scene 6 (the man left's clearance from "the man left", 2.89 s;
#: the closing card from "The measure runs", 10.31 s). v15, scene 6, ESTIMATED at 2.6 words per
#: second (no voice read yet). v16, scene 6, MEASURED on the guide voice (edge-tts, en-GB-RyanNeural):
#: the second card from "Not the value", 7.12 s (it still draws v14's man-left card, which step (4)
#: of 20.p turns into the value link), the closing card from "Run it", 12.78 s, so the repo and
#: the check are on screen as the voice says "Run it".
#: The scene 4 and 5 cuts are v14's: the v15 lines no longer say their words (step (4) of 20.p).
BARS_IN = 1.07
INTERVAL_AT, ROTATION_AT, BOUND_AT = 3.72, 7.98, 12.75
CLEAR_AT, CARD_AT = 7.12, 12.78
FADE = 0.3  # seconds a label or the bars take to come in
DISSOLVE = 6  # frames of dissolve between the count card and the interval panel
DRIFT = 0.10  # scene 1: how far along the page's own rise (0 to 1) the camera drifts in 6 s

INK, AMBER, AMBER_INK, GREY_TXT, PAPER = "#1f1f1f", "#f0a33c", "#a85a00", "#8a8a8a", "#f7f5f0"


def font(size: int):
    import matplotlib
    from PIL import ImageFont

    return ImageFont.truetype(str(Path(matplotlib.get_data_path()) / "fonts/ttf/DejaVuSans-Bold.ttf"), size)


def fit_font(draw, text: str, max_w: int, start: int):
    size = start
    while size > 20 and draw.textlength(text, font=font(size)) > max_w:
        size -= 2
    return font(size)


def minus(text: str) -> str:
    """Typeset a hyphen-minus as a true minus once the number has been checked."""
    return text.replace("-", "−")


def ease(sec: float, t0: float, fade: float = FADE) -> float:
    return float(min(1.0, max(0.0, (sec - t0) / fade)))


# ---------------------------------------------------------------- scene 4: the bars, large

PANEL = (1350, 24, 1890)  # x0, y0, x1 of the bars card, top right, clear of the hoop and the tags
RESULT_PANEL = (1050, 24, 1890)  # the scene 6 number card, wide enough for README line 11 at 34 px
BAR_SCALE = 14  # px per foot, zero at x0 + 250


def lerp_row(row, t: float) -> float:
    """The page's `lerpRow` at clip time t: linear between the two tracking frames around it."""
    f = min(max(t * FPS, 0.0), len(row) - 1.0)
    i = int(math.floor(f))
    j = min(i + 1, len(row) - 1)
    return row[i] + (row[j] - row[i]) * (f - i)


def bar_values(scene0: dict, t: float) -> list[tuple[float, float]]:
    return [(lerp_row(scene0["to_left"][i], t), lerp_row(scene0["placebo"][i], t)) for i in range(3)]


def bars_overlay(img, vals, alpha: float):
    """Figure 1's bars at clip time t, drawn at phone size over the top right of the frame: per
    other defender, toward the man left (black) and toward the placebo (grey), in feet."""
    from PIL import Image, ImageDraw

    x0, y0, x1 = PANEL
    h = 316
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    d.rectangle((x0, y0, x1, y0 + h), fill=(247, 245, 240, 238), outline=(190, 184, 172, 255), width=2)
    f32, f40 = font(32), font(40)
    for j, (colour, text) in enumerate((("#2b2b2b", "toward the man he left"),
                                        ("#9a9a9a", "toward the other attackers"))):
        yy = y0 + 14 + 40 * j
        d.rectangle((x0 + 20, yy + 6, x0 + 20 + 24, yy + 30), fill=colour)
        d.text((x0 + 56, yy + 18), text, font=f32, fill=INK, anchor="lm")
    zx = x0 + 250
    top = y0 + 104
    for i, (a, b) in enumerate(vals):
        ry = top + i * 66
        d.text((x0 + 24, ry + 32), str(i + 1), font=f40, fill="#a63d8a", anchor="lm")
        for v, dy, colour in ((a, 4, "#2b2b2b"), (b, 32, "#9a9a9a")):
            xv = zx + v * BAR_SCALE
            d.rectangle((min(zx, xv), ry + dy, max(zx, xv), ry + dy + 24), fill=colour)
            lab = minus(f"{v:+.1f}")
            if v >= 0:
                d.text((xv + 8, ry + dy + 12), lab, font=f32, fill=INK, anchor="lm")
            else:
                d.text((xv - 8, ry + dy + 12), lab, font=f32, fill=INK, anchor="rm")
    d.line((zx, top - 6, zx, top + 3 * 66 - 6), fill="#555555", width=2)
    if alpha < 1.0:
        a_ch = layer.getchannel("A").point(lambda v: round(v * alpha))
        layer.putalpha(a_ch)
    return Image.alpha_composite(img.convert("RGBA"), layer).convert("RGB")


# ---------------------------------------------------------------- scene 5: the count, the interval

#: The interval panel's plot and axis in the README's PNG (1440 x 3274): x0, y0, x1, y1.
INTERVAL_BOX = (60, 1840, 900, 2228)
PLOT_SCALE = 2.0
PLOT_TOP = 150
BAND = 90


def figure_geometry(fig, cells: dict[str, float]) -> dict:
    """Where the zero line, the dashed "one rotation" line and the 1.5 s row of figure 2's interval
    panel sit in its pixels, found in the PNG and then checked against the CSV: the black row's
    interval must end where the CSV says (pixel scale from the dashed line, drawn at the
    one-rotation value), or the build stops."""
    a = np.asarray(fig).astype(int)
    y0, y1 = 1780, 2228
    sub = a[y0:y1, :900]

    def near(rgb):
        return np.abs(sub - np.array(rgb)).max(2) <= 12

    zero_cols = np.where(near((0x55,) * 3).sum(0) > 120)[0]
    dash_cols = np.where(near((0x2b,) * 3).sum(0) > 120)[0]
    if not (1 <= len(zero_cols) <= 4 and 1 <= len(dash_cols) <= 4):
        raise ValueError(f"figure 2: zero line {zero_cols}, dashed line {dash_cols}")
    zero, dash = float(zero_cols.mean()), float(dash_cols.mean())
    scale = (dash - zero) / cells["one rotation"]
    ink_rows = near((0x2b,) * 3)[:, 175:800].sum(1) > 60
    idx = np.where(ink_rows)[0]
    groups = np.split(idx, np.where(np.diff(idx) > 3)[0] + 1)
    if len(groups) != 3:
        raise ValueError(f"figure 2: {len(groups)} black rows, want 3 (1.0, 1.5, 2.0 s)")
    row15 = float(groups[1].mean()) + y0
    band = near((0x2b,) * 3)[int(row15 - y0) - 2: int(row15 - y0) + 3, 175:835]
    xs = np.where(band.any(0))[0] + 175
    for got, want, what in ((xs.max(), zero + cells["ci high"] * scale, "CI top"),
                            (xs.min(), zero + cells["ci low"] * scale, "CI bottom")):
        if abs(got - want) > 7:
            raise ValueError(f"figure 2's 1.5 s row ends at x={got} for the {what}, the CSV puts it at {want:.0f}")
    return {"zero": zero, "dash": dash, "scale": scale, "row15": row15}


def count_card(cells: dict[str, float]):
    from PIL import Image, ImageDraw

    n, tot = cells["flagged drives"], cells["resolved drives"]
    lines = [f"{n:.0f}", f"of {tot:.0f} drives", "have a near help"]
    check_slide_numbers(" ".join(lines), cells)
    img = Image.new("RGB", (W, H), "white")
    d = ImageDraw.Draw(img)
    d.text((W / 2, 40), lines[0], font=font(430), fill=INK, anchor="mt")
    d.text((W / 2, 520), lines[1], font=font(120), fill=INK, anchor="mt")
    d.text((W / 2, 668), lines[2], font=font(120), fill=INK, anchor="mt")
    d.text((W / 2, 808), "in ten SkillCorner basketball games", font=font(56), fill="#555555", anchor="mt")
    x0, x1, y = 210, 1710, 900
    d.rectangle((x0, y, x1, y + 70), fill="#d9d9d9")
    d.rectangle((x0, y, x0 + (x1 - x0) * n / tot, y + 70), fill=AMBER)
    return img


def interval_card(sec: float, fig, cells: dict[str, float], geo: dict, caption: str):
    """The interval panel, cropped to plot and axis and enlarged to fill the frame: the 1.5 s row
    marked, then the one-rotation line with its value, then the bound with its value."""
    from PIL import Image, ImageDraw

    x0, y0, x1, y1 = INTERVAL_BOX
    s = PLOT_SCALE
    crop = fig.crop(INTERVAL_BOX).resize((round((x1 - x0) * s), round((y1 - y0) * s)), Image.LANCZOS)
    ox = (W - crop.width) // 2
    canvas = Image.new("RGB", (W, H), "white")
    canvas.paste(crop, (ox, PLOT_TOP))

    def X(v: float) -> float:  # feet -> frame x
        return ox + (geo["zero"] + v * geo["scale"] - x0) * s

    def Y(py: float) -> float:  # figure px -> frame y
        return PLOT_TOP + (py - y0) * s

    d = ImageDraw.Draw(canvas)
    # the figure prints "one rotation" by its dashed line; the card names the line with the value,
    # at the voice, so the figure's own label (figure px) is covered and the name is written once
    d.rectangle((ox + (650 - x0) * s, PLOT_TOP + (2093 - y0) * s, ox + (832 - x0) * s,
                 PLOT_TOP + (2128 - y0) * s), fill="white")
    # figure 2's "minus the placebo", said as README line 11 defines it: the voice never names it
    head = "Three other defenders: toward the man left, minus toward the other off-ball attackers"
    d.text((W / 2, 14), head, font=fit_font(d, head, 1800, 54), fill=INK, anchor="mt")
    f40 = font(40)
    d.ellipse((ox + 40, 92, ox + 64, 116), fill="#2b2b2b")
    d.text((ox + 78, 104), "near help", font=f40, fill=INK, anchor="lm")
    d.ellipse((ox + 330, 92, ox + 354, 116), fill="#9a9a9a")
    d.text((ox + 368, 104), "reference: no near help (the nearest stays home)", font=f40, fill=INK, anchor="lm")
    top, bottom = PLOT_TOP, PLOT_TOP + (y1 - y0) * s - 100  # above the tick labels
    ry = Y(geo["row15"])
    a_band = ease(sec, INTERVAL_AT)
    overlay = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    od = ImageDraw.Draw(overlay)
    od.rectangle((ox, ry - 62, W - ox, ry + 62), fill=(240, 163, 60, round(34 * a_band)))
    a_rot, a_bnd = ease(sec, ROTATION_AT), ease(sec, BOUND_AT)
    if a_rot > 0:
        xd = X(cells["one rotation"])
        od.line((xd, top, xd, bottom), fill=(31, 31, 31, round(255 * a_rot)), width=7)
        fr, fb = font(46), font(104)
        t1, t2 = "one rotation", f"{cells['one rotation']:+.2f} ft"
        check_slide_numbers(t2, cells)
        od.text((xd - 28, top + 14), t1, font=fr, fill=(31, 31, 31, round(255 * a_rot)), anchor="ra")
        od.text((xd - 28, top + 66), t2, font=fb, fill=(31, 31, 31, round(255 * a_rot)), anchor="ra")
    if a_bnd > 0:
        xb = X(cells["ci high"])
        col = (168, 90, 0, round(255 * a_bnd))
        od.line((xb, top, xb, bottom), fill=col, width=7)
        t1, t2 = "the bound", f"{cells['ci high']:+.2f} ft"
        check_slide_numbers(t2, cells)
        yb = (Y(geo["row15"]) + Y(geo["row15"] + 93)) / 2 + 20
        od.line((xb, yb, xb + 190, yb), fill=col, width=5)
        od.text((xb + 210, yb - 62), t1, font=font(46), fill=col, anchor="lt")
        od.text((xb + 210, yb - 12), t2, font=font(104), fill=col, anchor="lt")
    canvas = Image.alpha_composite(canvas.convert("RGBA"), overlay).convert("RGB")
    d = ImageDraw.Draw(canvas)
    view_h = H - BAND
    d.rectangle((0, view_h, W, H), fill="white")
    d.rectangle((0, view_h, W, view_h + 5), fill=AMBER)
    cap = minus(caption)
    f = fit_font(d, cap, 1800, 38)
    d.text((W / 2, view_h + (BAND + 5) / 2), cap, font=f, fill=INK, anchor="mm")
    return canvas


def slide_frame(sec: float, fig, cells: dict[str, float], geo: dict, caption: str):
    """One frame of scene 5: the count card, then (at INTERVAL_AT) the interval panel, a short
    dissolve between them."""
    from PIL import Image

    if sec < INTERVAL_AT:
        return count_card(cells)
    card = interval_card(sec, fig, cells, geo, caption)
    since = sec - INTERVAL_AT
    if since < DISSOLVE / FPS:
        card = Image.blend(count_card(cells), card, min(1.0, (since * FPS + 1) / (DISSOLVE + 1)))
    return card


# ---------------------------------------------------------------- scene 6: the result and the close


def result_overlay(img, cells: dict[str, float], alpha: float):
    """The headline number at phone size, top right, in place of the page's paragraph tile."""
    from PIL import Image, ImageDraw

    x0, y0, x1 = RESULT_PANEL
    t1 = f"{cells['mean']:.2f} ft"
    t2 = f"CI {cells['ci low']:+.2f} to {cells['ci high']:+.2f} ft"
    t3 = f"mean over {cells['flagged drives']:.0f} drives, {cells['horizon']:.1f} s on"
    check_slide_numbers(" ".join((t1, t2, t3)), cells)
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    d.rectangle((x0, y0, x1, y0 + 336), fill=(255, 255, 255, 240), outline=(190, 184, 172, 255), width=2)
    d.text((x0 + 28, y0 + 14), minus(t1), font=font(140), fill=INK, anchor="lt")
    d.text((x0 + 28, y0 + 178), minus(t2), font=font(44), fill=INK, anchor="lt")
    d.text((x0 + 28, y0 + 236), t3, font=font(34), fill="#555555", anchor="lt")
    d.text((x0 + 28, y0 + 282), "Negative means more toward the others.", font=font(34), fill="#555555",
           anchor="lt")  # README line 11, word for word
    if alpha < 1.0:
        layer.putalpha(layer.getchannel("A").point(lambda v: round(v * alpha)))
    return Image.alpha_composite(img.convert("RGBA"), layer).convert("RGB")


CLEARANCE = REPORTS / "man_left_clearance.csv"


def clearance_cells() -> dict[str, float]:
    """The man left's clearance at 1.5 s, committed minus reference (games resampled), from
    man_left_clearance.csv: the numbers README line 25 prints."""
    df = pd.read_csv(CLEARANCE)
    lv = df[(df.quantity == "level") & np.isclose(df.horizon, 1.52)]
    if len(lv) != 1:
        raise ValueError(f"{CLEARANCE.name}: no single level row at 1.52 s")
    r = lv.iloc[0]
    return {"level": float(r["diff"]), "ci low": float(r.ci_low_diff), "ci high": float(r.ci_high_diff),
            "horizon": 1.52}


def clearance_overlay(img, ccells: dict[str, float], alpha: float):
    """v13, under the headline card from "the man left" (v14): README line 25's claim and numbers."""
    from PIL import Image, ImageDraw

    x0, y0, x1 = RESULT_PANEL
    y0 += 352
    t1 = "The man left is no more open"
    t2 = f"his nearest defender is {ccells['level']:+.2f} ft farther"
    t3 = f"than in the reference (CI {ccells['ci low']:+.2f} to {ccells['ci high']:+.2f})"
    check_slide_numbers(" ".join((t2, t3)), ccells)
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    w = x1 - x0 - 56
    d.rectangle((x0, y0, x1, y0 + 176), fill=(255, 255, 255, 240), outline=(190, 184, 172, 255), width=2)
    d.text((x0 + 28, y0 + 14), t1, font=fit_font(d, t1, w, 56), fill=INK, anchor="lt")
    small = min(fit_font(d, t2, w, 34).size, fit_font(d, t3, w, 34).size)
    d.text((x0 + 28, y0 + 84), minus(t2), font=font(small), fill="#555555", anchor="lt")
    d.text((x0 + 28, y0 + 128), minus(t3), font=font(small), fill="#555555", anchor="lt")
    if alpha < 1.0:
        layer.putalpha(layer.getchannel("A").point(lambda v: round(v * alpha)))
    return Image.alpha_composite(img.convert("RGBA"), layer).convert("RGB")


def limit_band(img, cells: dict[str, float]):
    """Scene 6's limit, next to the claim (v10: out of the voice, on screen in README line 5's words since v14)."""
    from PIL import ImageDraw

    text = (f"Long help, when the defender farthest from the ball jumps into the drive's path: "
            f"{cells['long help']:.0f} of {cells['resolved drives']:.0f} drives, too few to tell")
    check_slide_numbers(text, cells)
    img = img.copy()
    d = ImageDraw.Draw(img)
    view_h = H - BAND
    d.rectangle((0, view_h, W, H), fill="white")
    d.rectangle((0, view_h, W, view_h + 5), fill=AMBER)
    d.text((W / 2, view_h + (BAND + 5) / 2), text, font=fit_font(d, text, 1800, 38), fill=INK, anchor="mm")
    return img


CLOSING = {
    "title": "What does a help take away?",
    "entry": "A PySport x SkillCorner Analytics Cup 2.0 entry",
    "page": "javiersr1996.github.io/nobody-helps-the-helper",
    "repo": "github.com/javiersr1996/nobody-helps-the-helper",
    "data": "Data: SkillCorner opendata-basketball (MIT), ten games",
    "libs": "three.js (MIT) and the Quaternius mannequin (CC0), vendored; this repository: MIT",
    # v12, the pitch around the tool: the package's three public functions (`scbasket.__all__`)
    "code": "scbasket: help_table  ->  drive_kinds  ->  rotation_table",
    # v16, the README's "Run it" and its pre-registration (said in the voice without the names)
    "run": "Run it: scripts/check_readme.py recomputes every number    Fixed in git before computing: 63ffcb2",
}


def closing_card():
    import matplotlib
    from PIL import Image, ImageDraw, ImageFont

    img = Image.new("RGB", (W, H), PAPER)
    d = ImageDraw.Draw(img)
    c = CLOSING
    d.text((W / 2, 130), c["title"], font=fit_font(d, c["title"], 1700, 150), fill=INK, anchor="mt")
    d.text((W / 2, 330), c["entry"], font=font(46), fill="#555555", anchor="mt")
    d.rectangle((W / 2 - 160, 420, W / 2 + 160, 428), fill=AMBER)
    d.text((W / 2, 480), c["page"], font=fit_font(d, c["page"], 1760, 70), fill=INK, anchor="mt")
    d.text((W / 2, 600), c["repo"], font=fit_font(d, c["repo"], 1760, 70), fill=INK, anchor="mt")
    mono = str(Path(matplotlib.get_data_path()) / "fonts/ttf/DejaVuSansMono-Bold.ttf")
    d.text((W / 2, 706), c["code"], font=ImageFont.truetype(mono, 46), fill=AMBER_INK, anchor="mt")
    d.text((W / 2, 786), c["run"], font=ImageFont.truetype(mono, 34), fill=INK, anchor="mt")
    d.text((W / 2, 856), c["data"], font=fit_font(d, c["data"], 1760, 40), fill="#444444", anchor="mt")
    d.text((W / 2, 916), c["libs"], font=fit_font(d, c["libs"], 1760, 40), fill="#444444", anchor="mt")
    return img


# ---------------------------------------------------------------- the frame plan


def page_specs(scene: Scene, th: float, hook, w_h: float, w_end: float, t_end: float) -> list[dict]:
    """One spec per frame of a page scene. `hook` is the page's own clip time at wall second w."""
    n = scene.frames
    out: list[dict] = []
    for k in range(n):
        s = {"act": "seek", "t": 0.0, "top": 0.0, "ring": 0.0, "line": 0.0, "view": "broadcast",
             "expect": "broadcast", "p": None, "clock": (scene.start * FPS + k) / FPS,
             "bars": 0.0}
        if scene.n == 1:
            # the whole drive once, 0 to the measure's frame at a quarter speed, under a slow drift
            # of the page's own camera along its rise (v10: three judges of three rounds read a
            # still at t = 0 as a slide); scene 2 replays it slowly up to the help
            s.update(act="drift", t=t_end * k / (n - 1), top=1.0, p=DRIFT * (k + 1) / n, expect="rising")
        elif scene.n == 2:
            s.update(t=hook(w_h * k / n), top=max(0.0, 1 - k / 15))
        elif scene.n == 3:
            s.update(t=th, ring=min(1.0, k / 12))
        elif scene.n == 4:
            clip, hold, fl = 110, 8, 65
            sec = k / FPS
            s.update(bars=ease(sec + 1 / FPS, BARS_IN))
            if k < clip:
                s.update(t=hook(w_h + (w_end - w_h) * (k + 1) / clip), ring=1.0)
            elif k < clip + hold:
                s.update(t=t_end, ring=1.0)
            elif k < clip + hold + fl:
                j = k - clip - hold
                s.update(act="flight", t=t_end, p=(j + 1) / fl, view="rising" if j + 1 < fl else "plan",
                         expect="rising" if j + 1 < fl else "plan", ring=max(0.0, 1 - j / 10))
            else:
                s.update(act="plan", t=t_end, view="plan", expect="plan", p=1.0)
        elif scene.n == 6:
            s.update(act="plan", t=t_end, view="plan", expect="plan", p=1.0)
        out.append(s)
    return out


# ---------------------------------------------------------------- framing


def need_box(r: dict, s: dict, slots=None):
    """The box a broadcast frame must keep in view: ten players feet to head, their tags, the
    ring while it shows, the title card while it is up. None for the views framed whole."""
    if s["view"] != "broadcast":
        return None
    keep = range(10) if slots is None else slots
    pts = [tuple(p) for i in keep for p in r["pts"][2 * i: 2 * i + 2]]
    for t in r["tags"]:
        pts += [(t[0], t[1]), (t[2], t[3])]
    if s["ring"] > 0.05:
        b = r["ringbox"]
        pts += [(b[0], b[1]), (b[2], b[3])]
    if s["top"] > 0.5:
        c = r["card"]
        pts += [(c[0], c[1]), (c[2], c[3])]
    xs = [min(max(x, 0), W) for x, _ in pts]
    ys = [min(max(y, 0), H) for _, y in pts]
    return min(xs), min(ys), max(xs), max(ys)


def gauss(a: np.ndarray, sigma: float = SIGMA) -> np.ndarray:
    k = np.exp(-0.5 * (np.arange(-3 * sigma, 3 * sigma + 1) / sigma) ** 2)
    k /= k.sum()
    return np.convolve(np.pad(a, 3 * sigma, mode="edge"), k, mode="valid")


def plan_crops(boxes: list) -> np.ndarray:
    """One (x0, y0, width) crop per frame from the boxes to keep in view: the box plus a margin
    as a 16:9 window, widths dilated by a running maximum (so the zoom-out leads the need) and
    smoothed, centres smoothed, then widened wherever smoothing left something out."""
    n = len(boxes)
    tw, cx, cy = np.empty(n), np.empty(n), np.empty(n)
    for i, b in enumerate(boxes):
        if b is None:
            tw[i], cx[i], cy[i] = W, W / 2, H / 2
            continue
        bw, bh = b[2] - b[0] + 2 * MARGIN, b[3] - b[1] + 2 * MARGIN
        tw[i] = min(W, max(bw, bh * 16 / 9, W / ZOOM_MAX))
        cx[i], cy[i] = (b[0] + b[2]) / 2, (b[1] + b[3]) / 2
    for _ in range(12):
        dil = np.array([tw[max(0, i - int(1.5 * SIGMA)): i + int(1.5 * SIGMA) + 1].max() for i in range(n)])
        ws = np.clip(gauss(dil), W / ZOOM_MAX, W)
        xs = np.clip(gauss(cx), ws / 2, W - ws / 2)
        ys = np.clip(gauss(cy), ws * 9 / 32, H - ws * 9 / 32)
        grew = False
        for i, b in enumerate(boxes):
            if b is None:
                continue
            dx = max(xs[i] - b[0], b[2] - xs[i]) + 16
            dy = max(ys[i] - b[1], b[3] - ys[i]) + 16
            need = max(2 * dx, dy * 32 / 9)
            if need > ws[i] + 0.5 and ws[i] < W:
                tw[i] = max(tw[i], min(W, need + 10))
                grew = True
        if not grew:
            break
    return np.stack([xs - ws / 2, ys - ws * 9 / 32, ws], axis=1)


# ---------------------------------------------------------------- capture


def interp_xy(js: dict, t: float, slot: int) -> np.ndarray:
    xy = js["scenes"][0]["xy"]
    f = min(max(t * js["fps"], 0), len(xy) - 1)
    i = int(math.floor(f))
    j = min(i + 1, len(xy) - 1)
    a, b = np.array(xy[i][slot], float), np.array(xy[j][slot], float)
    return a + (b - a) * (f - i)


def help_step(js: dict) -> float:
    """t_h, the centre of the slow-down: the first frame at which the helper has covered half
    of his path to frame 25 (the page's clockOf rule, recomputed here from the JSON)."""
    h = js["scenes"][0]["roles"]["helper"]
    series = np.array([f[h] for f in js["scenes"][0]["xy"]], float)[:26]
    cum = np.concatenate([[0.0], np.cumsum(np.hypot(*np.diff(series, axis=0).T))])
    return int(np.argmax(cum >= cum[-1] / 2)) / js["fps"]


def capture(scenes: list[Scene], frames_dir: Path, only: set[int] | None, stats_only: bool,
            story: bool = False) -> dict[int, int]:
    from drive_wind_page import CHROMIUM_ARGS
    from PIL import Image
    from playwright.sync_api import sync_playwright

    js = json.loads((REPORTS / "wind_scenes.json").read_text(encoding="utf-8"))
    roles = js["scenes"][0]["roles"]
    left = roles["left"]
    slots = [roles[k] for k in ("handler", "handler_def", "helper", "left")] + roles["others"] if story else None
    th = help_step(js)
    fig = Image.open(FIGURE_2).convert("RGB")
    cells = caption_cells()
    ccells = clearance_cells()
    caption = caption_text()
    geo = figure_geometry(fig, cells)
    scene0 = js["scenes"][0]
    helper = roles["helper"]
    closing = closing_card()
    counts: dict[int, int] = {}
    keyframes: list[str] = []
    with sync_playwright() as p:
        browser = p.chromium.launch(args=CHROMIUM_ARGS)
        ctx = browser.new_context(viewport={"width": W, "height": H}, device_scale_factor=DPR)
        ctx.add_init_script(TAG_JS)
        pg = ctx.new_page()
        errors: list[str] = []
        pg.on("pageerror", lambda e: errors.append(str(e)))
        pg.goto(PAGE.as_uri(), wait_until="load")
        pg.wait_for_function("window.wind && wind.state && document.getElementById('play')", timeout=30000)
        pg.evaluate("wind.pause()")
        pg.evaluate("wind.seek(0)")
        renderer = pg.evaluate(
            "(() => { const c = document.createElement('canvas').getContext('webgl');"
            " const e = c.getExtension('WEBGL_debug_renderer_info');"
            " return e ? c.getParameter(e.UNMASKED_RENDERER_WEBGL) : 'unknown'; })()")
        if re.search(r"swiftshader|software|llvmpipe", renderer, re.I):
            raise SystemExit(f"software renderer ({renderer}): the video must be filmed on the GPU")
        print(f"renderer: {renderer}; device scale {pg.evaluate('devicePixelRatio')}")
        pg.evaluate(INSTALL_JS, [VIDEO_CSS])
        T, RATE = pg.evaluate("[wind.T, wind.RATE]")
        if abs(T - T_END) > 1e-9:
            raise SystemExit(f"the page's T is {T}, the video assumes {T_END}")

        # the page's own slow-down centre, from its hookTime: the clip rate is lowest at the help
        # step, so the wall second where d(hookTime)/dw is smallest sits at the centre
        ws = np.linspace(0, T / RATE, 3041)
        ts = np.array(pg.evaluate("(ws) => ws.map(w => wind.hookTime(w))", ws.tolist()))
        page_centre = float(ts[int(np.argmin(np.gradient(ts, ws)))])
        if abs(page_centre - th) > 0.05:
            raise SystemExit(f"help step {th:.2f} s from the JSON, {page_centre:.2f} s from hookTime")
        # the wall second at which the page's clock reaches t_h (hookTime is monotone)
        lo, hi = 0.0, T / RATE
        for _ in range(50):
            mid = (lo + hi) / 2
            lo, hi = (mid, hi) if pg.evaluate("(w) => wind.hookTime(w)", mid) < th else (lo, mid)
        w_h, w_end = (lo + hi) / 2, T / RATE
        print(f"t_h = {th:.2f} s (JSON), {page_centre:.3f} s (hookTime); wall {w_h:.3f} of {w_end:.2f} s")
        hook = lambda w: float(pg.evaluate("(w) => wind.hookTime(w)", w))  # noqa: E731

        wanted = [sc for sc in scenes if sc.n != 5 and (not only or sc.n in only)]
        specs = {sc.n: page_specs(sc, th, hook, w_h, w_end, T) for sc in wanted}

        # pass 1: what each broadcast frame of scenes 1-4 must keep in view, then the crops
        series = [(sc.n, k) for sc in wanted if sc.n < 5 for k in range(sc.frames)]
        boxes = []
        for n, k in series:
            s = specs[n][k]
            r = pg.evaluate(FRAME_JS, [s, left, 2.4, helper]) if s["view"] == "broadcast" else None
            boxes.append(need_box(r, s, slots) if r else None)
        crops = plan_crops(boxes) if boxes else np.zeros((0, 3))
        crop_of = dict(zip(series, crops, strict=True))
        zoom = W / crops[:, 2] if len(crops) else np.array([1.0])
        print(f"zoom over scenes 1-4: min {zoom.min():.2f}, median {np.median(zoom):.2f}, max {zoom.max():.2f}")
        for n in sorted({n for n, _ in series}):
            z = np.array([W / crop_of[(n, k)][2] for k in range(len(specs[n]))])
            print(f"  scene {n}: zoom {z.min():.2f} to {z.max():.2f}")
        if stats_only:
            browser.close()
            return counts

        last_page = None
        last_slide = slide_frame(sum(sc.frames for sc in scenes if sc.n == 5) / FPS - 1e-3, fig, cells, geo, caption)
        prev_eye = None
        for sc in scenes:
            if only and sc.n not in only:
                continue
            g0 = sc.start * FPS
            if sc.n == 5:
                for k in range(sc.frames):
                    img = slide_frame(k / FPS, fig, cells, geo, caption)
                    if k < 10 and last_page is not None:
                        img = Image.blend(last_page, img, (k + 1) / 10)
                    img.save(frames_dir / f"{g0 + k:05d}.png", compress_level=1)
                counts[5] = sc.frames
                continue
            held = None
            for k, s in enumerate(specs[sc.n]):
                cx0, cy0, cw = crop_of.get((sc.n, k), (0.0, 0.0, float(W)))
                ch = cw * 9 / 16
                key = json.dumps({a: s[a] for a in ("act", "t", "top", "ring", "line", "p")})
                key += f"|{cx0:.2f},{cy0:.2f},{cw:.2f}"
                if s["ring"] > 0:
                    key += f"|{s['clock']}"
                if held and held[0] == key:
                    img = held[1]
                else:
                    r = pg.evaluate(FRAME_JS, [s, left, 2.4, helper])
                    verify_frame(sc, k, s, r, js, left, prev_eye, (cx0, cy0, cw, ch), slots)
                    prev_eye = r["eye"][1] if s["expect"] == "rising" and s["act"] == "flight" else None
                    if k in (0, sc.frames // 2, sc.frames - 1):
                        keyframes.append(
                            f"scene {sc.n} frame {k}: scene={r['scene']} t={r['t']:.3f} view={r['view']}"
                            f" cam={r['cam']} eye_h={r['eye'][1]:.1f} p={s['p']} zoom={W / cw:.2f}")
                    shot = pg.screenshot(type="jpeg", quality=95,
                                         clip={"x": cx0, "y": cy0, "width": cw, "height": ch})
                    img = Image.open(io.BytesIO(shot)).convert("RGB").resize((W, H), Image.LANCZOS)
                    held = (key, img)
                if sc.n == 4 and s["bars"] > 0:
                    img = bars_overlay(img, bar_values(scene0, s["t"]), s["bars"])
                if sc.n == 6:
                    if k < 10:
                        img = Image.blend(last_slide.convert("RGB"), img, (k + 1) / 10)
                    img = limit_band(result_overlay(img, cells, min(1.0, (k + 1) / 10)), cells)
                    if k / FPS >= CLEAR_AT:
                        img = clearance_overlay(img, ccells, ease(k / FPS, CLEAR_AT))
                    c_k = k - round(CARD_AT * FPS)
                    if c_k >= 0:
                        img = Image.blend(img, closing, min(1.0, (c_k + 1) / 8))
                img.save(frames_dir / f"{g0 + k:05d}.png", compress_level=1)
                last_page = held[1] if held else img
            counts[sc.n] = sc.frames
        if errors:
            raise SystemExit("page errors while filming: " + "; ".join(errors[:2]))
        browser.close()
    print("\n".join(keyframes))
    return counts


def verify_frame(sc: Scene, k: int, s: dict, r: dict, js: dict, left: int, prev_eye, crop, slots=None) -> None:
    """The state machine and the framing, asserted per frame from what the page itself reported."""
    where = f"scene {sc.n} frame {k}"
    if r["scene"] != 0:
        raise SystemExit(f"{where}: page scene {r['scene']}, want 0")
    if r["view"] != s["expect"]:
        raise SystemExit(f"{where}: view {r['view']}, want {s['expect']}")
    if abs(r["t"] - s["t"]) > 1e-6:
        raise SystemExit(f"{where}: t {r['t']}, want {s['t']}")
    if (r["cam"] == "orthographic") != (s["expect"] == "plan"):
        raise SystemExit(f"{where}: camera {r['cam']} in view {s['expect']}")
    # the helper-to-man-left line: present exactly when the plan says so, its label the page's own
    # distance between the two at this frame, and at 1.5 s the CSV's clearance
    if abs(r["lineop"] - s["line"]) > 1e-6:
        raise SystemExit(f"{where}: line opacity {r['lineop']}, want {s['line']}")
    if s["line"] > 0:
        if r["label"] != f"{r['dist']:.1f} ft":
            raise SystemExit(f"{where}: line label {r['label']!r} for a distance of {r['dist']:.3f} ft")
        a = [r["line"][0], r["line"][1]]
        if math.hypot(a[1][0] - r["proj"][0], a[1][1] - r["proj"][1]) > 0.5:
            raise SystemExit(f"{where}: the line does not end on the man left")
        if abs(s["t"] - T_END) < 1e-9:
            clear = js["scenes"][0]["clearance_ft"]["1.5s"]
            if abs(r["dist"] - clear) > 0.05:
                raise SystemExit(f"{where}: helper to man left {r['dist']:.2f} ft, the JSON's clearance {clear:.2f}")
    if sc.n == 4 and s["expect"] == "plan":  # the page's own bars at this frame are the ones drawn
        for i, (a, b) in enumerate(bar_values(js["scenes"][0], r["t"])):
            if r["bars"][i][0] is None or abs(r["bars"][i][0] - a) > 1e-6 or abs(r["bars"][i][1] - b) > 1e-6:
                raise SystemExit(f"{where}: bars row {i + 1} {r['bars'][i]}, drawn {(a, b)}")
    dx = math.hypot(r["proj"][0] - r["indep"][0], r["proj"][1] - r["indep"][1])
    if dx > 0.5:
        raise SystemExit(f"{where}: the page's projection of the man left differs {dx:.2f} px from the camera matrices")
    want = interp_xy(js, r["t"], left)
    if math.hypot(*(np.array(r["man"]) - want)) > 0.01:
        raise SystemExit(f"{where}: man left at {r['man']}, the JSON has {want.tolist()}")
    if s["ring"] > 0 and s["expect"] == "broadcast":
        tag = r["tag"]
        if tag is None or abs(tag[0] - r["proj"][0]) > 160 or tag[1] > r["proj"][1]:
            raise SystemExit(f"{where}: the page's own 'the man he left' tag {tag} is not over the ring at {r['proj']}")
    # (the landing frame swaps to the orthographic camera, whose eye height is its own number)
    if s["expect"] == "rising" and s["act"] == "flight" and prev_eye is not None and r["eye"][1] < prev_eye - 1e-6:
        raise SystemExit(f"{where}: the camera went down during the rise")
    # in crop coordinates: nobody clipped, and the ring on the man left inside the frame
    x0, y0, cw, ch = crop
    to = lambda p: ((p[0] - x0) * W / cw, (p[1] - y0) * H / ch)  # noqa: E731
    if s["view"] == "broadcast" and cw < W - 0.5:
        inside = lambda px, py: -2 <= px <= W + 2 and -2 <= py <= H + 2  # noqa: E731
        for name, pts in (("player", [(max(0, min(W, x)), max(0, min(H, y))) for i in (range(10) if slots is None else slots) for x, y in r["pts"][2 * i: 2 * i + 2]]),
                          ("tag", [(t[0], t[1]) for t in r["tags"]] + [(t[2], t[3]) for t in r["tags"]])):
            for p in pts:
                if not inside(*to(p)):
                    raise SystemExit(f"{where}: a {name} at {p} falls outside the crop {crop}")
    if s["ring"] > 0.05 and s["view"] == "broadcast":
        b = r["ringbox"]
        for p in ((b[0], b[1]), (b[2], b[3]), tuple(r["proj"])):
            px, py = to(p)
            if not (0 <= px <= W and 0 <= py <= H):
                raise SystemExit(f"{where}: the ring ({px:.0f}, {py:.0f}) is outside the frame")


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


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", type=Path, default=ROOT / "reports" / "video")
    ap.add_argument("--scenes", default="", help="comma list: film only these scenes, no MP4")
    ap.add_argument("--frame-stats", action="store_true", help="plan the crops, print the zoom, film nothing")
    ap.add_argument("--all-ten", action="store_true",
                    help="frame all ten players (the crop then stays at 1.00x: the off-ball attackers stand at the edge)")
    ap.add_argument("--keep-frames", action="store_true")
    args = ap.parse_args()
    scenes = parse_script(SCRIPT.read_text(encoding="utf-8"))
    check_against_readme(scenes, README.read_text(encoding="utf-8"))
    only = {int(x) for x in args.scenes.split(",") if x} or None
    frames_dir = args.out / "wind_frames"
    shutil.rmtree(frames_dir, ignore_errors=True)
    frames_dir.mkdir(parents=True)
    for sc in scenes:
        print(f"scene {sc.n}: {sc.start}-{sc.end} s, {sc.frames} frames, {sc.name}")
    counts = capture(scenes, frames_dir, only, args.frame_stats, not args.all_ten)
    print("frames per scene:", counts)
    if only or args.frame_stats:
        return 0
    total = sum(s.frames for s in scenes)
    written = len(list(frames_dir.glob("*.png")))
    if written != total or counts != {s.n: s.frames for s in scenes}:
        raise SystemExit(f"{written} frames written, {total} planned")
    assemble(frames_dir, args.out / "nobody_helps_the_helper.mp4", total)
    if not args.keep_frames:
        shutil.rmtree(frames_dir)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
