"""B5 (20q step 4): drive the built page from the browser console and check it against the
storyboard, `tasks/wind_page.md` and its 20q block.

Run (needs the `page` extra and one browser download)::

    uv run --extra page playwright install chromium        # once
    uv run --extra page python scripts/drive_wind_page.py [path-or-url] [--only=a,b,...] [--widths=1440,390]

The default target is `reports/nobody_helps_the_helper.html`. The expected values come from the
files the page is built from (`reports/help_scenes.json`, `reports/near_help_effect*.csv` and
the other CSVs its numbers name), read here and never typed; the page's own source is not read.
One line per check, exit 0 if every check passes and 1 otherwise. `--only` runs the named groups
(startup, hook, transport, scenes, camera, pale, numbers, chain, reduced, framing, tags, layout,
landing), for a mutation run.

Out of scope, said once: headless Chromium cannot hide a tab, so the hidden-tab clock rule is not
exercised. The browser runs on the machine's GPU (ANGLE on D3D11; the WebGL row prints the
renderer). If WebGL is not live the driver fails loudly before anything else; if the renderer is
a software one (SwiftShader), every row that times something fails as "software renderer: timing
not measurable" rather than passing on a clock that measures the CPU.
"""

from __future__ import annotations

import importlib
import json
import math
import re
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
REPORTS = ROOT / "reports"
sys.path.insert(0, str(ROOT / "scripts"))
from chain_links import CHAIN, VERDICT, estimate_text  # noqa: E402
from wind_html import PAGE_PHRASES  # noqa: E402

DEFAULT_PAGE = REPORTS / "nobody_helps_the_helper.html"
CHROMIUM_ARGS = ["--use-angle=d3d11", "--enable-gpu", "--ignore-gpu-blocklist"]
SOFTWARE = "software renderer: timing not measurable"
# The storyboard's words (20q block, 5.3): the captions and subtitles by view, the drives' names.
NAME = {"hook": "A near help, a kick-out, a three", "contrast": "He stays home, a shot at the rim"}
SUB_BROADCAST = "Coaches expect that help to take away the easy shot."
SUB_PLAN = "The rim attempt turns into a three, and the drive is worth the same."
BODY_MIN_PX = 16
SCENES_N = 2
# The storyboard's numbers the checks are written from: a body's height and a token's top (2.2,
# the tags' anchors), the broadcast clock's profile (20q, 5.3), the hook's wall time (D3: about
# six seconds), the start-up and frame-time targets (2.6).
HEAD_FT, TOKEN_TOP_FT, BALL_R_FT, RIM_FT = 6.5, 1.5, 0.39, 10.0
SLOW, SLOW_W = 0.3, 0.26
HOOK_WALL_S, HOOK_WALL_TOL = 6.0, 0.5
FIRST_FRAME_S, PLAYING_S, FRAME_MEDIAN_MS, FRAME_P95_MS = 1.0, 1.5, 17.0, 20.0
TIMED = {"on": True}  # set False when the renderer is software: timing rows then fail
MINUS, NBSP = "\u2212", "\u00a0"

# In-page helpers, installed before the page's own script runs. `__ui()` reads the buttons and
# captions, `__vis(el)` is "really visible", `__digits(els)` the visible text nodes with a digit
# under some elements, and a 10 ms sampler logs every change of (view, phase, scene, ui, measure
# hidden), the digits shown in the hero (nothing numeric outside plan) and the frozen positions
# seen while rising, so the transitions are observed, not inferred from polling.
INIT_JS = """
(() => {
  const txt = (e) => (e ? e.textContent.replace(/\\s+/g, ' ').trim() : null);
  window.__vis = (e) => {
    if (!e) return false;
    for (let n = e; n && n.nodeType === 1; n = n.parentElement) {
      if (n.hidden) return false;
      const cs = getComputedStyle(n);
      if (cs.display === 'none' || cs.visibility === 'hidden') return false;
    }
    return e.getClientRects().length > 0;
  };
  window.__digits = (roots) => {
    const out = [];
    for (const r of roots) {
      if (!r) continue;
      const w = document.createTreeWalker(r, NodeFilter.SHOW_TEXT);
      for (let n = w.nextNode(); n; n = w.nextNode()) {
        if (/[0-9]/.test(n.textContent) && __vis(n.parentElement)) out.push(n.textContent.trim().slice(0, 40));
      }
    }
    return out;
  };
  window.__hero = () => __digits([document.querySelector('.hero'), document.getElementById('key'),
                                  document.getElementById('watch'), document.getElementById('drawn')]);
  window.__ui = () => {
    const g = (i) => document.getElementById(i);
    const b = (i) => ({text: txt(g(i)), disabled: g(i).disabled, pressed: g(i).getAttribute('aria-pressed')});
    return {play: b('play'), bcast: b('view-broadcast'), plan: b('view-plan'), next: b('next'),
      caption: txt(g('stage-caption')), sub: txt(g('stage-sub')),
      scrub: {value: g('scrub').value, max: g('scrub').max, disabled: g('scrub').disabled,
              valuetext: g('scrub').getAttribute('aria-valuetext')}};
  };
  window.__log = [];
  window.__rise = [];
  window.__clock = [];
  let last = '', scanned = 0;
  setInterval(() => {
    const w = window.wind, m = document.getElementById('measure');
    if (!w || !w.state || !m || !document.getElementById('play')) return;
    const s = w.state(), u = window.__ui();
    const sig = [s.view, s.phase, s.scene, JSON.stringify(u), m.hidden].join('|');
    // the hero's digits on every change of state, and every quarter second between (a scan per
    // tick would load the main thread the start-up rows time)
    const now = performance.now(), scan = s.view !== 'plan' && (sig !== last || now - scanned > 250);
    const dig = scan ? __hero() : [];
    if (scan) scanned = now;
    if (sig !== last || dig.length) {
      last = sig;
      window.__log.push({ts: performance.now(), s: s, u: u, mh: m.hidden, mv: window.__vis(m), dig: dig});
    }
    if (s.view === 'rising') window.__rise.push(JSON.stringify(s.positions));
  }, 10);
  window.__frames = [];
  const after = new MessageChannel();
  let stamp = 0;
  after.port1.onmessage = () => {
    const w = window.wind;
    if (!w || !w.state) return;
    const s = w.state();
    const c = window.__clock, done = c.length && c[c.length - 1][1] >= s.T;
    if (s.view === 'broadcast' && (s.phase === 'playing' || (s.phase === 'ended' && !done))) c.push([stamp, s.t]);
    if (s.phase === 'playing') window.__frames.push(stamp);
    if (window.__playing === undefined && s.phase === 'playing') window.__playing = performance.now();
  };
  const sample = (now) => {
    stamp = now;
    after.port2.postMessage(0);
    requestAnimationFrame(sample);
  };
  requestAnimationFrame(sample);
  for (const C of [window.WebGL2RenderingContext, window.WebGLRenderingContext]) {
    if (!C) continue;
    for (const n of ['drawElements', 'drawArrays', 'drawElementsInstanced', 'drawArraysInstanced']) {
      const f = C.prototype[n];
      if (!f) continue;
      C.prototype[n] = function (...a) {
        if (window.__firstDraw === undefined && this.canvas && this.canvas.id === 'court') {
          window.__firstDraw = performance.now();
          requestAnimationFrame(() => { window.__firstPaint = performance.now(); });
        }
        return f.apply(this, a);
      };
    }
  }
})();
"""

# Connected components of pixels near a colour, read from the WebGL canvas through
# drawImage + getImageData (labels are DOM, so none of them can leak into this read).
SCAN_JS = """
([hexes, tol]) => {
  const c = document.getElementById('court');
  const t = document.createElement('canvas');
  t.width = c.width; t.height = c.height;
  const cx = t.getContext('2d');
  cx.drawImage(c, 0, 0);
  const W = c.width, H = c.height, d = cx.getImageData(0, 0, W, H).data;
  const out = {};
  for (const hex of hexes) {
    const r = parseInt(hex.slice(1, 3), 16), g = parseInt(hex.slice(3, 5), 16), b = parseInt(hex.slice(5, 7), 16);
    const mask = new Uint8Array(W * H);
    let count = 0;
    for (let i = 0; i < W * H; i++) {
      if (Math.abs(d[4*i] - r) <= tol && Math.abs(d[4*i+1] - g) <= tol && Math.abs(d[4*i+2] - b) <= tol) {
        mask[i] = 1; count++;
      }
    }
    const comps = [];
    for (let i = 0; i < W * H; i++) {
      if (mask[i] !== 1) continue;
      const stack = [i]; mask[i] = 2;
      let n = 0, sx = 0, sy = 0;
      while (stack.length) {
        const k = stack.pop(), x = k % W, y = (k - x) / W;
        n++; sx += x + 0.5; sy += y + 0.5;
        for (const [dx, dy] of [[1,0],[-1,0],[0,1],[0,-1]]) {
          const xx = x + dx, yy = y + dy;
          if (xx < 0 || yy < 0 || xx >= W || yy >= H) continue;
          const kk = yy * W + xx;
          if (mask[kk] === 1) { mask[kk] = 2; stack.push(kk); }
        }
      }
      comps.push({n: n, x: sx / n, y: sy / n});
    }
    out[hex] = {count: count, comps: comps};
  }
  return {w: W, h: H, colours: out};
}
"""

# Pixel of a drive-frame point through camera(): independent of the page's own `project`.
PROJ_JS = """
([x, y, z]) => {
  const cam = wind.camera(), W = cam.world, P = cam.projection, V = cam.view;
  const mul = (m, v) => [0,1,2,3].map(r => m[r]*v[0] + m[4+r]*v[1] + m[8+r]*v[2] + m[12+r]*v[3]);
  const q = mul(P, mul(V, mul(W, [x, y, z, 1])));
  return [(q[0]/q[3]*0.5 + 0.5) * cam.width, (1 - (q[1]/q[3]*0.5 + 0.5)) * cam.height];
}
"""
PROJ_MANY = f"(ps) => ps.map(p => ({PROJ_JS})(p))"


class Report:
    """Collects one line per check; `ok` is the exit-code decision."""

    def __init__(self) -> None:
        self.rows: list[tuple[bool, str, str]] = []

    def check(self, name: str, ok: bool, detail: str = "") -> bool:
        ok = bool(ok)
        self.rows.append((ok, name, detail))
        print(f"{'PASS' if ok else 'FAIL'}  {name}" + (f"  [{detail}]" if detail else ""), flush=True)
        return ok

    @property
    def ok(self) -> bool:
        return all(r[0] for r in self.rows)


R = Report()


def guarded(fn):
    """A crash inside one group of checks is a FAIL line, not a silent skip of the rest."""

    def run(*a, **k):
        try:
            return fn(*a, **k)
        except Exception as e:  # noqa: BLE001 - the report must name the failing group
            R.check(f"{fn.__name__} ran to the end", False, f"{type(e).__name__}: {str(e)[:300]}")

    run.__name__ = fn.__name__
    return run


# ---------------------------------------------------------------- expected values, from files


