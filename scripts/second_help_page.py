# ruff: noqa: E501  (the HTML/JS template below keeps its lines long)
"""Builds reports/who_helps_the_helper.html: a read-only viewer of the drives with the coach's labels.

Round 3 (38 drives, ids L..): label_sample3.json (page data), label_coach3.json (his labels; the private
note is dropped) and label_sample3_key.json (the driver's own defender, the man left). Round 4 (ids M..):
the drives `label_round4.helped_rows` scores (he names a helper who is not the driver's own defender),
from label_sample4.json, label_coach4.json and label_sample4_key.json. One self-contained HTML file; the
header counts are computed from the labels and must equal the two score CSVs, or the build fails.
`?film=1` (or `window.viewer.film(true)`) lays the court out large for the film recorder.
Run: uv run python scripts/second_help_page.py
"""

from __future__ import annotations

import csv
import json
from pathlib import Path

from label_round4 import helped_rows

ROOT = Path(__file__).resolve().parents[1]
REPORTS = ROOT / "reports"
OUT = REPORTS / "who_helps_the_helper.html"
REPO_URL = "https://github.com/javiersr1996/nobody-helps-the-helper"
LABEL_FIELDS = ("type", "second", "back", "doubtful")


def _load(name: str) -> dict:
    return json.loads((REPORTS / name).read_text(encoding="utf-8"))


def merge() -> list[dict]:
    """One dict per drive, round 3 then round 4: the page fields, the coach's label, the helper, the man
    left and the driver's own defender. No note, no source ids."""
    sample, coach, key = _load("label_sample3.json"), _load("label_coach3.json"), _load("label_sample3_key.json")
    keyed = {k["id"]: k for k in key["drives"]}
    out = []
    for d in sample["drives"]:
        lab, k = coach["labels"][d["id"]], keyed[d["id"]]
        row = {a: b for a, b in d.items() if a not in ("note", "drive_id", "game")}
        row.update({f: lab[f] for f in LABEL_FIELDS})
        row["man_left_index"] = k["man_left_index"]
        row["handler_def_index"] = k["handler_def_index"]
        row["round"] = 3
        out.append(row)
    sample, coach, key = _load("label_sample4.json"), _load("label_coach4.json"), _load("label_sample4_key.json")
    page = {d["id"]: d for d in sample["drives"]}
    for r in helped_rows(key, coach["labels"]):
        lab = coach["labels"][r["id"]]
        row = {a: b for a, b in page[r["id"]].items() if a not in ("note", "drive_id", "game")}
        row.update({f: lab[f] for f in LABEL_FIELDS})
        row.update(helper_index=r["helper"], man_left_index=r["left"], handler_def_index=r["hdef"], round=4)
        out.append(row)
    return out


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