class Data:
    def __init__(self) -> None:
        self.js = json.loads((REPORTS / "help_scenes.json").read_text(encoding="utf-8"))
        self.scenes = [self.js["hook"], self.js["contrast"]]
        self.fps = self.js["fps"]
        self.hoop_x = self.js["hoop_x"]
        self.effect = pd.read_csv(REPORTS / "near_help_effect.csv").set_index("drive_id")
        self.summary = pd.read_csv(REPORTS / "near_help_effect_summary.csv")
        self.readme = (ROOT / "docs" / "archive" / "README_what_does_a_help_take_away.md").read_text(
            encoding="utf-8")
        self._csv: dict[str, pd.DataFrame] = {}

    def csv(self, name: str) -> pd.DataFrame:
        if name not in self._csv:
            self._csv[name] = pd.read_csv(REPORTS / name)
        return self._csv[name]

    def end(self, i: int) -> int:
        return self.scenes[i]["shot_index"]

    def T(self, i: int) -> float:
        return self.end(i) / self.fps

    def xy(self, i: int, f: int) -> np.ndarray:
        return np.array(self.scenes[i]["xy"][f], dtype=float)

    def ball(self, i: int, f: int) -> np.ndarray:
        return np.array(self.scenes[i]["ball"][f], dtype=float)

    def cast(self, i: int) -> list[int]:
        """The players the tags name and the broadcast camera holds (storyboard 20q): the ball
        handler, the helper, the man he left, the shooter and the shooter's nearest defender."""
        r = self.scenes[i]["roles"]
        return list(dict.fromkeys([r["handler"], r["helper"], r["left"], r["shooter"],
                                   r["shooter_def"]]))

    def names(self, i: int) -> dict[str, int]:
        """Each tag's text and its slot, by the storyboard's rule (the first role a slot has in
        the order helper, handler, shooter, shooter's defender, man left names it)."""
        sc, r = self.scenes[i], self.scenes[i]["roles"]
        home = sc["group"] != "committed"
        out: dict[int, str] = {}
        for k, name in ((r["helper"], "stays home" if home else "helper"),
                        (r["handler"], "ball handler"), (r["shooter"], "shooter"),
                        (r["shooter_def"], "his nearest defender"),
                        (r["left"], "his man" if home else "the man he left")):
            out.setdefault(k, name)
        return {v: k for k, v in out.items()}

    def notes(self, i: int) -> dict[str, tuple[list[float], int]]:
        """Figure 2's notes: where each is anchored on the floor and from which frame."""
        sc, r = self.scenes[i], self.scenes[i]["roles"]
        hf, end = sc["help_index"], sc["shot_index"]
        mid = lambda a, b: [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2]  # noqa: E731
        out = {"help": (sc["xy"][hf][r["helper"]], hf), "handler": (sc["xy"][hf][r["handler"]], hf),
               "shot": (mid(sc["xy"][end][r["shooter"]], sc["xy"][end][r["shooter_def"]]), end)}
        if sc["pass_index"] is not None:
            p = sc["pass_index"]
            out["pass"] = (mid(sc["xy"][p][r["handler"]], sc["xy"][p][r["shooter"]]), p)
        return out

    def clock(self, i: int, rate: float) -> tuple[list[float], float]:
        """The broadcast run's profile (20q, 5.3) from the JSON and the written rule: the help's
        centre (the first frame at which the helper has covered half his path to the help frame),
        the kick-out's (the pass's start frame), and `out`, the rate outside the slow windows that
        makes the run last T / rate."""
        sc = self.scenes[i]
        h, n = sc["roles"]["helper"], sc["help_index"]
        path = np.array([f[h] for f in sc["xy"][: n + 1]], dtype=float)
        cum = np.concatenate([[0.0], np.cumsum(np.hypot(*np.diff(path, axis=0).T))])
        centres = [int(np.argmax(cum >= cum[n] / 2)) / self.fps]
        if sc["pass_index"] is not None:
            centres.append(sc["pass_index"] / self.fps)
        lo, hi = rate, 4 * rate
        for _ in range(60):
            mid = (lo + hi) / 2
            lo, hi = (mid, hi) if self.wall(0, self.T(i), centres, mid) > self.T(i) / rate else (lo, mid)
        return centres, (lo + hi) / 2

    @staticmethod
    def rate_at(t: float, centres: list[float], out: float) -> float:
        bump = max((math.cos(math.pi * (t - c) / SLOW_W / 2) ** 2 if abs(t - c) < SLOW_W else 0.0)
                   for c in centres)
        return out - (out - SLOW) * bump

    def wall(self, a: float, b: float, centres: list[float], out: float, n: int = 3000) -> float:
        """Wall seconds the profile takes to play clip seconds a to b."""
        ts = a + (np.arange(n) + 0.5) / n * (b - a)
        return float(np.sum((b - a) / n / np.array([self.rate_at(t, centres, out) for t in ts])))


def pair_match(col: pd.Series, want: str) -> pd.Series:
    if col.dtype == bool:
        return col == (want.lower() == "true")
    try:
        return np.isclose(pd.to_numeric(col, errors="coerce"), float(want), rtol=0, atol=1e-9)
    except ValueError:
        return col.astype(str) == want


def filter_rows(df: pd.DataFrame, expr: str | None) -> pd.DataFrame:
    for part in expr.split(";") if expr else []:
        k, v = part.split("=", 1)
        df = df[pair_match(df[k], v)]
    return df


def source_value(D: Data, e: dict) -> float:
    """What the data attributes of an injected number name, read from the file itself: a JSON
    path, a constant of the package, a CSV cell, or a CSV aggregate (a mean over rows, a count of
    distinct values, the share of the mirror that agrees with the provider)."""
    src, col, row, agg = e["src"], e["col"], e.get("row"), e.get("agg")
    if src.endswith(".json"):
        node = D.js
        for part in col.split("."):
            node = node[int(part)] if isinstance(node, list) else node[part]
        value = float(node)
    elif not src.endswith(".csv"):  # a constant of the shipped package
        value = float(getattr(importlib.import_module(src), col))
    else:
        df = filter_rows(D.csv(src), row)
        if agg == "nunique":
            value = float(df[col].nunique())
        elif agg == "mean":
            value = float(df[col].mean())
        elif agg == "agree":
            value = float(((df["provider_direction"] == "left") == (df[col] == 1)).mean())
        else:
            if len(df) != 1:
                raise ValueError(f"{src} {row}: {len(df)} rows for {col}")
            value = float(df[col].iloc[0])
    return value / D.fps if e.get("per") == "fps" else value


def shown_matches(text: str, value: float, scale: float = 1.0) -> tuple[bool, str]:
    """The visible number equals the value (times its scale) to the precision it is printed with;
    a yes or no is 1 or 0."""
    t = text.replace(NBSP, " ").replace(MINUS, "-").strip()
    if t in ("yes", "no"):
        return (t == "yes") == bool(value), f"{t!r} vs {value}"
    m = re.search(r"[-+]?\d[\d,]*(?:\.(\d+))?", t)
    if not m:
        return False, f"no number in {text!r}"
    shown = float(m.group(0).replace(",", ""))
    dec = len(m.group(1) or "")
    target = value * scale
    return abs(shown - target) <= 0.5 * 10 ** (-dec) + 1e-9, f"{text!r} vs {target:.6g}"


def reading(low: float, high: float, sign: int) -> str:
    """The README's rule, written here again: SUPPORTS if the interval excludes 0 the expected
    way, AGAINST if the other way, OPEN otherwise."""
    if low > 0 or high < 0:
        return "SUPPORTS" if (low > 0) == (sign > 0) else "AGAINST"
    return "OPEN"


# ---------------------------------------------------------------- expected UI, storyboard 5.3


def expect_ui(D: Data, st: dict, u: dict) -> list[str]:
    """Differences between the DOM and the 5.3 table (20q block) for this state."""
    bad: list[str] = []
    sc = D.scenes[st["scene"]]

    def eq(what: str, got, want) -> None:
        if got != want:
            bad.append(f"{what}: {got!r} != {want!r}")

    if st["view"] == "rising":
        eq("caption", u["caption"], "rising to the top-down view")
        for k in ("play", "bcast", "plan", "next"):
            eq(f"{k} disabled", u[k]["disabled"], True)
        eq("scrub disabled", u["scrub"]["disabled"], True)
        return bad
    T = D.T(st["scene"])
    at_end = st["phase"] == "ended" or st["t"] >= T - 1e-6
    eq("play label", u["play"]["text"], "Pause" if st["phase"] == "playing" else ("Replay" if at_end else "Play"))
    eq("bcast pressed", u["bcast"]["pressed"], "true" if st["view"] == "broadcast" else "false")
    eq("plan pressed", u["plan"]["pressed"], "true" if st["view"] == "plan" else "false")
    eq("next label", u["next"]["text"], "Next drive")
    for k in ("play", "bcast", "plan", "next"):
        eq(f"{k} enabled", u[k]["disabled"], False)
    eq("scrub enabled", u["scrub"]["disabled"], False)
    tail = "the broadcast camera, slow motion" if st["view"] == "broadcast" else "from above"
    eq("caption", u["caption"], f"{NAME[sc['kind']]} · {tail}")
    eq("subtitle", u["sub"], SUB_BROADCAST if st["view"] == "broadcast" else SUB_PLAN)
    eq("scrub max", int(u["scrub"]["max"]), D.end(st["scene"]))
    eq("state T", st["T"], T)
    frame = float(u["scrub"]["value"])
    if abs(frame - st["t"] * D.fps) > 1.01:
        bad.append(f"scrub {frame} vs t*fps {st['t'] * D.fps:.2f}")
    vt = re.search(r"t = ([\d.]+) s", u["scrub"]["valuetext"] or "")
    if not vt or abs(float(vt.group(1)) - st["t"]) > 1.0 / D.fps + 0.011:
        bad.append(f"valuetext {u['scrub']['valuetext']!r} vs t {st['t']:.3f}")
    return bad


# ---------------------------------------------------------------- browser helpers


def state(pg) -> dict:
    return pg.evaluate("wind.state()")


def ui(pg) -> dict:
    return pg.evaluate("__ui()")


def snap(pg) -> tuple[dict, dict]:
    """state() and __ui() read in ONE evaluate, so no animation frame can land between them."""
    s, u = pg.evaluate("[wind.state(), __ui()]")
    return s, u


def vis(pg, sel: str) -> bool:
    return pg.evaluate("(s) => __vis(document.querySelector(s))", sel)


def settle(pg) -> None:
    pg.evaluate("new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))")


def wait_view(pg, view: str, timeout_s: float = 15.0) -> None:
    pg.wait_for_function(f"wind.state().view === '{view}'", timeout=timeout_s * 1000)


def go_plan(pg) -> None:
    """Cut to the top-down view through the exposed flight (no clock)."""
    pg.evaluate("wind.flight(1)")
    settle(pg)


def go_broadcast(pg) -> None:
    pg.evaluate("wind.view('broadcast') || wind.flight(0)")
    settle(pg)


def go_scene(pg, i: int) -> None:
    while state(pg)["scene"] != i:
        pg.evaluate("wind.next()")
    pg.evaluate("wind.pause()")


def close(a, b, tol: float) -> bool:
    return bool(np.all(np.abs(np.asarray(a, float) - np.asarray(b, float)) <= tol))


def open_page(browser, target: str, *, width=1440, height=900, reduced=False, init=True):
    ctx = browser.new_context(viewport={"width": width, "height": height}, device_scale_factor=1,
                              reduced_motion="reduce" if reduced else "no-preference")
    if init:
        ctx.add_init_script(INIT_JS)
    pg = ctx.new_page()
    errors: list[str] = []
    pg.on("pageerror", lambda e: errors.append(str(e)))
    pg.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    pg.goto(target, wait_until="load")
    pg.wait_for_function("window.wind && wind.state && document.getElementById('play')", timeout=30000)
    return ctx, pg, errors


def height_of(width: int) -> int:
    return 844 if width < 600 else 1080 if width >= 1920 else 900


# ---------------------------------------------------------------- the check groups


def webgl_alive(pg) -> bool:
    ok = pg.evaluate("""() => { const c = document.createElement('canvas');
                               return !!(c.getContext('webgl2') || c.getContext('webgl')); }""")
    page_gl = pg.evaluate("document.getElementById('court').width > 0 && wind.camera().width > 0")
    return bool(ok and page_gl)


def check_clock(D: Data, clock: list, rate: float) -> None:
    """The natural run's clip time against the wall clock follows the written profile: slow at
    the help and at the kick-out, `out` away from both, T reached T / RATE after the clock starts.
    The expected rates come from the JSON and the rule, never from the page."""
    if not TIMED["on"]:
        R.check("broadcast clock follows the written slow-motion profile", False, SOFTWARE)
        return
    centres, out = D.clock(0, rate)
    w = np.array([s[0] for s in clock]) / 1000
    t = np.array([s[1] for s in clock])
    T = D.T(0)
    if len(t) < 30 or t[-1] < T - 1e-6:
        R.check("broadcast clock: the natural run was sampled to its end", False, f"{len(t)} samples")
        return

    def observed(a: float, b: float) -> float:
        i, j = int(np.argmax(t >= a)), int(np.argmax(t >= b))
        return float((t[j] - t[i]) / (w[j] - w[i]))

    rows, ok = [], True
    for c in centres:
        got, want = observed(c - 0.1, c + 0.1), (0.2 / D.wall(c - 0.1, c + 0.1, centres, out))
        ok &= abs(got - want) <= 0.04 and got < out - 0.15
        rows.append(f"slow at {c:.2f} s: {got:.3f} vs {want:.3f}")
    gaps = [(a + SLOW_W + 0.05, b - SLOW_W - 0.05) for a, b in zip([0.0, *centres], [*centres, T], strict=True)]
    gaps = [g for g in gaps if g[1] - g[0] > 0.3]
    for a, b in gaps:
        got = observed(a, b)
        ok &= abs(got - out) <= 0.04
        rows.append(f"out over {a:.2f}..{b:.2f}: {got:.3f} vs {out:.3f}")
    took = float(w[int(np.argmax(t >= T - 1e-9))] - w[np.flatnonzero(t == 0)[-1]])
    ok &= abs(took - T / rate) <= 0.15
    R.check("broadcast clock follows the written profile: slow at the help and at the kick-out, out"
            " elsewhere, T reached at T / RATE (expected rates from the JSON, not the page)",
            ok and len(centres) == 2, "; ".join(rows) + f"; T after {took:.3f} s vs {T / rate:.2f}")


@guarded
def check_startup(D: Data, p, target: str) -> None:
    """Start-up and frame time (2.6), each in a fresh browser: the first draw on the stage canvas
    and the frame after it, the first `playing`, the frame times while the hook plays at 1440 px."""
    if not TIMED["on"]:
        for name in ("start-up: first stage frame painted", "start-up: playing", "frame time while playing"):
            R.check(name, False, SOFTWARE)
        return
    runs = []
    for _ in range(3):
        browser = p.chromium.launch(args=CHROMIUM_ARGS)
        ctx, pg, _ = open_page(browser, target)
        pg.wait_for_function("wind.state().phase === 'ended' || wind.state().view !== 'broadcast'", timeout=20000)
        runs.append(pg.evaluate(
            """() => { const f = window.__frames, d = [];
               for (let i = 1; i < f.length; i++) d.push(f[i] - f[i - 1]);
               d.sort((a, b) => a - b);
               return {paint: window.__firstPaint, draw: window.__firstDraw, playing: window.__playing,
                       median: d[d.length >> 1], p95: d[Math.floor(d.length * 0.95)], max: d[d.length - 1],
                       n: d.length}; }"""))
        ctx.close()
        browser.close()
    paints = [r["paint"] / 1000 for r in runs]
    plays = [r["playing"] / 1000 for r in runs]
    R.check(f"start-up: first stage frame painted within {FIRST_FRAME_S} s of navigation, three cold loads",
            all(x <= FIRST_FRAME_S for x in paints), ", ".join(f"{x:.2f}" for x in paints) + " s")
    R.check(f"start-up: playing within {PLAYING_S} s of navigation, three cold loads",
            all(x <= PLAYING_S for x in plays), ", ".join(f"{x:.2f}" for x in plays) + " s")
    R.check(f"frame time while playing at 1440 px: median <= {FRAME_MEDIAN_MS} ms, p95 <= {FRAME_P95_MS} ms",
            all(r["median"] <= FRAME_MEDIAN_MS and r["p95"] <= FRAME_P95_MS and r["n"] > 150 for r in runs),
            "; ".join(f"{r['median']:.1f}/{r['p95']:.1f} ms (longest {r['max']:.0f}) over {r['n']} frames"
                      for r in runs))


@guarded
def check_hook(D: Data, browser, target: str) -> None:
    """The natural run from load: opens on the hook in broadcast, plays to the three's release,
    holds, rises, lands in plan, with no click; nothing numeric is shown before the plan."""
    if not TIMED["on"]:
        R.check("natural run: opens, plays, holds, rises and lands in plan with no click", False, SOFTWARE)
        return
    ctx, pg, errors = open_page(browser, target)
    c = pg.evaluate("({RATE: wind.RATE, HOLD: wind.HOLD_S, FLIGHT: wind.FLIGHT_S, FADE: wind.FADE_S, T: wind.T})")
    T = D.T(0)
    R.check("constants: T is the hook's shot frame / fps (the release), read from the JSON",
            abs(c["T"] - T) < 1e-9 and D.scenes[0]["kind"] == "hook", f"T={c['T']} file={T}")
    R.check(f"constants: the hook lasts about {HOOK_WALL_S:g} s of wall time (T / RATE, D3); HOLD_S,"
            " FLIGHT_S, FADE_S inside the storyboard's ranges",
            abs(c["T"] / c["RATE"] - HOOK_WALL_S) <= HOOK_WALL_TOL and 0.3 <= c["HOLD"] <= 0.8
            and c["FLIGHT"] == 1.5 and 0 < c["FADE"] <= 0.5, json.dumps(c))
    log0 = pg.evaluate("window.__log")
    first = next((e for e in log0 if e["s"]["phase"] == "playing"), None)
    boot = log0[: log0.index(first)] if first is not None else log0
    R.check("opens on the hook (scene 0), broadcast: idle at t = 0 until its first frame, then playing",
            first is not None and first["s"]["scene"] == 0 and first["s"]["view"] == "broadcast"
            and all(e["s"]["view"] == "broadcast" and e["s"]["phase"] == "idle" and e["s"]["t"] == 0 for e in boot),
            f"{len(boot)} state(s) before playing" if first else "never playing")
    total = c["T"] / c["RATE"] + c["HOLD"] + c["FLIGHT"] + c["FADE"]
    wait_view(pg, "plan", total + 5)
    pg.wait_for_timeout(int((c["FADE"] + 0.4) * 1000))
    log = pg.evaluate("window.__log")
    clock = pg.evaluate("window.__clock")

    def when(pred):
        return next((e["ts"] for e in log if pred(e["s"])), None)

    t_end = when(lambda s: s["view"] == "broadcast" and s["phase"] == "ended")
    t_rise = when(lambda s: s["view"] == "rising")
    t_plan = when(lambda s: s["view"] == "plan")
    seq = []
    for e in log:
        if e["s"]["phase"] == "idle" and not seq:
            continue
        k = (e["s"]["view"], e["s"]["phase"] if e["s"]["view"] != "rising" else "-")
        if not seq or seq[-1] != k:
            seq.append(k)
    R.check("play -> ended -> rising -> plan with no click",
            [s[0] for s in seq][:4] == ["broadcast", "broadcast", "rising", "plan"]
            and seq[0][1] == "playing" and seq[1][1] == "ended", " > ".join(f"{a}/{b}" for a, b in seq))
    t0 = first["ts"] if first else None
    if t0 and t_end and t_rise and t_plan:
        R.check("timeline: the release at T/RATE, the rise after HOLD_S, plan after FLIGHT_S (observed)",
                abs((t_end - t0) / 1000 - c["T"] / c["RATE"]) < 0.5
                and abs((t_rise - t_end) / 1000 - c["HOLD"]) < 0.25
                and abs((t_plan - t_rise) / 1000 - c["FLIGHT"]) < 0.25,
                f"end {(t_end - t0) / 1000:.2f}s, hold {(t_rise - t_end) / 1000:.2f}s, "
                f"flight {(t_plan - t_rise) / 1000:.2f}s")
    else:
        R.check("timeline: the natural run's end, rise and landing were observed", False)
    check_clock(D, clock, c["RATE"])
    ended = next((e for e in log if e["s"]["view"] == "broadcast" and e["s"]["phase"] == "ended"), None)
    end = D.end(0)
    R.check("ended: t = T and the release is drawn (positions and ball = the JSON's shot frame, scrub at it)",
            bool(ended) and abs(ended["s"]["t"] - T) < 1e-6
            and close(ended["s"]["positions"]["players"], D.xy(0, end), 0.01)
            and close(ended["s"]["positions"]["ball"], D.ball(0, end), 0.01)
            and float(ended["u"]["scrub"]["value"]) == end)
    bad = [f"{e['s']['view']}/{e['s']['phase']}: {b}" for e in log for b in expect_ui(D, e["s"], e["u"])]
    R.check("5.3 label table holds in every state of the natural run (incl. hold and rising)",
            not bad, f"{len(log)} states; " + "; ".join(sorted(set(bad))[:3]))
    before = [e for e in log if e["s"]["view"] != "plan"]
    shown = sorted({d for e in before for d in e["dig"]})
    R.check("nothing numeric outside the plan view: no digit in the hero's visible text and #measure hidden,"
            " in every state of the run before landing",
            len(before) > 3 and not shown and all(e["mh"] and not e["mv"] for e in before),
            f"{len(before)} states; digits seen {shown[:4]}")
    rise = pg.evaluate("window.__rise")
    R.check("rising: positions frozen for the whole flight", len(rise) > 20 and len(set(rise)) == 1,
            f"{len(rise)} samples, {len(set(rise))} distinct")
    landed = [e for e in log if e["s"]["view"] == "plan"]
    R.check("plan: measure shown after landing, orthographic camera",
            bool(landed) and landed[-1]["mv"] and not landed[-1]["mh"]
            and pg.evaluate("wind.camera().type") == "orthographic")
    R.check("no page errors or console errors during the natural run", not errors, "; ".join(errors[:2]))
    ctx.close()

    ctx, pg, _ = open_page(browser, target)
    pg.evaluate("wind.seek(wind.T - 0.2)")
    pg.evaluate("wind.play()")
    wait_view(pg, "rising", 8)
    out = pg.evaluate("""() => { const r = [wind.play(), wind.pause(), wind.seek(0.3), wind.next(),
                                            wind.view('plan'), wind.view('broadcast')];
                                 return {r: r}; }""")
    R.check("clocked rising ignores play/pause/seek/next/view and returns false", out["r"] == [False] * 6,
            json.dumps(out["r"]))
    wait_view(pg, "plan", 5)
    R.check("the flight still lands in plan after the refused calls",
            state(pg)["scene"] == 0 and pg.evaluate("wind.camera().type") == "orthographic")
    ctx.close()