def build() -> str:
    drives = merge()
    tokens = {"__DATA__": json.dumps(drives, separators=(",", ":")).replace("</", "<\\/"), "__REPO__": REPO_URL}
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
<meta name="description" content="Somebody helps the helper after the last man's help in __LAST_HELPED3__ of __LAST3__ drives, after a short help in __SHORT_HELPED3__ of __SHORT3__; on __N4__ drives the coach had never seen, in __LAST_HELPED4__ of __LAST4__ and __SHORT_HELPED4__ of __SHORT4__. A read-only viewer of drives from SkillCorner's open tracking of Liga ACB, with one coach's blind labels.">
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Barlow:wght@400;600;700&family=IBM+Plex+Mono:wght@400;500&display=swap">
<style>
:root {
  --bg: #eef0f2; --panel: #ffffff; --fg: #1a1f27; --muted: #566070; --line: #d5d9df;
  --floor: #e7d8bd; --court: #ffffff; --paint: #d9c3a0;
  --off: #c8462a; --def: #1f3a6b; --ball: #f08c00; --accent: #1f3a6b; --pale: 0.35;
  --helper: #cc79a7; --second: #d55e00; --left: #009e73;
  --sans: "Barlow", system-ui, sans-serif; --mono: "IBM Plex Mono", ui-monospace, monospace;
}
@media (prefers-color-scheme: dark) { :root:not([data-theme="light"]) {
  --bg: #12151a; --panel: #1b2027; --fg: #e8ebef; --muted: #a3acb8; --line: #2d343e;
  --floor: #3a3226; --court: #d8d2c4; --paint: #4a3e2d;
  --off: #ef7a5a; --def: #8fb0ea; --ball: #ffb347; --accent: #8fb0ea; color-scheme: dark } }
:root[data-theme="dark"] {
  --bg: #12151a; --panel: #1b2027; --fg: #e8ebef; --muted: #a3acb8; --line: #2d343e;
  --floor: #3a3226; --court: #d8d2c4; --paint: #4a3e2d;
  --off: #ef7a5a; --def: #8fb0ea; --ball: #ffb347; --accent: #8fb0ea; color-scheme: dark }
* { box-sizing: border-box; }
body { margin: 0; background: var(--bg); color: var(--fg); font: 17px/1.5 var(--sans); }
main { max-width: 1240px; margin: 0 auto; padding-block: 16px 40px;
  padding-left: max(16px, env(safe-area-inset-left, 0px)); padding-right: max(16px, env(safe-area-inset-right, 0px)); }
header { margin-bottom: 12px; }
h1 { font-size: clamp(1.9rem, 5vw, 2.6rem); margin: 0 0 4px; line-height: 1.1; }
.finding { margin: 0; font-size: 1.1rem; }
.finding b { font-weight: 700; }
a { color: var(--accent); }
a:focus-visible, button:focus-visible, input:focus-visible { outline: 3px solid var(--accent); outline-offset: 2px; }
.layout { display: grid; gap: 14px; grid-template-columns: minmax(0, 1fr); }
@media (min-width: 960px) { .layout { grid-template-columns: minmax(0, 660px) minmax(0, 1fr); gap: 28px; align-items: start; } }
.stage, .side { display: grid; gap: 10px; min-width: 0; }
canvas#court { width: 100%; display: block; border-radius: 6px; background: var(--floor); }
.key { margin: 0; font-size: .9rem; color: var(--muted); }
.phase { font: 500 .9rem var(--mono); color: var(--muted); min-height: 1.4em; font-variant-numeric: tabular-nums; }
.row { display: flex; gap: 8px; flex-wrap: wrap; align-items: center; }
button { font: 600 1rem var(--sans); color: var(--fg); background: var(--panel); border: 1px solid var(--line);
  border-radius: 8px; min-height: 44px; min-width: 44px; padding: 0 14px; cursor: pointer; }
button:disabled { opacity: .45; cursor: default; }
button[aria-pressed="true"] { border-color: var(--accent); box-shadow: inset 0 0 0 2px var(--accent); }
.speed button { min-width: 56px; font-family: var(--mono); font-weight: 500; }
input[type=range] { width: 100%; accent-color: var(--accent); min-height: 32px; margin: 0; }
.track { position: relative; height: 22px; }
.mark { position: absolute; top: 0; transform: translateX(-50%); font: .82rem var(--mono); color: var(--muted); white-space: nowrap; }
.mark::before { content: ""; display: block; width: 2px; height: 6px; margin: 0 auto 1px; background: var(--muted); }
.card { background: var(--panel); border: 1px solid var(--line); border-radius: 8px; padding: 12px 14px; }
.drive-id { font: 600 1.05rem var(--mono); margin: 0 0 4px; }
.verdict { margin: 0; font-size: 1.2rem; font-weight: 600; line-height: 1.35; }
h2 { font-size: 1.15rem; margin: 0 0 6px; }
.card p { margin: 0 0 8px; } .card p:last-child { margin-bottom: 0; }
.filters { display: flex; gap: 8px; flex-wrap: wrap; }
.chips { display: grid; grid-template-columns: repeat(auto-fill, minmax(44px, 1fr)); gap: 6px; }
.chip { padding: 0; font: 500 .9rem var(--mono); }
.chip.cur { background: var(--accent); color: var(--panel); border-color: var(--accent); }
.err { border-color: var(--off); }
[hidden] { display: none !important; }
/* Film mode: the court as tall as the window, the label beside it in large type, nothing else. */
:root.film main { max-width: none; padding-block: 24px; }
:root.film header, :root.film .key, :root.film .ctl, :root.film .filters, :root.film .nav, :root.film .chips, :root.film .how { display: none; }
:root.film .layout { grid-template-columns: auto minmax(0, 1fr); gap: 40px; align-items: center; }
:root.film canvas#court { width: calc((100vh - 48px) / 1.055); max-width: 62vw; }
:root.film .card { padding: 28px 32px; }
:root.film .drive-id { font-size: 1.7rem; margin-bottom: 10px; }
:root.film h2 { font-size: 1.7rem; color: var(--muted); margin-bottom: 14px; }
:root.film .verdict { font-size: 2.5rem; line-height: 1.25; }
:root.film .side { gap: 28px; }
:root.film .stage { position: relative; }
:root.film .phase { position: absolute; left: calc(100% + 40px); bottom: 0; white-space: nowrap; font-size: 1.9rem; color: var(--fg); }
@media (prefers-reduced-motion: reduce) { * { scroll-behavior: auto; } }
</style>
</head>
<body>
<main>
  <header>
    <h1>Who helps the helper?</h1>
    <p class="finding" data-round="3">Round 3, the discovery. After the last man's help, somebody helps the helper in <b>__LAST_HELPED3__ of __LAST3__</b> drives; after a short help, in <b>__SHORT_HELPED3__ of __SHORT3__</b>. <a href="__REPO__">Code and method on GitHub</a>.</p>
    <p class="finding" data-round="4" hidden>Round 4, the replication on drives the coach had never seen. After the last man's help, somebody helps the helper in <b>__LAST_HELPED4__ of __LAST4__</b> drives; after a short help, in <b>__SHORT_HELPED4__ of __SHORT4__</b>. <a href="__REPO__">Code and method on GitHub</a>.</p>
  </header>

  <div class="layout">
    <div class="stage">
      <canvas id="court" role="img" aria-label="Top view of the drive: the basket at the top, offense in red, defense in blue with numbers 1 to 5"></canvas>
      <p class="key">Red: offense. Blue with a number: defense. Orange dot: ball. Rings: helper, second helper, man left, driver.</p>
      <div class="phase" id="phase" aria-live="off"></div>
      <div class="ctl">
        <input type="range" id="scrub" min="0" max="100" step="1" value="0" aria-label="Moment of the drive">
        <div class="track" id="track"></div>
      </div>
      <div class="row ctl">
        <button id="play" type="button">Play</button>
        <div class="row speed" role="group" aria-label="Speed">
          <button type="button" data-speed="0.25">0.25x</button>
          <button type="button" data-speed="0.5" aria-pressed="true">0.5x</button>
          <button type="button" data-speed="1">1x</button>
        </div>
      </div>
    </div>

    <div class="side">
      <section class="card" aria-labelledby="coachH">
        <p class="drive-id" id="driveId"></p>
        <h2 id="coachH">The coach's label</h2>
        <p class="verdict" id="verdict"></p>
      </section>
      <div class="filters" id="rounds" role="group" aria-label="Round of labels">
        <button type="button" data-round="3">Round 3: the discovery (__N3__ drives)</button>
        <button type="button" data-round="4">Round 4: the replication (__N4__ never-seen drives)</button>
      </div>
      <div class="filters" id="filters" role="group" aria-label="Filter the drives by type of help"></div>
      <div class="row nav">
        <button type="button" id="prev">Previous</button>
        <button type="button" id="next">Next</button>
        <span class="phase" id="pos"></span>
      </div>
      <div class="chips" id="chips" role="group" aria-label="Go to a drive"></div>
      <section class="card how">
        <h2>How to read it</h2>
        <p>Positions come from SkillCorner's open tracking, 25 frames per second. A pale player is a position the camera did not detect: the provider estimated it. The clip runs from 0.5 s before the drive to the first shot, or to 2 s after the first pass.</p>
        <p>The labels are from one coach, who watched each drive blind to any rule, with his expectation fixed in git before he labelled. He named the first helper; then the type of help, the second helper (the defender who covers the man the helper left, or nobody), and whether the helper goes back to his man. Round 4 asks the same on drives he had never seen; it shows the ones where he named a helper other than the driver's own defender.</p>
      </section>
    </div>
  </div>
</main>

<script id="payload" type="application/json">__DATA__</script>
<script>
(() => {
  const $ = (id) => document.getElementById(id);
  const canvas = $("court"), ctx = canvas.getContext("2d");
  const W = 49.21, X0 = -45.93, VX0 = -47.8, X1 = 4.0, RIM_X = -40.76;
  const TYPE_NAME = { corta: "Short help", last: "Last man's help", otra: "Other help" };
  const FILTERS = [["all", "All", () => true], ["last", "Last man's help", (d) => d.type === "last"],
    ["alone", "Last man's help, nobody takes his man", (d) => d.type === "last" && d.second === "none"],
    ["corta", "Short help", (d) => d.type === "corta"], ["otra", "Other", (d) => d.type === "otra"]];
  const data = JSON.parse($("payload").textContent);
  let round = 3, filter = "all", cur = 0, f = 0, playing = false, speed = 0.5, last = 0;
  let scale = 7, pad = 10, cssW = 360, cssH = 360;

  const css = (name) => getComputedStyle(document.documentElement).getPropertyValue(name).trim();
  const fmt = (t) => t.toFixed(1);
  const drive = () => data[cur];
  const inFilter = (d) => d.round === round && FILTERS.find((x) => x[0] === filter)[2](d);
  const shown = () => data.map((d, k) => k).filter((k) => inFilter(data[k]));
  const tOf = (fr) => (fr - drive().drive_start_index) / drive().fps;

  // Court coordinates (ft): x along the court, attacked rim at x = RIM_X; +y is the attack's left.
  // Screen: basket at the top, the attack's left on the screen's left.
  const sx = (y) => pad + (W / 2 - y) * scale;
  const sy = (x) => pad + (x - VX0) * scale;

  function resize() {
    cssW = canvas.clientWidth;
    scale = (cssW - 2 * pad) / W;
    cssH = Math.round(2 * pad + (X1 - VX0) * scale);
    const dpr = window.devicePixelRatio || 1;
    canvas.width = Math.round(cssW * dpr); canvas.height = Math.round(cssH * dpr);
    canvas.style.height = cssH + "px";
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    draw();
  }

  function poly(pts, close) {
    ctx.beginPath();
    pts.forEach(([x, y], k) => (k ? ctx.lineTo(sx(y), sy(x)) : ctx.moveTo(sx(y), sy(x))));
    if (close) ctx.closePath();
  }
  function arcPts(cx, cy, r, a0, a1, n = 48) {
    const out = [];
    for (let k = 0; k <= n; k++) { const a = a0 + (a1 - a0) * k / n; out.push([cx + r * Math.cos(a), cy + r * Math.sin(a)]); }
    return out;
  }

  function drawCourt() {
    ctx.fillStyle = css("--floor"); ctx.fillRect(0, 0, cssW, cssH);
    const half = W / 2, keyHalf = 8.04, keyLen = 19.03;
    ctx.fillStyle = css("--paint");
    poly([[X0, keyHalf], [X0 + keyLen, keyHalf], [X0 + keyLen, -keyHalf], [X0, -keyHalf]], true); ctx.fill();
    ctx.strokeStyle = css("--court"); ctx.lineWidth = 1.6;
    poly([[X0, half], [0, half], [0, -half], [X0, -half]], true); ctx.stroke();
    poly([[X0, keyHalf], [X0 + keyLen, keyHalf], [X0 + keyLen, -keyHalf], [X0, -keyHalf]], false); ctx.stroke();
    poly(arcPts(X0 + keyLen, 0, 5.91, 0, 2 * Math.PI), true); ctx.stroke();
    poly(arcPts(0, 0, 5.91, Math.PI / 2, 3 * Math.PI / 2), false); ctx.stroke();
    const R3 = 22.15, side3 = 21.65, a3 = Math.asin(side3 / R3);
    poly([[X0, side3], [RIM_X + Math.sqrt(R3 * R3 - side3 * side3), side3]], false); ctx.stroke();
    poly([[X0, -side3], [RIM_X + Math.sqrt(R3 * R3 - side3 * side3), -side3]], false); ctx.stroke();
    poly(arcPts(RIM_X, 0, R3, -a3, a3), false); ctx.stroke();
    poly(arcPts(RIM_X, 0, 4.1, -Math.PI / 2, Math.PI / 2), false); ctx.stroke();
    ctx.lineWidth = 2.4; poly([[X0 + 3.94, 2.95], [X0 + 3.94, -2.95]], false); ctx.stroke();
    ctx.strokeStyle = css("--ball"); ctx.lineWidth = 2;
    poly(arcPts(RIM_X, 0, 0.75, 0, 2 * Math.PI, 20), true); ctx.stroke();
  }

  const ring = (X, Y, rad, colour, w) => { ctx.strokeStyle = colour; ctx.lineWidth = w; ctx.beginPath(); ctx.arc(X, Y, rad, 0, 2 * Math.PI); ctx.stroke(); };

  // Short words next to the rings, placed so they stay on the court and avoid each other.
  function placeTags(tags, obstacles) {
    const fs = Math.round(Math.max(13, Math.min(film ? 26 : 17, scale * 1.4)));
    ctx.font = `700 ${fs}px Barlow, system-ui, sans-serif`; ctx.textBaseline = "middle";
    const placed = obstacles.slice();
    const hit = (a, b) => a.x < b.x + b.w && b.x < a.x + a.w && a.y < b.y + b.h && b.y < a.y + a.h;
    tags.forEach((t) => {
      const w = ctx.measureText(t.text).width, h = fs + 4;
      const cands = [];
      for (const m of [9, 30, 52]) {
        const R = t.r + m;
        cands.push([t.X + R, t.Y - h / 2], [t.X - R - w, t.Y - h / 2], [t.X - w / 2, t.Y - R - h], [t.X - w / 2, t.Y + R],
          [t.X + R, t.Y - h - 4], [t.X - R - w, t.Y - h - 4], [t.X + R, t.Y + 4], [t.X - R - w, t.Y + 4]);
      }
      let best = null, far = false;
      for (let c = 0; c < cands.length; c++) {
        const [x, y] = cands[c], r = { x, y, w, h };
        if (x < 2 || y < 2 || x + w > cssW - 2 || y + h > cssH - 2) continue;
        if (!placed.some((p) => hit(p, r))) { best = r; far = c >= 8; break; }
      }
      if (!best) best = { x: Math.max(2, Math.min(cssW - w - 2, cands[0][0])), y: Math.max(2, Math.min(cssH - h - 2, cands[0][1])), w, h };
      placed.push(best);
      if (far) {
        ctx.strokeStyle = t.colour; ctx.lineWidth = 2; ctx.beginPath();
        ctx.moveTo(t.X, t.Y); ctx.lineTo(best.x + w / 2, best.y + h / 2); ctx.stroke();
      }
      ctx.textAlign = "left"; ctx.lineJoin = "round"; ctx.lineWidth = 4; ctx.strokeStyle = css("--floor");
      ctx.strokeText(t.text, best.x, best.y + h / 2 + 1);
      ctx.fillStyle = t.colour; ctx.fillText(t.text, best.x, best.y + h / 2 + 1);
    });
  }

  function draw() {
    const d = drive(), fr = Math.min(d.n_frames - 1, Math.max(0, Math.round(f)));
    drawCourt();
    const r = Math.max(7, 1.25 * scale), pale = parseFloat(css("--pale")) || 0.35;
    const pos = (g, k) => d.players_xy[g][k];
    const trail = Math.round(0.8 * d.fps);
    for (let k = 0; k < 10; k++) {
      const pts = [];
      for (let g = Math.max(0, fr - trail); g <= fr; g++) pts.push(pos(g, k));
      ctx.globalAlpha = 0.35; ctx.strokeStyle = k < 5 ? css("--off") : css("--def"); ctx.lineWidth = 2;
      poly(pts, false); ctx.stroke(); ctx.globalAlpha = 1;
    }
    const tags = [];
    const tag = (k, text, colour, rr) => { const [x, y] = pos(fr, k); tags.push({ X: sx(y), Y: sy(x), r: rr, text, colour }); };
    for (let k = 0; k < 10; k++) {
      const [x, y] = pos(fr, k), det = d.detected[fr][k], p = d.players[k];
      const X = sx(y), Y = sy(x);
      ctx.globalAlpha = det ? 1 : pale;
      if (p.side === "defense") {
        ctx.fillStyle = css("--def"); ctx.beginPath(); ctx.arc(X, Y, r, 0, 2 * Math.PI); ctx.fill();
        ctx.fillStyle = css("--panel"); ctx.font = `700 ${Math.round(r * 1.25)}px Barlow, system-ui, sans-serif`;
        ctx.textAlign = "center"; ctx.textBaseline = "middle"; ctx.fillText(String(k - 4), X, Y + 1);
      } else {
        ctx.fillStyle = css("--off"); ctx.beginPath(); ctx.arc(X, Y, r * 0.85, 0, 2 * Math.PI); ctx.fill();
      }
      ctx.globalAlpha = 1;
      if (k === d.helper_index) { ring(X, Y, r + 5, css("--helper"), 4); tag(k, "helper", css("--helper"), r + 5); }
      if (d.second !== "none" && k === d.second) { ring(X, Y, r + 5, css("--second"), 4); tag(k, "second helper", css("--second"), r + 5); }
      if (k === d.man_left_index) { ring(X, Y, r * 0.85 + 6, css("--left"), 4); tag(k, "man left", css("--left"), r * 0.85 + 6); }
      if (p.handler) { ring(X, Y, r * 0.85 + 2.5, css("--fg"), 2.5); tag(k, "driver", css("--fg"), r * 0.85 + 2.5); }
    }
    const b = d.ball_xy[fr];
    if (b) { ctx.fillStyle = css("--ball"); ctx.beginPath(); ctx.arc(sx(b[1]), sy(b[0]), Math.max(4, 0.6 * scale), 0, 2 * Math.PI); ctx.fill(); }
    const rr = r + 6;
    placeTags(tags, d.players_xy[fr].map(([x, y]) => ({ x: sx(y) - rr, y: sy(x) - rr, w: 2 * rr, h: 2 * rr })));
    const t = tOf(fr);
    let ph = t < 0 ? "before the drive" : "drive";
    if (d.pass_index !== null && fr >= d.pass_index) ph = "after the pass";
    if (d.shot_index !== null && fr >= d.shot_index) ph = "shot";
    $("phase").textContent = `${t < 0 ? "-" : ""}${fmt(Math.abs(t))} s · ${ph}`;
    $("scrub").value = String(fr);
  }

  function verdict(d) {
    const second = d.second === "none" ? "nobody helps the helper"
      : d.second === d.handler_def_index ? "the driver's own defender takes the man left"
      : "another defender (no. " + (d.second - 4) + ") takes the man left";
    return `${TYPE_NAME[d.type]} · ${second} · ${d.back ? "the helper goes back" : "the helper does not go back"}` +
      (d.doubtful ? " (the coach marked it doubtful)" : "");
  }

  function buildTrack() {
    const d = drive(), n = d.n_frames - 1, tr = $("track");
    tr.textContent = "";
    const add = (fr, txt) => { if (fr === null || fr === undefined) return; const m = document.createElement("span");
      m.className = "mark"; m.style.left = (100 * fr / n) + "%"; m.textContent = txt; tr.appendChild(m); };
    add(d.drive_start_index, "start"); add(d.pass_index, "pass"); add(d.shot_index, "shot");
    $("scrub").max = String(n);
  }

  function renderUI() {
    const d = drive(), list = shown(), at = list.indexOf(cur);
    $("driveId").textContent = "Drive " + d.id;
    $("verdict").textContent = verdict(d);
    $("pos").textContent = `${at + 1} of ${list.length}`;
    $("prev").disabled = at <= 0; $("next").disabled = at < 0 || at === list.length - 1;
    document.querySelectorAll(".chip").forEach((c) => {
      const k = Number(c.dataset.k);
      c.hidden = !inFilter(data[k]); c.classList.toggle("cur", k === cur);
      c.setAttribute("aria-current", k === cur ? "true" : "false");
    });
    document.querySelectorAll("#filters button").forEach((b) => {
      b.setAttribute("aria-pressed", String(b.dataset.f === filter));
      const test = FILTERS.find((x) => x[0] === b.dataset.f);
      b.textContent = `${test[1]} (${data.filter((x) => x.round === round && test[2](x)).length})`;
    });
    document.querySelectorAll("#rounds button").forEach((b) => b.setAttribute("aria-pressed", String(Number(b.dataset.round) === round)));
    document.querySelectorAll(".finding").forEach((p) => { p.hidden = Number(p.dataset.round) !== round; });
  }

  function goto(k) {
    cur = Math.max(0, Math.min(data.length - 1, k)); f = 0; buildTrack(); renderUI(); draw(); play(!reduced);
  }
  function setFilter(name) {
    filter = name;
    if (!inFilter(drive())) { cur = shown()[0]; f = 0; buildTrack(); draw(); play(!reduced); }
    renderUI();
  }
  function setRound(n) { round = n; filter = "all"; setFilter("all"); }
  let film = false;
  function setFilm(on) { film = !!on; document.documentElement.classList.toggle("film", film); resize(); }

  function play(on) {
    playing = on;
    if (on && f >= drive().n_frames - 1) f = 0;
    $("play").textContent = playing ? "Pause" : "Play";
    last = performance.now();
    if (playing) requestAnimationFrame(tick);
  }
  function tick(now) {
    if (!playing) return;
    const dt = Math.min(0.1, (now - last) / 1000); last = now;
    f += dt * drive().fps * speed;
    if (f >= drive().n_frames - 1) { f = drive().n_frames - 1; draw(); play(false); return; }
    draw(); requestAnimationFrame(tick);
  }

  const reduced = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  $("scrub").addEventListener("input", (e) => { play(false); f = Number(e.target.value); draw(); });
  $("play").addEventListener("click", () => play(!playing));
  document.querySelectorAll(".speed button").forEach((bt) => bt.addEventListener("click", () => {
    speed = Number(bt.dataset.speed);
    document.querySelectorAll(".speed button").forEach((o) => o.setAttribute("aria-pressed", String(o === bt)));
  }));
  $("prev").addEventListener("click", () => { const l = shown(), at = l.indexOf(cur); if (at > 0) goto(l[at - 1]); });
  $("next").addEventListener("click", () => { const l = shown(), at = l.indexOf(cur); if (at >= 0 && at < l.length - 1) goto(l[at + 1]); });
  window.addEventListener("resize", resize);
  // A scrollbar that appears after the first draw narrows the court: redraw.
  if (window.ResizeObserver) new ResizeObserver(() => {
    if (canvas.clientWidth !== cssW) resize();
  }).observe(canvas);

  FILTERS.forEach(([name, text, test]) => {
    const b = document.createElement("button"); b.type = "button"; b.dataset.f = name;
    b.addEventListener("click", () => setFilter(name)); $("filters").appendChild(b);
  });
  document.querySelectorAll("#rounds button").forEach((b) => b.addEventListener("click", () => setRound(Number(b.dataset.round))));
  data.forEach((d, k) => {
    const c = document.createElement("button"); c.type = "button"; c.className = "chip"; c.dataset.k = String(k);
    c.textContent = d.id.slice(1); c.setAttribute("aria-label", "Drive " + d.id); c.addEventListener("click", () => goto(k));
    $("chips").appendChild(c);
  });

  // For a film recorder: select and seek draw synchronously.
  window.viewer = {
    select(id) {
      const k = data.findIndex((d) => d.id === id); if (k < 0) return false;
      play(false); round = data[k].round; if (!inFilter(data[k])) filter = "all";
      cur = k; f = 0; buildTrack(); renderUI(); draw(); return true;
    },
    seek(frame) { play(false); f = Math.max(0, Math.min(drive().n_frames - 1, frame)); draw(); },
    play(on) { play(!!on); },
    ids() { return data.map((d) => d.id); },
    film(on) { setFilm(on); },
  };

  if (/[?&]film=1\b/.test(location.search)) document.documentElement.classList.add("film"), film = true;
  resize(); buildTrack(); renderUI(); play(!reduced);
})();
</script>
</body>
</html>
"""


if __name__ == "__main__":
    OUT.write_text(build(), encoding="utf-8")
    print(f"wrote {OUT} ({OUT.stat().st_size // 1024} KiB)")