@guarded
def check_transport(D: Data, browser, target: str) -> None:
    ctx, pg, _ = open_page(browser, target)
    c = pg.evaluate("({RATE: wind.RATE, HOLD: wind.HOLD_S, FLIGHT: wind.FLIGHT_S, FADE: wind.FADE_S})")
    sc, T, end = D.scenes[0], D.T(0), D.end(0)
    go_broadcast(pg)
    pg.evaluate("wind.pause()")
    hf = sc["help_index"]
    pg.evaluate(f"wind.seek({hf} / {D.fps})")
    s = state(pg)
    R.check(f"seek({hf / D.fps:g}): all ten players and the ball equal the JSON's frame {hf}, idle",
            close(s["positions"]["players"], D.xy(0, hf), 0.01) and close(s["positions"]["ball"], D.ball(0, hf), 0.01)
            and s["phase"] == "idle")
    s, u = pg.evaluate("(wind.seek(wind.T), [wind.state(), __ui()])")
    R.check("seek(T) draws the release: positions and ball = the shot frame, scrub at it, label Replay",
            close(s["positions"]["players"], D.xy(0, end), 0.01) and close(s["positions"]["ball"], D.ball(0, end), 0.01)
            and abs(s["t"] - T) < 1e-9 and int(u["scrub"]["value"]) == end and u["play"]["text"] == "Replay",
            f"t={s['t']}, scrub {u['scrub']['value']}, {u['play']['text']}")
    pg.evaluate("wind.seek(0.5)")
    mid = (D.xy(0, 12) + D.xy(0, 13)) / 2
    R.check("seek(0.5): positions are the linear interpolation of frames 12 and 13",
            close(state(pg)["positions"]["players"], mid, 0.01))
    pg.evaluate("wind.seek(-3)")
    lo = state(pg)["t"]
    pg.evaluate("wind.seek(99)")
    hi = state(pg)["t"]
    R.check("seek clamps to [0, T]", lo == 0 and abs(hi - T) < 1e-9, f"{lo}, {hi}")
    pg.evaluate("wind.seek(0.2)")
    R.check("play() from idle returns true", pg.evaluate("wind.play()") is True)
    pg.wait_for_timeout(500)
    pg.evaluate("wind.pause()")
    t1 = state(pg)
    pg.wait_for_timeout(400)
    t2 = state(pg)
    R.check("pause: phase idle and t kept while paused",
            TIMED["on"] and t1["phase"] == "idle" and t1["t"] == t2["t"] and t1["t"] > 0.3,
            f"t={t1['t']:.4f} then {t2['t']:.4f}" if TIMED["on"] else SOFTWARE)
    R.check("pause: label reads Play", ui(pg)["play"]["text"] == "Play")
    pg.evaluate("wind.play()")
    t3 = state(pg)
    R.check("play after pause resumes at the same t (no jump)", abs(t3["t"] - t1["t"]) < 0.05 and t3["phase"] == "playing",
            f"{t1['t']:.4f} -> {t3['t']:.4f}")
    R.check("play() while playing is a no-op returning false", pg.evaluate("wind.play()") is False)
    pg.evaluate("wind.pause()")
    go_plan(pg)
    pg.evaluate("wind.seek(0.2); wind.play()")
    pg.evaluate("window.__a = [performance.now(), wind.state().t]")
    pg.wait_for_timeout(600)
    rate = pg.evaluate("(wind.state().t - __a[1]) / ((performance.now() - __a[0]) / 1000)")
    R.check("plan: playback advances at RATE clip-seconds per second", TIMED["on"] and abs(rate - c["RATE"]) < 0.08,
            f"{rate:.3f} vs RATE {c['RATE']}" if TIMED["on"] else SOFTWARE)
    pg.evaluate("wind.pause()")
    for how, call in (("pause", "wind.pause()"), ("seek", "wind.seek(0.5)")):
        go_broadcast(pg)
        pg.evaluate("wind.seek(wind.T - 0.15)")
        pg.evaluate("wind.play()")
        pg.wait_for_function("wind.state().phase === 'ended'", timeout=5000)
        in_hold = state(pg)
        bad = expect_ui(D, in_hold, ui(pg))
        R.check(f"hold ({how} test): ended in broadcast, label table holds", in_hold["view"] == "broadcast" and not bad,
                "; ".join(bad[:2]))
        pg.wait_for_timeout(int(c["HOLD"] * 1000 * 0.4))
        pg.evaluate(call)
        after = state(pg)
        bad = expect_ui(D, after, ui(pg))
        R.check(f"{how} during the hold: stays in broadcast, label table holds", after["view"] == "broadcast" and not bad,
                f"{after['view']}/{after['phase']} t={after['t']:.2f}; " + "; ".join(bad[:2]))
        pg.wait_for_timeout(int((c["HOLD"] + c["FLIGHT"]) * 1000 + 500))
        R.check(f"{how} during the hold cancels the rise (still broadcast, measure hidden)",
                state(pg)["view"] == "broadcast" and not vis(pg, "#measure"))
    pg.evaluate("wind.seek(wind.T)")
    pg.evaluate("wind.play()")
    st = state(pg)
    R.check("play() at t = T restarts the clip at 0, playing", st["phase"] == "playing" and st["t"] < 0.3, f"t={st['t']:.3f}")
    pg.evaluate("wind.pause()")
    pg.evaluate("wind.seek(1.0)")
    R.check("view('plan') from broadcast starts the flight",
            pg.evaluate("wind.view('plan')") is True and state(pg)["view"] == "rising")
    wait_view(pg, "plan", 4)
    R.check("view('plan') in plan is a no-op returning true", pg.evaluate("wind.view('plan')") is True)
    pg.wait_for_timeout(int(c["FADE"] * 1000) + 200)
    t_before = state(pg)["t"]
    ok_b = pg.evaluate("wind.view('broadcast')")
    sb = state(pg)
    R.check("view('broadcast') from plan is a cut: broadcast at once, measure hidden, t kept, idle",
            ok_b is True and sb["view"] == "broadcast" and sb["phase"] == "idle" and sb["t"] == t_before
            and not vis(pg, "#measure") and pg.evaluate("wind.camera().type") == "perspective")
    R.check("view('rising') and unknown names are refused", pg.evaluate("[wind.view('rising'), wind.view('nope')]") == [False, False])
    ctx.close()


NUMBERS_JS = """() => [...document.querySelectorAll('[data-src]')].filter(e => __vis(e)).map(e => ({
  id: e.id, src: e.dataset.src, row: e.dataset.row || null, col: e.dataset.col || null, value: e.dataset.value,
  scale: e.dataset.scale || null, per: e.dataset.per || null, agg: e.dataset.agg || null, text: e.textContent.trim()}))"""


@guarded
def check_scenes(D: Data, browser, target: str) -> None:
    """next() in plan cycles the two drives at their own T; each one's panel, notes and scrubber
    against its files; after switching drives the clip, the ticks and the numbers follow."""
    ctx, pg, _ = open_page(browser, target)
    go_plan(pg)
    pg.wait_for_timeout(400)
    pg.evaluate("wind.seek(wind.T)")
    seen = []
    for k in range(SCENES_N + 1):
        i = k % SCENES_N
        sc = D.scenes[i]
        s, u = snap(pg)
        tag = f"{sc['kind']} ({sc['drive_id']})"
        R.check(f"{tag}: scene, t = its own T (shot frame / fps), idle, plan; positions = the shot frame",
                s["scene"] == i and abs(s["t"] - D.T(i)) < 1e-9 and abs(s["T"] - D.T(i)) < 1e-9
                and s["phase"] == "idle" and s["view"] == "plan"
                and close(s["positions"]["players"], D.xy(i, D.end(i)), 0.01), f"t={s['t']} T={s['T']}")
        bad = expect_ui(D, s, u)
        R.check(f"{tag}: label table holds after next()", not bad, "; ".join(bad[:2]))
        e = D.effect.loc[sc["drive_id"]]
        group = "committed" if sc["group"] == "committed" else "ref"
        panel = pg.evaluate("""() => [...document.querySelectorAll('#drive-table tbody tr')].map(r => ({m: r.dataset.measure,
            cells: [...r.querySelectorAll('[data-src]')].map(x => ({src: x.dataset.src, row: x.dataset.row, col: x.dataset.col,
            value: +x.dataset.value, scale: +(x.dataset.scale || 1), text: x.textContent.trim()}))}))""")
        rows_ok = []
        for r in panel:
            mine, grp = r["cells"]
            row = D.summary[(D.summary.stratum == "all") & (D.summary.measure == r["m"])].iloc[0]
            rows_ok.append(mine["row"] == f"drive_id={sc['drive_id']}" and abs(mine["value"] - e[r["m"]]) < 1e-9
                           and shown_matches(mine["text"], e[r["m"]])[0]
                           and grp["col"] == group and abs(grp["value"] - row[group]) < 1e-9
                           and shown_matches(grp["text"], row[group], grp["scale"])[0])
        R.check(f"{tag}: the panel's passes, seconds, shot clock, three, expected points = near_help_effect.csv"
                " for this drive, beside its group's means in the summary", [r["m"] for r in panel]
                == ["passes", "secs", "clock", "three", "xpts"] and all(rows_ok), str(rows_ok))
        cap = pg.evaluate("""() => [...document.querySelectorAll('#panel-cap [data-src]')].map(x => ({row: x.dataset.row,
            col: x.dataset.col, value: +x.dataset.value, text: x.textContent.trim()}))""")
        share = "three" if sc["kind"] == "hook" else "rim"
        want = D.summary[(D.summary.stratum == "all") & (D.summary.measure == share)].iloc[0]
        R.check(f"{tag}: captioned with its group's share ({share}, near_help_effect_summary.csv), first",
                bool(cap) and cap[0]["row"] == f"stratum=all;measure={share}" and cap[0]["col"] == group
                and abs(cap[0]["value"] - want[group]) < 1e-9 and shown_matches(cap[0]["text"], want[group], 100)[0],
                json.dumps(cap[:1]))
        notes = pg.evaluate("""() => Object.fromEntries([...document.querySelectorAll('#tags .tag[data-note]')]
            .filter(n => __vis(n)).map(n => { const q = n.querySelector('[data-src]');
              return [n.dataset.note, {text: n.textContent.trim(), value: q ? +q.dataset.value : null,
                                       col: q ? q.dataset.col : null, src: q ? q.dataset.src : null}]; }))""")
        shot = notes.get("shot", {})
        R.check(f"{tag}: the distance label at the shot = near_help_effect.csv open for this drive, shown"
                " to one decimal; the help notes at its help frame; the kick-out note iff a pass",
                shot.get("src") == "near_help_effect.csv" and abs(shot.get("value", -1) - e["open"]) < 1e-9
                and shown_matches(shot["text"].split(":")[1], e["open"])[0]
                and set(notes) == {"help", "handler", "shot"} | ({"pass"} if sc["pass_index"] is not None else set())
                and abs(notes["help"]["value"] - sc["help_index"] / D.fps) < 1e-9,
                json.dumps(notes)[:300])
        ticks = pg.evaluate("[...document.querySelectorAll('#ticks .tick-label')].map(e => [+e.dataset.frame, e.textContent])")
        R.check(f"{tag}: the scrubber's ticks at the help, the kick-out and the shot frames, named without a number",
                [f for f, _ in ticks] == [f for f in (sc["help_index"], sc["pass_index"], D.end(i)) if f is not None]
                and not any(re.search(r"\d", t) for _, t in ticks), str(ticks))
        seen.append((s["scene"], json.dumps(panel), u["caption"]))
        if k < SCENES_N:
            R.check(f"{tag}: next() returns true", pg.evaluate("wind.next()") is True)
    R.check("next() cycles 0, 1, 0 and the captions and panels differ between the drives",
            [x[0] for x in seen] == [0, 1, 0] and seen[0][1] != seen[1][1] and seen[0][2] != seen[1][2]
            and seen[0][1:] == seen[2][1:])
    # the notes follow t: before the help frame none, from it the help notes, at the shot all
    sc = D.scenes[0]
    shown = []
    for f in (0, sc["help_index"] - 1, sc["help_index"], sc["pass_index"], D.end(0) - 1, D.end(0)):
        pg.evaluate(f"wind.seek({f} / {D.fps})")
        shown.append(sorted(pg.evaluate("[...document.querySelectorAll('#tags .tag[data-note]')].filter(n => __vis(n)).map(n => n.dataset.note)")))
    R.check("plan: figure 2's notes appear as the clip reaches them (none, none, help, + kick-out, same, + shot)",
            shown == [[], [], ["handler", "help"], ["handler", "help", "pass"], ["handler", "help", "pass"],
                      ["handler", "help", "pass", "shot"]], str(shown))
    # next() in broadcast: the next drive's hook, from 0, at its own T
    go_broadcast(pg)
    pg.evaluate("wind.pause()")
    before = state(pg)["scene"]
    s, u = pg.evaluate("(wind.next(), [wind.state(), __ui()])")
    bad = expect_ui(D, s, u)
    j = (before + 1) % SCENES_N
    R.check("next() in broadcast: the other drive from t = 0, playing, its own T and scrubber, label table holds",
            s["scene"] == j and s["phase"] == "playing" and s["t"] < 0.3 and abs(s["T"] - D.T(j)) < 1e-9 and not bad,
            f"{s['view']}/{s['phase']} t={s['t']:.2f} T={s['T']}; " + "; ".join(bad[:2]))
    if TIMED["on"]:
        pg.wait_for_function("wind.state().view === 'plan'", timeout=(D.T(j) / 0.5 + 6) * 1000)
        s = state(pg)
        R.check("after switching drives the run ends at that drive's release and rises (T of the drive, not the hook's)",
                s["scene"] == j and abs(s["t"] - D.T(j)) < 1e-9
                and close(s["positions"]["players"], D.xy(j, D.end(j)), 0.01))
    ctx.close()


@guarded
def check_camera(D: Data, browser, target: str) -> None:
    ctx, pg, _ = open_page(browser, target)
    hoop = [D.hoop_x, 0.0, 0.0]
    go_plan(pg)
    pg.wait_for_timeout(600)
    R.check("plan: camera().type is orthographic, measure visible",
            pg.evaluate("wind.camera().type") == "orthographic" and vis(pg, "#measure") and vis(pg, "#drive-table"))
    hf = D.scenes[0]["help_index"]
    pg.evaluate(f"wind.seek({hf} / {D.fps})")
    settle(pg)
    roles = D.scenes[0]["roles"]
    colours = pg.evaluate("wind.colours")
    for name, hexv, slot in (("helper (orange)", colours["tokens"]["helper"], roles["helper"]),
                             ("shooter (blue)", colours["tokens"]["shooter"], roles["shooter"])):
        true_xy = D.xy(0, hf)[slot]
        near = pg.evaluate(PROJ_JS, [float(true_xy[0]), float(true_xy[1]), 0.15])
        comps = [c for c in pg.evaluate(SCAN_JS, [[hexv], 10])["colours"][hexv]["comps"] if c["n"] >= 40]
        comp = min(comps, key=lambda c: math.hypot(c["x"] - near[0], c["y"] - near[1]), default=None)
        if comp is None:
            R.check(f"top-down true: {name} blob found in the canvas pixels", False, "no blob")
            continue
        got = pg.evaluate("([x, y]) => wind.unproject(x, y)", [comp["x"], comp["y"]])
        err = float(np.hypot(got[0] - true_xy[0], got[1] - true_xy[1]))
        R.check(f"top-down true: {name} pixel centroid through unproject within 0.1 ft of the JSON's frame {hf}",
                err <= 0.1, f"{err:.3f} ft, blob {comp['n']} px")
    pg.evaluate("wind.seek(wind.T)")
    settle(pg)
    tr = colours["trails"]
    keys = ["handler", "helper", "shooter"]
    plan_scan = pg.evaluate(SCAN_JS, [[tr[k] for k in keys], 4])["colours"]
    go_broadcast(pg)
    pg.evaluate("wind.seek(wind.T)")
    settle(pg)
    R.check("broadcast: perspective camera, #measure hidden, no note shown",
            pg.evaluate("wind.camera().type") == "perspective" and pg.evaluate("document.getElementById('measure').hidden")
            and not pg.evaluate("[...document.querySelectorAll('#tags .tag[data-note]')].some(n => __vis(n))"))
    bc_scan = pg.evaluate(SCAN_JS, [[tr[k] for k in keys], 4])["colours"]
    for k in keys:
        p, b = plan_scan[tr[k]]["count"], bc_scan[tr[k]]["count"]
        R.check(f"trail colour {k} {tr[k]}: many pixels in plan, almost none in broadcast",
                p >= 150 and b <= max(30, 0.05 * p), f"plan {p}, broadcast {b}")
    pg.evaluate("wind.flight(0)")
    settle(pg)
    s0 = state(pg)
    R.check("flight(0): broadcast, perspective camera", s0["view"] == "broadcast" and pg.evaluate("wind.camera().type") == "perspective")
    res = []
    for p in (0.25, 0.5, 0.75, 0.999):
        pg.evaluate(f"wind.flight({p})")
        settle(pg)
        s = state(pg)
        res.append((p, s["view"], s["positions"] == s0["positions"], not vis(pg, "#measure")))
    R.check("flight(p) for p in (0.25, 0.5, 0.75, 0.999): rising, positions frozen, #measure hidden",
            all(r[1] == "rising" and r[2] and r[3] for r in res), str(res))
    pg.evaluate("wind.flight(0.999)")
    settle(pg)
    a = pg.evaluate(PROJ_JS, hoop)
    pg.evaluate("wind.flight(1)")
    settle(pg)
    b = pg.evaluate(PROJ_JS, hoop)
    sw = float(math.hypot(a[0] - b[0], a[1] - b[1]))
    R.check("swap at flight(0.999) vs flight(1): hoop screen position differs by under 1 px", sw < 1.0, f"{sw:.3f} px")
    R.check("flight(1): plan, orthographic, #measure visible at once",
            state(pg)["view"] == "plan" and pg.evaluate("wind.camera().type") == "orthographic" and vis(pg, "#measure"))
    pg.evaluate("wind.flight(0.5)")
    out = pg.evaluate("""() => { const a = JSON.stringify(wind.state()), u = JSON.stringify(__ui());
          const r = [wind.play(), wind.pause(), wind.seek(0.2), wind.next(), wind.view('plan'), wind.view('broadcast')];
          return {r: r, same: JSON.stringify(wind.state()) === a, ui: JSON.stringify(__ui()) === u}; }""")
    R.check("rising (flight(0.5)) ignores play, pause, seek, next, view: all false, state and UI unchanged",
            out["r"] == [False] * 6 and out["same"] and out["ui"], json.dumps(out))
    bad = expect_ui(D, *snap(pg))
    R.check("rising: label table (buttons and scrubber disabled, caption)", not bad, "; ".join(bad[:3]))
    ctx.close()


@guarded
def check_pale(D: Data, browser, target: str) -> None:
    """D2: on every frame of both drives the players drawn pale are exactly the ones the JSON says
    the provider did not detect (read back off their kits), and no story player is ever pale."""
    ctx, pg, _ = open_page(browser, target)
    go_broadcast(pg)
    wrong, story_pale, frames, pale_frames = [], 0, 0, 0
    for i in range(SCENES_N):
        go_scene(pg, i)
        sc = D.scenes[i]
        got = pg.evaluate(f"""() => {{ const out = [];
            for (let f = 0; f <= {D.end(i)}; f++) {{ wind.seek(f / {D.fps}); out.push(wind.state().pale); }}
            return out; }}""")
        for f, pale in enumerate(got):
            want = [k for k in range(10) if not sc["detected"][f][k]]
            frames += 1
            pale_frames += bool(want)
            story_pale += any(k in sc["roles"]["story"] for k in pale)
            if sorted(pale) != want:
                wrong.append(f"{sc['kind']} f{f}: {pale} vs {want}")
    R.check("D2: on every frame the players drawn pale are the ones the JSON marks undetected; the story"
            " players never", frames == D.end(0) + D.end(1) + 2 and not wrong and story_pale == 0 and pale_frames > 0,
            f"{frames} frames, {pale_frames} with someone pale; wrong {len(wrong)} {wrong[:3]}")
    ctx.close()


@guarded
def check_numbers(D: Data, browser, target: str) -> None:
    """Every number on the page in plan: its data attributes name a file value and the DOM shows
    it; every digit shown sits inside such a number (or code, or a name that is not a measure);
    the README's paragraphs print only numbers the README prints; its phrases are on screen."""
    ctx, pg, _ = open_page(browser, target)
    go_plan(pg)
    pg.wait_for_timeout(500)
    total = bad_src = bad_show = unverified = 0
    problems: list[str] = []
    done: set[tuple] = set()
    loose_all: list[str] = []
    for _ in range(SCENES_N):
        pg.evaluate("wind.seek(wind.T)")
        settle(pg)
        for e in pg.evaluate(NUMBERS_JS):
            key = (e["src"], e["row"], e["col"], e["value"], e["text"])
            if key in done:
                continue
            done.add(key)
            total += 1
            try:
                want = source_value(D, e)
            except (KeyError, ValueError, IndexError, TypeError, AttributeError) as exc:
                unverified += 1
                problems.append(f"unverified {e['src']} {e['row']} {e['col']}: {exc}")
                continue
            if abs(float(e["value"]) - want) > 1e-6 * max(1.0, abs(want)):
                bad_src += 1
                problems.append(f"{e['src']} {e['row']} {e['col']}: data-value {e['value']} != file {want}")
            ok, why = shown_matches(e["text"], want, float(e["scale"] or 1))
            if not ok:
                bad_show += 1
                problems.append(f"shown {e['src']} {e['col']}: {why}")
        loose_all += pg.evaluate("""() => { const out = [];
            const w = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
            for (let n = w.nextNode(); n; n = w.nextNode()) {
              const p = n.parentElement;
              if (!/[0-9]/.test(n.textContent) || !p || p.closest('script, style') || !__vis(p)) continue;
              if (p.closest('[data-src], code, pre, .nm')) continue;
              out.push((p.id || p.tagName) + ': ' + n.textContent.trim().slice(0, 50));
            }
            return out; }""")
        pg.evaluate("wind.next()")
    R.check("every injected number: data-value equals the file value its data attributes name", bad_src == 0,
            f"{total} distinct numbers over both drives, {bad_src} differ; "
            + "; ".join(p for p in problems if "data-value" in p)[:300])
    R.check("every injected number: the digits on screen equal that value at the printed precision", bad_show == 0,
            f"{bad_show} differ; " + "; ".join(p for p in problems if p.startswith("shown"))[:300])
    R.check("every injected number: a verification rule exists for each", unverified == 0,
            "; ".join(p for p in problems if p.startswith("unverified"))[:300])
    R.check("no typed number: every digit on screen in plan is inside a number that names its file (or code,"
            " or a name that is no measure: a licence, a release, a date)", total >= 80 and not loose_all,
            f"{total} numbers; loose digits {sorted(set(loose_all))[:4]}")
    readme_nums = set(re.findall(r"\d+(?:\.\d+)?", D.readme))
    said = pg.evaluate("[...document.querySelectorAll('.readme')].map(e => e.innerText)")
    alien = sorted({t for s in said for t in re.findall(r"\d+(?:\.\d+)?", s.replace(NBSP, " ").replace(MINUS, "-"))}
                   - readme_nums)
    R.check("the README's paragraphs on the page print only numbers the README prints", len(said) >= 8 and not alien,
            f"{len(said)} paragraphs; not in the README: {alien[:6]}")
    text = pg.evaluate("document.body.innerText").replace(NBSP, " ")
    missing = [p for p in PAGE_PHRASES if p not in text]
    R.check(f"the README's phrases, all {len(PAGE_PHRASES)} of PAGE_PHRASES, are on screen verbatim in plan",
            not missing, f"missing {missing[:3]}")
    ctx.close()


@guarded
def check_chain(D: Data, browser, target: str) -> None:
    """The coach's chain: each link's reading recomputed here from its CSV interval, its estimate
    written as chain_links writes it from the CSV, its dot and interval the CSV's, its words."""
    ctx, pg, _ = open_page(browser, target)
    go_plan(pg)
    pg.wait_for_timeout(400)
    rows = pg.evaluate("""() => [...document.querySelectorAll('#chain > li')].map(li => ({m: li.dataset.measure,
        reading: li.dataset.reading, est: li.querySelector('.est').textContent.trim(),
        dot: +li.querySelector('.est-dot').dataset.value, low: +li.querySelector('line.ci').dataset.low,
        high: +li.querySelector('line.ci').dataset.high, words: li.querySelector('.words b').textContent.trim(),
        verdict: li.querySelector('.verdict').textContent.trim(), vis: __vis(li)}))""")
    bad = []
    for r, (measure, _, scale, _, sign, _, words, _, dec, suffix) in zip(rows, CHAIN, strict=False):
        row = D.summary[(D.summary.stratum == "all") & (D.summary.measure == measure)].iloc[0]
        state = reading(row["ci_low"], row["ci_high"], sign)
        k = ("SUPPORTS", "OPEN", "AGAINST").index(state)
        est = estimate_text(row["diff"] * scale, row["ci_low"] * scale, row["ci_high"] * scale, dec, suffix)
        checks = {"measure": r["m"] == measure, "reading": r["reading"] == state,
                  "estimate": r["est"].replace(MINUS, "-").replace(NBSP, " ") == est,
                  "dot": abs(r["dot"] - row["diff"] * scale) < 1e-9,
                  "interval": abs(r["low"] - row["ci_low"] * scale) < 1e-9 and abs(r["high"] - row["ci_high"] * scale) < 1e-9,
                  "words": r["words"] == words[k] and r["verdict"] == VERDICT[k], "shown": r["vis"]}
        bad += [f"{measure} {name}" for name, ok in checks.items() if not ok]
    R.check("the chain: five links in the coach's order, each reading recomputed from its CSV interval,"
            " estimate, dot, interval and words as the CSV and chain_links give them",
            len(rows) == len(CHAIN) and not bad, f"{len(rows)} rows; wrong: {bad[:4]}")
    readings = pg.evaluate("Object.fromEntries([...document.querySelectorAll('#result .rd')].map(e => [e.dataset.measure, e.textContent]))")
    want = {m: reading(*D.summary[(D.summary.stratum == "all") & (D.summary.measure == m)].iloc[0][["ci_low", "ci_high"]], s)
            for m, s in (("passes", 1), ("secs", 1), ("clock", -1))}
    R.check("the result's readings (passes, seconds, shot clock) are the ones the intervals give", readings == want,
            f"{readings} vs {want}")
    ctx.close()


@guarded
def check_reduced_motion(D: Data, browser, target: str) -> None:
    ctx, pg, errors = open_page(browser, target, reduced=True)
    T = D.T(0)
    s = state(pg)
    R.check("reduced motion: opens on the hook, plan, idle, t = T",
            s["scene"] == 0 and s["view"] == "plan" and s["phase"] == "idle" and abs(s["t"] - T) < 1e-9,
            f"{s['view']}/{s['phase']} t={s['t']}")
    R.check("reduced motion: #measure shown, orthographic camera, label table holds",
            vis(pg, "#measure") and vis(pg, "#drive-table") and pg.evaluate("wind.camera().type") == "orthographic"
            and not expect_ui(D, s, ui(pg)))
    pg.wait_for_timeout(1200)
    s2 = state(pg)
    R.check("reduced motion: nothing autoplays (t, phase, view unchanged after 1.2 s)",
            s2["t"] == s["t"] and s2["phase"] == "idle" and s2["view"] == "plan")
    pg.evaluate("window.__log.length = 0; window.__rise.length = 0")
    r1 = pg.evaluate("wind.view('broadcast')")
    s3 = state(pg)
    R.check("reduced motion: view('broadcast') is a cut, idle, t kept, measure hidden",
            r1 is True and s3["view"] == "broadcast" and s3["phase"] == "idle" and s3["t"] == s["t"] and not vis(pg, "#measure"))
    r2 = pg.evaluate("wind.view('plan')")
    seen = [state(pg)["view"]]
    for _ in range(25):
        pg.wait_for_timeout(20)
        seen.append(state(pg)["view"])
    log_views = pg.evaluate("window.__log.map(e => e.s.view)")
    R.check("reduced motion: view('plan') lands in plan with no rising in any sample",
            r2 is True and seen[-1] == "plan" and "rising" not in seen and "rising" not in log_views
            and len(pg.evaluate("window.__rise")) == 0, f"samples {sorted(set(seen))}")
    pg.evaluate("wind.view('broadcast')")
    n0 = state(pg)["scene"]
    pg.evaluate("wind.next()")
    s4 = state(pg)
    pg.wait_for_timeout(700)
    s5 = state(pg)
    R.check("reduced motion: next() in broadcast draws t = 0 and does not autoplay",
            s4["scene"] == (n0 + 1) % SCENES_N and s4["t"] == 0 and s4["phase"] == "idle" and s5["t"] == 0
            and s5["phase"] == "idle", f"{s4['phase']} t={s4['t']} then t={s5['t']}")
    R.check("reduced motion: no page errors", not errors, "; ".join(errors[:2]))
    ctx.close()


OVER_JS = """() => { const c = document.getElementById('court').getBoundingClientRect();
    return [...document.querySelectorAll('.top, .controls')].map(e => { const b = e.getBoundingClientRect();
      return [b.left - c.left, b.top - c.top, b.right - c.left, b.bottom - c.top]; }); }"""


@guarded
def check_framing(D: Data, browser, target: str, width: int) -> None:
    """The broadcast frame (2.3): on every frame of both drives the cast (feet and heads), the ball
    and the hoop inside the canvas and clear of the overlays, at most 10 % of the canvas below the
    lowest of them; and the kick-out framed: the passer, the shooter and the ball from the pass to
    the release."""
    ctx, pg, _ = open_page(browser, target, width=width, height=height_of(width))
    out, covered, tags_under, frames_seen, kick = [], [], 0, 0, []
    for i in range(SCENES_N):
        go_broadcast(pg)
        go_scene(pg, i)
        cam = pg.evaluate("wind.camera()")
        W, H = cam["width"], cam["height"]
        over = [k for k in pg.evaluate(OVER_JS) if k[2] > 0 and k[0] < W and k[3] > 0 and k[1] < H]
        worst, outside, room, hoop_ok = 1e9, 0, 0.0, True
        story, sc = D.cast(i), D.scenes[i]
        r = sc["roles"]
        for f in range(D.end(i) + 1):
            pg.evaluate(f"wind.seek({f} / {D.fps})")
            xy, b = D.xy(i, f), D.ball(i, f)
            pts = [[float(xy[k][0]), float(xy[k][1]), z] for k in story for z in (0.0, HEAD_FT)]
            pts += [[float(b[0]), float(b[1]), max(float(b[2]), 0.0)], [D.hoop_x, 0.0, 0.0], [D.hoop_x, 0.0, RIM_FT]]
            frames_seen += 1
            px = pg.evaluate(PROJ_MANY, pts)
            for x, y in px:
                outside += not (0 <= x <= W and 0 <= y <= H)
                worst = min(worst, x, W - x, y, H - y)
                if any(k[0] <= x <= k[2] and k[1] <= y <= k[3] for k in over):
                    covered.append(f"s{i} f{f}")
            for t in pg.evaluate("""() => { const c = document.getElementById('court').getBoundingClientRect();
                    return [...document.querySelectorAll('#tags .tag')].filter(e => __vis(e)).map(e => { const b = e.getBoundingClientRect();
                      return [b.left - c.left, b.top - c.top, b.right - c.left, b.bottom - c.top]; }); }"""):
                tags_under += any(min(t[2], k[2]) - max(t[0], k[0]) > 1 and min(t[3], k[3]) - max(t[1], k[1]) > 1 for k in over)
            low = [[float(xy[k][0]), float(xy[k][1]), 0.0] for k in story]
            low += [[D.hoop_x, 0.0, 0.0], [float(b[0]), float(b[1]), max(float(b[2]), BALL_R_FT)]]
            bottom = max(q[1] for q in pg.evaluate(PROJ_MANY, low))
            room = max(room, (H - bottom) / H)
            hx, hy = pg.evaluate(PROJ_JS, [D.hoop_x, 0.0, 0.0])
            hoop_ok = hoop_ok and hy >= 0.6 * H and abs(hx - W / 2) <= 0.15 * W
            if sc["pass_index"] is not None and f >= sc["pass_index"]:
                held = [[float(xy[k][0]), float(xy[k][1]), z] for k in (r["handler"], r["shooter"]) for z in (0.0, HEAD_FT)]
                held.append([float(b[0]), float(b[1]), max(float(b[2]), 0.0)])
                for x, y in pg.evaluate(PROJ_MANY, held):
                    kick.append(0 <= x <= W and 0 <= y <= H and not any(k[0] <= x <= k[2] and k[1] <= y <= k[3] for k in over))
        out.append((i, outside, round(worst, 1), hoop_ok, round(room, 3)))
    R.check(f"framing at {width}px: the cast (feet and heads), the ball and the hoop inside the canvas on every"
            " frame of both drives in broadcast; at most 10 % of the canvas below the lowest; hoop in the"
            " bottom 40 % and within 15 % of centre", all(o[1] == 0 and o[3] and o[4] <= 0.10 for o in out), str(out))
    R.check(f"broadcast framing of the kick-out at {width}px: the passer, the shooter (feet and heads) and the"
            " ball inside the canvas and clear of the overlays from the pass to the release",
            bool(kick) and all(kick), f"{sum(kick)}/{len(kick)} points held")
    R.check(f"overlays at {width}px: the title band and the controls cover none of the cast, the ball, the"
            " hoop or a tag on any frame of both drives in broadcast",
            frames_seen == D.end(0) + D.end(1) + 2 and not covered and tags_under == 0,
            f"{frames_seen} frames; points under an overlay {len(covered)} {covered[:4]}; tags under one {tags_under}")
    ctx.close()


TAGS_JS = """
([headZ, ball, ballZ, rBall, pts]) => {
  const cam = wind.camera(), W = cam.world, P = cam.projection, V = cam.view;
  const mul = (m, v) => [0,1,2,3].map(r => m[r]*v[0] + m[4+r]*v[1] + m[8+r]*v[2] + m[12+r]*v[3]);
  const prj = ([x, y, z]) => { const q = mul(P, mul(V, mul(W, [x, y, z, 1])));
    return [(q[0]/q[3]*0.5 + 0.5) * cam.width, (1 - (q[1]/q[3]*0.5 + 0.5)) * cam.height]; };
  const box = document.getElementById('stage').getBoundingClientRect();
  const lines = [...document.querySelectorAll('#tags line[data-tag]')];
  const tags = [...document.querySelectorAll('#tags .tag')].filter(e => __vis(e)).map(e => {
    const b = e.getBoundingClientRect(), text = e.dataset.note || e.textContent.trim();
    const line = lines.find(l => l.dataset.tag === text);
    return {text, note: !!e.dataset.note, x: b.left - box.left, y: b.top - box.top, w: b.width, h: b.height,
            anchor: line ? [line.x2.baseVal.value, line.y2.baseVal.value] : null};
  });
  const bc = prj([ball[0], ball[1], ballZ]), be = prj([ball[0], ball[1] + rBall, ballZ]);
  return {tags, heads: pts.map(p => prj([p[0], p[1], headZ])), floor: pts.map(p => prj([p[0], p[1], 0])),
          prj: null, ball: [bc[0], bc[1], Math.hypot(be[0] - bc[0], be[1] - bc[1])]};
}
"""


@guarded
def check_tags(D: Data, browser, target: str, width: int) -> None:
    """The tag rule (2.2, 20q): on every frame of both drives, in broadcast and in plan, each cast
    tag's anchor is nearer to its own player's head than to any other's; each of figure 2's notes
    (plan) is anchored where its event lies; no two boxes overlap; none covers the ball."""
    ctx, pg, _ = open_page(browser, target, width=width, height=height_of(width))
    wrong, overlaps, on_ball, missing, frames, worst = [], 0, 0, 0, 0, 1e9
    for view in ("broadcast", "plan"):
        for i in range(SCENES_N):
            (go_broadcast if view == "broadcast" else go_plan)(pg)
            go_scene(pg, i)
            owner, notes = D.names(i), D.notes(i)
            plan = view == "plan"
            for f in range(D.end(i) + 1):
                pg.evaluate(f"wind.seek({f} / {D.fps})")
                b = D.ball(i, f)
                got = pg.evaluate(TAGS_JS, [TOKEN_TOP_FT if plan else HEAD_FT, [float(b[0]), float(b[1])],
                                            0.0 if plan else max(float(b[2]), BALL_R_FT), BALL_R_FT, D.xy(i, f).tolist()])
                frames += 1
                tags, heads, ball = got["tags"], got["heads"], got["ball"]
                want_notes = {n for n, (_, f0) in notes.items() if plan and f >= f0}
                if ({t["text"] for t in tags if not t["note"]} != set(owner)
                        or {t["text"] for t in tags if t["note"]} != want_notes
                        or any(t["anchor"] is None for t in tags)):
                    missing += 1
                    continue
                for t in tags:
                    if t["note"]:
                        x, y = pg.evaluate(PROJ_JS, [*map(float, notes[t["text"]][0]), 0.0])
                        if math.hypot(t["anchor"][0] - x, t["anchor"][1] - y) > 1.5:
                            wrong.append(f"{view} s{i} f{f} note {t['text']}")
                    else:
                        d = [math.hypot(t["anchor"][0] - hx, t["anchor"][1] - hy) for hx, hy in heads]
                        own = owner[t["text"]]
                        other = min(v for k, v in enumerate(d) if k != own)
                        worst = min(worst, other - d[own])
                        if not d[own] < other:
                            wrong.append(f"{view} s{i} f{f} {t['text']!r}")
                    cx = min(max(ball[0], t["x"]), t["x"] + t["w"])
                    cy = min(max(ball[1], t["y"]), t["y"] + t["h"])
                    on_ball += math.hypot(cx - ball[0], cy - ball[1]) < ball[2]
                for j in range(len(tags)):
                    for k in range(j + 1, len(tags)):
                        a, q = tags[j], tags[k]
                        overlaps += (a["x"] < q["x"] + q["w"] and q["x"] < a["x"] + a["w"]
                                     and a["y"] < q["y"] + q["h"] and q["y"] < a["y"] + a["h"])
    R.check(f"tags at {width}px, broadcast and plan, every frame of both drives: each anchor at its own"
            " player's head (or its note's point), no two boxes overlap, none covers the ball",
            not wrong and not overlaps and not on_ball and not missing and frames == 2 * (D.end(0) + D.end(1) + 2),
            f"{frames} frames; wrong {len(wrong)} {wrong[:3]}; overlaps {overlaps}; on the ball {on_ball};"
            f" frames with the wrong set of tags {missing}; closest call {worst:.1f} px")
    ctx.close()


TARGET_PX = 44  # the owner's touch-target floor (2026-10-30, fix 5)
LAYOUT_JS = """() => { const de = document.documentElement, b = document.body;
  const box = (e) => e ? e.getBoundingClientRect().toJSON() : null;
  const r = (id) => box(document.getElementById(id));
  const small = [...document.querySelectorAll('main p, main li, p, li, summary, td, th, p code, li code')]
    .filter(e => e.textContent.trim().length > 0 && !e.closest('svg') && __vis(e))
    .map(e => [parseFloat(getComputedStyle(e).fontSize), e.id || e.tagName, e.textContent.trim().slice(0, 30),
               (e.tagName === 'CODE' ? e.closest('p, li') : e).textContent.trim().length])
    .filter(x => x[0] < (x[3] >= 60 ? 16 : 12));
  const targets = [...document.querySelectorAll('a, button, input, summary, select, [role=button]')].filter(__vis)
    .map(e => { const q = e.getBoundingClientRect();
      return [e.id || e.tagName.toLowerCase() + ':' + e.textContent.trim().slice(0, 20), +q.width.toFixed(1), +q.height.toFixed(1)]; });
  const h1 = document.querySelector('h1');
  const tbl = document.getElementById('panel-table');
  return {iw: innerWidth, ih: innerHeight, sw: Math.max(de.scrollWidth, b.scrollWidth), body: parseFloat(getComputedStyle(b).fontSize),
          court: r('court'), small, controls: ['play', 'view-broadcast', 'view-plan', 'next', 'scrub'].map(r), targets,
          top: box(document.querySelector('.top')), ctrl: box(document.querySelector('.controls')),
          play: r('play'), drawn: r('drawn'), panel: r('panel'), overlays: [...document.querySelectorAll('.top, .controls')].map(box),
          table: box(document.getElementById('drive-table')), clip: tbl ? tbl.scrollHeight > document.getElementById('panel').clientHeight : null,
          fade: parseFloat(getComputedStyle(document.getElementById('measure')).opacity),
          h1: {h: h1.getBoundingClientRect().height, lh: parseFloat(getComputedStyle(h1).lineHeight), sw: h1.scrollWidth, cw: h1.clientWidth},
          tags: [...document.querySelectorAll('#tags .tag')].filter(__vis).map(box),
          ticks: [...document.querySelectorAll('#ticks .tick-label')].map(box)}; }"""


def inside(a: dict, b: dict, tol: float = 0.5) -> bool:
    return (a["left"] >= b["left"] - tol and a["right"] <= b["right"] + tol
            and a["top"] >= b["top"] - tol and a["bottom"] <= b["bottom"] + tol)


def meets(a: dict, b: dict) -> bool:
    return (min(a["right"], b["right"]) - max(a["left"], b["left"]) > 1
            and min(a["bottom"], b["bottom"]) - max(a["top"], b["top"]) > 1)


def plan_clear(pg, m: dict) -> tuple[bool, str]:
    """In plan, at scroll 0: the drive's panel on screen and whole (nothing cut off), the ten
    tokens on the canvas and on screen, and neither the panel nor the overlays cover a token or a
    tag."""
    view = {"left": 0, "top": 0, "right": m["iw"], "bottom": m["ih"]}
    players = state(pg)["positions"]["players"]
    c = m["court"]
    toks = [(c["left"] + x, c["top"] + y) for x, y in pg.evaluate(PROJ_MANY, [[x, y, 0.0] for x, y in players])]
    covers = [k for k in [m["panel"], *m["overlays"]] if k and meets(k, c)]
    on = [p for p in toks if c["left"] <= p[0] <= c["right"] and c["top"] <= p[1] <= c["bottom"]
          and 0 <= p[0] <= m["iw"] and 0 <= p[1] <= m["ih"]]
    hidden = [p for p in toks for k in covers if k["left"] - 6 <= p[0] <= k["right"] + 6 and k["top"] - 6 <= p[1] <= k["bottom"] + 6]
    tag_hit = sum(meets(t, k) for t in m["tags"] for k in covers)
    t = m["table"]
    ok = (t is not None and inside(t, view) and inside(t, m["panel"], 1) and not m["clip"] and m["fade"] >= 0.999
          and len(on) == 10 and not hidden and tag_hit == 0)
    return ok, (f"table {t['left']:.0f}..{t['right']:.0f} x {t['top']:.0f}..{t['bottom']:.0f} in panel"
                f" {m['panel']['top']:.0f}..{m['panel']['bottom']:.0f}, clipped {m['clip']}" if t else "no table") + (
                f"; opacity {m['fade']}; tokens on screen {len(on)}/10, under the panel or band {len(hidden)}, tags under {tag_hit}")


@guarded
def check_layout(D: Data, browser, target: str, width: int) -> None:
    ctx, pg, _ = open_page(browser, target, width=width, height=height_of(width))
    for view in ("broadcast", "plan"):
        (go_broadcast if view == "broadcast" else go_plan)(pg)
        pg.evaluate("window.scrollTo(0, 0)")
        pg.wait_for_timeout(500)
        m = pg.evaluate(LAYOUT_JS)
        tag = f"{width}px {view}"
        R.check(f"{tag}: no horizontal scroll", m["sw"] <= m["iw"], f"scrollWidth {m['sw']} vs {m['iw']}")
        R.check(f"{tag}: body font >= {BODY_MIN_PX}px", m["body"] >= BODY_MIN_PX, f"{m['body']}px")
        R.check(f"{tag}: every visible paragraph, list item, summary and table cell of 60+ characters >= {BODY_MIN_PX}px,"
                " short labels >= 12px", not m["small"], json.dumps(m["small"][:4]))
        c = m["court"]
        R.check(f"{tag}: canvas and controls inside the viewport horizontally",
                c["left"] >= 0 and c["right"] <= m["iw"] + 0.01
                and all(r["left"] >= 0 and r["right"] <= m["iw"] + 0.01 for r in m["controls"]))
        small_t = [t for t in m["targets"] if t[1] < TARGET_PX or t[2] < TARGET_PX]
        R.check(f"{tag}: touch targets: every visible button, link, summary and the scrubber at least {TARGET_PX} px",
                bool(m["targets"]) and not small_t, f"{len(m['targets'])} targets; under: {small_t[:5]}")
        ticks = m["ticks"]
        R.check(f"{tag}: the scrubber's tick labels do not overlap each other",
                not any(meets(a, b) for j, a in enumerate(ticks) for b in ticks[j + 1:]), f"{len(ticks)} labels")
        h1 = m["h1"]
        one_line = h1["h"] <= 1.5 * h1["lh"] and h1["sw"] <= h1["cw"]
        if view == "broadcast" and width < 900:
            p, d = m["play"], m["drawn"]
            R.check(f"{tag}: phone first screen: the stage at the top, full width, at least 60 % of the height; the"
                    " title one line; Play on screen under the stage; the drawn note below the fold",
                    c["top"] <= 1 and c["left"] <= 0.5 and c["right"] >= m["iw"] - 0.5 and c["height"] >= 0.6 * m["ih"]
                    and one_line and p["bottom"] <= m["ih"] and p["top"] >= c["bottom"] - 1 and d["top"] >= m["ih"],
                    f"canvas {c['top']:.0f}..{c['bottom']:.0f}; Play {p['top']:.0f}..{p['bottom']:.0f}; drawn note at {d['top']:.0f}")
        elif view == "broadcast":
            full = {"left": 0, "top": 0, "right": m["iw"], "bottom": m["ih"]}
            t, k = m["top"], m["ctrl"]
            R.check(f"{tag}: desktop first screen: the stage full-bleed and viewport-high; the title and the"
                    " controls over the canvas, apart, nothing cut off; the title one line",
                    inside(full, c, 1) and inside(c, full, 1) and inside(t, c) and inside(k, c) and not meets(t, k) and one_line,
                    f"title {t['left']:.0f}..{t['right']:.0f}; controls {k['left']:.0f}..{k['right']:.0f}")
        else:
            under, tag_hit, clear_ok = [], 0, []
            for i in range(SCENES_N):
                go_scene(pg, i)
                pg.evaluate("wind.seek(wind.T)")
                settle(pg)
                m = pg.evaluate(LAYOUT_JS)
                ok, why = plan_clear(pg, m)
                clear_ok.append((ok, why))
                c = m["court"]
                covers = [k for k in [m["panel"], *m["overlays"]] if k and meets(k, c)]
                pts = [[float(x), float(y), 0.0] for f in range(D.end(i) + 1) for x, y in D.xy(i, f)]
                for px, py in pg.evaluate(PROJ_MANY, pts):
                    vx, vy = c["left"] + px, c["top"] + py
                    if any(k["left"] - 6 <= vx <= k["right"] + 6 and k["top"] - 6 <= vy <= k["bottom"] + 6 for k in covers):
                        under.append(i)
                tag_hit += sum(meets(t, k) for t in m["tags"] for k in covers)
            R.check(f"{tag}: both drives at the release: the panel on screen and whole; the panel and the overlays"
                    " cover no player's track (every frame) and no tag or note",
                    all(o for o, _ in clear_ok) and not under and tag_hit == 0,
                    "; ".join(w for _, w in clear_ok) + f"; track points under them {len(under)}, tags {tag_hit}")
    check_thumb(D, pg, width)
    ctx.close()


def check_thumb(D: Data, pg, width: int) -> None:
    """The scrubber's thumb takes a press 20 px either side of its centre (the value stays)."""
    go_broadcast(pg)
    go_scene(pg, 0)
    mid = D.end(0) // 2
    pg.evaluate(f"wind.seek({mid} / {D.fps})")
    pg.locator("#scrub").scroll_into_view_if_needed()
    settle(pg)
    b = pg.evaluate("document.getElementById('scrub').getBoundingClientRect().toJSON()")
    thumb = pg.evaluate("parseFloat(getComputedStyle(document.getElementById('drive')).getPropertyValue('--thumb'))")
    cx = b["left"] + thumb / 2 + mid / D.end(0) * (b["width"] - thumb)
    cy, seen = b["top"] + b["height"] / 2, []
    for dx in (0, -20, 20):
        pg.evaluate(f"wind.seek({mid} / {D.fps})")
        pg.mouse.click(cx + dx, cy)
        settle(pg)
        seen.append((dx, int(pg.evaluate("document.getElementById('scrub').value"))))
    R.check(f"{width}px: the scrubber's thumb takes a press 20 px either side of its centre (value stays at frame {mid})",
            all(v == mid for _, v in seen), f"presses (offset, value): {seen}")


@guarded
def check_landing(D: Data, browser, target: str, width: int) -> None:
    """The natural run from load, with no click, lands in plan with the panel on screen, whole and
    faded in, covering no token."""
    if not TIMED["on"]:
        R.check(f"{width}px natural run: the panel on screen on landing", False, SOFTWARE)
        return
    ctx, pg, _ = open_page(browser, target, width=width, height=height_of(width))
    wait_view(pg, "plan", 20)
    pg.wait_for_function("parseFloat(getComputedStyle(document.getElementById('measure')).opacity) >= 1", timeout=5000)
    settle(pg)
    m = pg.evaluate(LAYOUT_JS)
    ok, why = plan_clear(pg, m)
    R.check(f"{width}px natural run: on landing in plan the panel is on screen and whole, faded in; it and the"
            " overlays cover no token and no tag", ok and pg.evaluate("scrollY") == 0, why)
    ctx.close()


# The phone's three defects (20q, 2026-11-02, from Javier's preview), each a row that fails on it:
# the crowd filling the top of the broadcast frame with the players small, a black band at the
# canvas's bottom, and the plan's labels on an edge or crowding each other. The thresholds come
# from the page as it stood when the defects were seen (see the row details), not from a taste.
BAND_ROWS = 120      # the canvas's bottom rows read back; "background black" is every channel <= 14
BLACK_MAX, BLACK_SHARE = 14, 0.95
# The cast's projected box (feet and heads) as a share of the canvas height, seen on the page as
# Javier saw it: smallest 19.1 %, median 24.1 %; and a player, feet to head, at least 55 px.
# Wanted: smallest 21 % and median 28 % (the court takes the crowd's height), no player under 40 px.
CAST_BOX_MIN, CAST_BOX_MEDIAN = 0.21, 0.28
PLAYER_MIN_PX = 40
EDGE_PX, TAG_GAP_PX, LEADER_MAX_PX = 6, 10, 80  # the leader was 91 px at the worst
BAND_JS = """async ([b64, rows, maxc, share]) => {
  const blob = await (await fetch('data:image/png;base64,' + b64)).blob();
  const bm = await createImageBitmap(blob);
  const c = document.createElement('canvas'); c.width = bm.width; c.height = bm.height;
  const x = c.getContext('2d'); x.drawImage(bm, 0, 0);
  const d = x.getImageData(0, bm.height - rows, bm.width, rows).data;
  let run = 0;
  for (let r = rows - 1; r >= 0; r--) {
    let n = 0;
    for (let i = 0; i < bm.width; i++) { const o = (r * bm.width + i) * 4;
      if (d[o] <= maxc && d[o + 1] <= maxc && d[o + 2] <= maxc) n++; }
    if (n / bm.width >= share) run++; else break;
  }
  return run;
}"""
LABELS_JS = """() => { const c = document.getElementById('court').getBoundingClientRect();
  const lines = [...document.querySelectorAll('#tags line.lead')];
  return {w: c.width, h: c.height,
    tags: [...document.querySelectorAll('#tags .tag')].filter(e => __vis(e)).map(e => { const b = e.getBoundingClientRect();
      const text = e.dataset.note || e.textContent.trim(), l = lines.find(q => q.dataset.tag === text);
      return {text, left: b.left - c.left, top: b.top - c.top, right: b.right - c.left, bottom: b.bottom - c.top,
              lead: l ? [l.x1.baseVal.value, l.y1.baseVal.value, l.x2.baseVal.value, l.y2.baseVal.value] : null}; })}; }"""


def seg_hits(p: list[float], b: dict) -> bool:
    """Whether the segment p = [x1, y1, x2, y2] passes through the box b (sampled)."""
    return any(b["left"] < p[0] + (p[2] - p[0]) * k / 40 < b["right"] and b["top"] < p[1] + (p[3] - p[1]) * k / 40 < b["bottom"]
               for k in range(1, 40))


@guarded
def check_phone(D: Data, browser, target: str) -> None:
    import base64

    ctx, pg, _ = open_page(browser, target, width=390, height=844)
    court = pg.locator("#court")
    # 1 and 2: the broadcast clip of both drives, frame by frame, from the console
    worst_band, worst_box, worst_body, n, boxes = 0, 1.0, 1e9, 0, []
    where = ""
    for i in range(SCENES_N):
        go_broadcast(pg)
        go_scene(pg, i)
        H = pg.evaluate("wind.camera().height")
        for f in range(D.end(i) + 1):
            pg.evaluate(f"wind.seek({f} / {D.fps})")
            settle(pg)
            run = pg.evaluate(BAND_JS, [base64.b64encode(court.screenshot()).decode(), BAND_ROWS, BLACK_MAX, BLACK_SHARE])
            if run > worst_band:
                worst_band, where = run, f"s{i} f{f}"
            xy = D.xy(i, f)
            feet = pg.evaluate(PROJ_MANY, [[float(xy[k][0]), float(xy[k][1]), 0.0] for k in D.cast(i)])
            head = pg.evaluate(PROJ_MANY, [[float(xy[k][0]), float(xy[k][1]), HEAD_FT] for k in D.cast(i)])
            ys = [q[1] for q in feet + head]
            worst_box = min(worst_box, (max(ys) - min(ys)) / H)
            boxes.append((max(ys) - min(ys)) / H)
            worst_body = min(worst_body, min(a[1] - b[1] for a, b in zip(feet, head, strict=True)))
            n += 1
    R.check(f"390px broadcast: no black band at the canvas's bottom (the bottom {BAND_ROWS} rows are never"
            f" {BLACK_SHARE:.0%} background-black) on any frame of both drives",
            n == D.end(0) + D.end(1) + 2 and worst_band == 0, f"{n} frames; worst run {worst_band} rows ({where})")
    R.check(f"390px broadcast: the cast's box (feet and heads) is at least {CAST_BOX_MIN:.0%} of the canvas height on every"
            f" frame and {CAST_BOX_MEDIAN:.0%} at the median, and a player at least {PLAYER_MIN_PX} px tall",
            worst_box >= CAST_BOX_MIN and float(np.median(boxes)) >= CAST_BOX_MEDIAN and worst_body >= PLAYER_MIN_PX, f"smallest box {worst_box:.1%}, median {float(np.median(boxes)):.1%}; smallest body {worst_body:.0f} px")
    # 3: the plan's labels at every frame of both drives
    go_plan(pg)
    bad, tight, long_lead, crossed, n, worst_lead, through, far = [], 0, 0, 0, 0, 0.0, [], []
    for i in range(SCENES_N):
        go_scene(pg, i)
        for f in range(D.end(i) + 1):
            pg.evaluate(f"wind.seek({f} / {D.fps})")
            m = pg.evaluate(LABELS_JS)
            box = pg.evaluate("[...document.querySelectorAll('.top, .measure, #measure')].map(e => { const c = document.getElementById('court').getBoundingClientRect(), b = e.getBoundingClientRect(); return {left: b.left - c.left, top: b.top - c.top, right: b.right - c.left, bottom: b.bottom - c.top}; })")
            n += 1
            tags = m["tags"]
            for t in tags:
                if not (EDGE_PX <= t["left"] and t["right"] <= m["w"] - EDGE_PX and EDGE_PX <= t["top"] and t["bottom"] <= m["h"] - EDGE_PX):
                    bad.append(f"s{i} f{f} {t['text']}")
                if any(meets(t, b) for b in box):
                    bad.append(f"s{i} f{f} {t['text']} under the band or panel")
                if t["lead"]:
                    ln = math.hypot(t["lead"][2] - t["lead"][0], t["lead"][3] - t["lead"][1])
                    worst_lead = max(worst_lead, ln)
                    long_lead += ln > LEADER_MAX_PX
                    if ln > LEADER_MAX_PX:
                        far.append(f"s{i} f{f} {t['text']} {ln:.0f}")
                    hit = [o["text"] for o in tags if o is not t and seg_hits(t["lead"], o)]
                    crossed += len(hit)
                    if hit:
                        through.append(f"s{i} f{f} {t['text']} through {hit}")
            for j, a in enumerate(tags):
                for b in tags[j + 1:]:
                    grown = {"left": b["left"] - TAG_GAP_PX, "right": b["right"] + TAG_GAP_PX, "top": b["top"] - TAG_GAP_PX, "bottom": b["bottom"] + TAG_GAP_PX}
                    tight += meets(a, grown)
    R.check(f"390px plan, both drives, every frame: every label {EDGE_PX} px clear of the canvas's edges and under no"
            f" overlay, {TAG_GAP_PX} px from every other label, no leader longer than {LEADER_MAX_PX} px",
            n == D.end(0) + D.end(1) + 2 and not bad and not tight and not long_lead,
            f"{n} frames; on an edge or under an overlay {len(bad)} {bad[:3]}; closer than {TAG_GAP_PX} px {tight};"
            f" long leaders {long_lead} (longest {worst_lead:.0f} px) {far[:3]}; leaders through another label (reported, not failed: a note's point is a player's) {crossed}")
    ctx.close()


# ---------------------------------------------------------------- main

GROUPS = ("startup", "hook", "transport", "scenes", "camera", "pale", "numbers", "chain", "reduced",
          "framing", "tags", "layout", "landing", "phone")


def main(argv: list[str]) -> int:
    sys.stdout.reconfigure(encoding="utf-8")  # failure details carry U+2212
    args = [a for a in argv[1:] if not a.startswith("--")]
    widths = [int(w) for w in next((a.split("=", 1)[1] for a in argv[1:] if a.startswith("--widths=")), "1440,390").split(",")]
    only = next((a.split("=", 1)[1] for a in argv[1:] if a.startswith("--only=")), ",".join(GROUPS)).split(",")
    arg = args[0] if args else str(DEFAULT_PAGE)
    target = arg if re.match(r"^https?://", arg) else Path(arg).resolve().as_uri()
    D = Data()
    print(f"target: {target}; groups: {','.join(only)}", flush=True)
    t0 = time.time()
    with sync_playwright() as p:
        browser = p.chromium.launch(args=CHROMIUM_ARGS)
        ctx, pg, _ = open_page(browser, target)
        if not webgl_alive(pg):
            R.check("WebGL is live in the browser being driven", False, "no webgl context; nothing else can be trusted")
            browser.close()
            return 1
        renderer = pg.evaluate("""() => { const gl = document.createElement('canvas').getContext('webgl2');
                                   const ext = gl && gl.getExtension('WEBGL_debug_renderer_info');
                                   return ext ? gl.getParameter(ext.UNMASKED_RENDERER_WEBGL) : 'unknown'; }""")
        TIMED["on"] = "swiftshader" not in renderer.lower()
        R.check("WebGL is live in the browser being driven", True, renderer + ("" if TIMED["on"] else f"; {SOFTWARE}"))
        ctx.close()
        browser.close()
        if "startup" in only:
            check_startup(D, p, target)
        browser = p.chromium.launch(args=CHROMIUM_ARGS)
        for name, fn in (("hook", check_hook), ("transport", check_transport), ("scenes", check_scenes),
                         ("camera", check_camera), ("pale", check_pale), ("numbers", check_numbers),
                         ("chain", check_chain), ("reduced", check_reduced_motion)):
            if name in only:
                fn(D, browser, target)
        if "phone" in only:
            check_phone(D, browser, target)
        for w in widths:
            for name, fn in (("framing", check_framing), ("tags", check_tags), ("layout", check_layout),
                             ("landing", check_landing)):
                if name in only:
                    fn(D, browser, target, w)
        browser.close()
    n_fail = sum(1 for r in R.rows if not r[0])
    print(f"\n{len(R.rows) - n_fail} passed, {n_fail} failed, {time.time() - t0:.0f} s")
    print("not covered: the hidden-tab clock (headless Chromium cannot hide a tab)")
    return 0 if R.ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
