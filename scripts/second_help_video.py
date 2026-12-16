# ruff: noqa: E501  (the CSS and JS strings below keep their lines long)
"""The film of "Who helps the helper?": the public viewer filmed frame by frame in its film mode,
the README's two figures and a few cards, cut to one voice take per section of the script.

Usage (the `page` and `figures` extras and the Playwright Chromium)::

    uv run --extra page --extra figures python scripts/second_help_video.py --voice DIR
        [--draft v3] [--script PATH] [--out DIR] [--plan-only]
    uv run --extra figures python scripts/second_help_video.py --plan-only --pace 2.2
    uv run --extra figures python scripts/second_help_video.py --check [--out DIR]

The spoken words are the four `**N. Title (m:ss-m:ss)**` sections under `## DRAFT <draft>` in
`tasks/video_script_3min.md` (a later draft drops in with `--draft`). The voice is one file a
section in `--voice`, named `seccion1` to `seccion4` (.m4a, .mp3 or .wav). Each section lasts as
long as its take, plus LEAD before and GAP after (and TAIL on the last); the whole cut must last
180 s or less, or nothing is filmed. `--pace` plans without takes, at so many words a second.

What each section shows is SHOTS: a shot comes in on its words, timed by their place among the
section's words (a take is read at an even pace). The drives are picked by rule from the coach's
round-4 labels, in label order, never a doubtful one (`pick_drives`):
  last_helped: the first last man's help where somebody takes his man, other than `figure`;
  labelled: the first drive;
  short_back: the first short help where the helper goes back, other than `labelled`;
  figure: the README figure 2's drive (`second_help_figures.pick_drive`: the first last man's
    help whose second helper is the driver's own defender);
  alone: the first last man's help where nobody takes his man (the viewer's "alone" filter).
The viewer (`reports/who_helps_the_helper.html?film=1`) is filmed at 1920x1080, driven from the
console (`window.viewer.select` and `seek`, never wall-clock playback); each shot asserts that
the film mode is on and the court is at least COURT_MIN of the frame's width, and each frame the
drive and the frame the page shows. The page is not touched; the capture adds the section's
caption. The figures and the cards are HTML in the same fonts, screenshot once; the expectation
card is the README's own paragraph and the closing card counts the viewer's drives.

Checks that can fail: every number and every "N of M" spoken or written on a card is in the
README; `--check` reads the BUILT MP4 back: its length (at most 180 s, every planned frame), each
section's take found in its audio within 0.15 s of where the plan puts it, and each cut on its
planned frame. It writes a contact sheet, one frame every 8 s.
"""

from __future__ import annotations

import argparse
import base64
import io
import json
import math
import re
import subprocess
import sys
from dataclasses import dataclass, replace
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from second_help_page import REPO_URL, merge  # noqa: E402

REPORTS = ROOT / "reports"
PAGE = REPORTS / "who_helps_the_helper.html"
SCRIPT = ROOT / "tasks" / "video_script_3min.md"
README = ROOT / "README.md"
FIGURES = {"fig1": REPORTS / "figures" / "second_help_bars.png",
           "fig2": REPORTS / "figures" / "second_help_one_drive.png"}
#: A closer look at a part of a figure: (left, top, right, bottom) as shares of the PNG.
CROPS = {"fig1:round4": (0.0, 0.47, 1.0, 0.80), "fig2:measure": (0.47, 0.222, 1.0, 0.912)}
PAGE_URL = "https://javiersr1996.github.io/nobody-helps-the-helper/"
MP4_NAME, SILENT_NAME = "who_helps_the_helper.mp4", "who_helps_the_helper_silent.mp4"
LOG_NAME, SHEET_NAME = "second_help_film_log.json", "second_help_sheet.jpg"

FPS = 25
W, H = 1920, 1080
TOTAL_MAX = 180.0  # the rules since 2026-11-15: at most three minutes
LEAD, GAP, TAIL = 0.3, 0.4, 2.5  # s of silence before each take, after it, and after the last
TOL = 0.15  # s: a take found in the built audio further than this from its plan fails
SPEED, HOLD_F = 0.5, 25  # the viewer's default speed; frames held on a drive's last frame
COURT_MIN = 0.45  # the court's share of the frame's width in a viewer shot, at least
SHEET_S = 8  # the contact sheet: one frame every so many seconds

#: What each section shows: (the words a shot comes in on, None for the section's start; what).
#: "drive:<role>" is the viewer on the drive `pick_drives` gives that role; "expect:k" and
#: "open:k" are a card with its first k lines; a key of CROPS is a part of a figure.
SHOTS = {
    1: [(None, "title"), ("Who covers that man", "drive:last_helped")],
    2: [(None, "expect:1"), ("The last man's help leaves", "expect:2"),
        ("Then I labelled", "drive:labelled")],
    3: [(None, "fig1"), ("8 of 13", "fig1:round4"), ("the helper went back", "drive:short_back"),
        ("the beaten defender", "drive:figure"), ("Then tracking", "fig2"),
        ("It separates", "fig2:measure")],
    4: [(None, "drive:alone"), ("everything is open", "open:1"), ("A kit draws", "open:2"),
        ("And 140 labelled", "open:3"), ("Label your drives", "close")],
}


# ---------------------------------------------------------------- the script


@dataclass(frozen=True)
class Section:
    n: int
    title: str
    text: str


SECTION = re.compile(r"^\*\*(\d)\. (.+?) \(\d+:\d{2}-\d+:\d{2}\)[^*]*\*\*\s*$")


def parse_script(text: str, draft: str = "v3") -> list[Section]:
    """Sections 1 to 4 under `## DRAFT <draft>`, up to the next `## ` heading or `---`."""
    lines = text.splitlines()
    head = next((i for i, ln in enumerate(lines)
                 if ln.startswith(f"## DRAFT {draft},") or ln.startswith(f"## DRAFT {draft} ")), None)
    if head is None:
        raise ValueError(f"no '## DRAFT {draft}' heading in the script")
    out: list[Section] = []
    for ln in lines[head + 1:]:
        if ln.startswith("## ") or ln.strip() == "---":
            break
        m = SECTION.match(ln)
        if m:
            out.append(Section(int(m.group(1)), m.group(2).strip(), ""))
        elif out and ln.strip():
            out[-1] = replace(out[-1], text=(out[-1].text + " " + ln.strip()).strip())
    if [s.n for s in out] != [1, 2, 3, 4]:
        raise ValueError(f"draft {draft} has sections {[s.n for s in out]}, not 1 to 4")
    for s in out:
        if not s.text:
            raise ValueError(f"section {s.n} of draft {draft} has no words")
    return out


def words(text: str) -> list[str]:
    return [w for w in (re.sub(r"[^a-z0-9'.-]", "", t).strip(".") for t in text.lower().split()) if w]


def find_phrase(text: str, phrase: str) -> int:
    """Index of the phrase's first word among the text's words; ValueError if it is not said."""
    ws, p = words(text), words(phrase)
    for i in range(len(ws) - len(p) + 1):
        if ws[i: i + len(p)] == p:
            return i
    raise ValueError(f"the words no longer say {phrase!r}")


# ---------------------------------------------------------------- the README

NUMBER = re.compile(r"\d+(?:\.\d+)?")
PAIR = re.compile(r"\b(\d+) (?:of (?:those |the )?|times in )(\d+)\b")


def check_against_readme(texts: list[str], readme: str) -> None:
    """Every number in `texts` is a number of the README, and every "N of M" (also "N of those
    M", "N times in M") is a pair the README says. ValueError naming the first that is not."""
    numbers = set(NUMBER.findall(readme))
    pairs = set(PAIR.findall(readme))
    for text in texts:
        for tok in NUMBER.findall(text):
            if tok not in numbers:
                raise ValueError(f"{tok} is said, and the README does not say it")
        for a, b in PAIR.findall(text):
            if (a, b) not in pairs:
                raise ValueError(f"{a} of {b} is said, and the README does not say it")


def figure_captions(readme: str) -> dict[str, str]:
    """The README's own caption under each figure, as it is written there."""
    caps = dict(re.findall(r"^\*Figure (\d)\. (.+)\*\s*$", readme, flags=re.M))
    return {"fig1": f"Figure 1. {caps['1']}", "fig2": f"Figure 2. {caps['2']}"}


def expectation(readme: str) -> list[str]:
    """The README's "What I expected" paragraph: its heading and its two sentences, verbatim."""
    m = re.search(r"^\*\*(What I expected[^*]*?)\.\*\* (.+)$", readme, flags=re.M)
    if not m:
        raise ValueError("the README has no 'What I expected' paragraph")
    sentences = re.split(r"(?<=\.) ", m.group(2).strip())
    if len(sentences) != 2:
        raise ValueError(f"the README's expectation has {len(sentences)} sentences, not 2")
    return [m.group(1), *sentences]


def cards(readme: str, n_drives: int) -> dict[str, list[str]]:
    """Every line a card shows. `n_drives` is the viewer's count (`len(merge())`)."""
    return {
        "title": ["Who helps the helper?",
                  "A coach's labels on SkillCorner's open tracking of ten Liga ACB games",
                  "PySport x SkillCorner Analytics Cup 2.0"],
        "expect": expectation(readme),
        "open": ["Open source",
                 "One command recomputes every number", "uv run python scripts/reproduce.py",
                 "A kit to label your own team's drives", "uv run python scripts/label_kit.py sample",
                 "A benchmark for help detectors", "140 labelled drives"],
        "close": ["Who helps the helper?",
                  f"Watch the {n_drives} drives", PAGE_URL.removeprefix("https://").rstrip("/"),
                  "Code, labels and scores", REPO_URL.removeprefix("https://"),
                  "MIT licence. Data: SkillCorner's opendata-basketball."],
    }


# ---------------------------------------------------------------- the plan


def pick_drives(drives: list[dict]) -> dict[str, str]:
    """The viewer's drives, by the rules in the module's docstring."""
    from second_help_figures import pick_drive, round_rows

    figure = pick_drive(round_rows(4)[0])["id"]
    r4 = sorted((d for d in drives if d["round"] == 4 and not d["doubtful"]), key=lambda d: d["id"])
    first = lambda test, *others: next(d["id"] for d in r4 if d["id"] not in others and test(d))  # noqa: E731
    labelled = r4[0]["id"]
    return {
        "last_helped": first(lambda d: d["type"] == "last" and d["second"] != "none", figure),
        "labelled": labelled,
        "short_back": first(lambda d: d["type"] == "corta" and d["back"], labelled),
        "figure": figure,
        "alone": first(lambda d: d["type"] == "last" and d["second"] == "none"),
    }


def pace_durations(sections: list[Section], wps: float) -> list[float]:
    """How long each section's take lasts when read at `wps` words a second."""
    return [len(words(s.text)) / wps for s in sections]


def plan(sections: list[Section], durations: list[float]) -> dict:
    """Sections and shots in frames. Section k lasts LEAD + its take + GAP (+ TAIL on the last),
    rounded up to a frame; a shot comes in at LEAD + the take's length times its words' place.
    ValueError if a shot's words are not said, shots are out of order, or the cut is too long."""
    secs, shots, g = [], [], 0
    for s, d in zip(sections, durations, strict=True):
        n = math.ceil(round((LEAD + d + GAP + (TAIL if s is sections[-1] else 0.0)) * FPS, 6))
        total_words = len(words(s.text))
        starts = []
        for phrase, what in SHOTS[s.n]:
            k = 0 if phrase is None else round((LEAD + d * find_phrase(s.text, phrase) / total_words) * FPS)
            if starts and k <= starts[-1][0]:
                raise ValueError(f"section {s.n}: {what} comes in before the shot before it")
            starts.append((k, what))
        for j, (k, what) in enumerate(starts):
            end = starts[j + 1][0] if j + 1 < len(starts) else n
            shots.append({"section": s.n, "start": g + k, "end": g + end, "what": what})
        secs.append({"n": s.n, "title": s.title, "start": g, "frames": n, "voice_s": d})
        g += n
    if g / FPS > TOTAL_MAX:
        raise ValueError(f"the cut would last {g / FPS:.2f} s, more than {TOTAL_MAX:.0f}")
    return {"sections": secs, "shots": shots, "frames": g}


def drive_frame(j: int, n_frames: int) -> int:
    """The drive's frame on the shot's j-th video frame: SPEED, HOLD_F on the last, then again."""
    run = math.ceil((n_frames - 1) / SPEED)
    return min(n_frames - 1, int((j % (run + HOLD_F)) * SPEED))


def caption(sec: dict) -> str:
    return f"{sec['n']} · {sec['title']}"


# ---------------------------------------------------------------- capture

#: The section's caption, top right of every frame; the stills are laid out at 960x540 CSS px
#: and device scale 2, the viewer at 1920x1080 and scale 1, so the sizes below come in pairs.
CAP_CSS = ("#fcap { position: fixed; left: %dpx; top: %dpx; width: %dpx; height: %dpx; box-sizing: border-box; "
           "font: 600 %dpx 'Barlow', system-ui, sans-serif; letter-spacing: .05em; text-transform: uppercase; "
           "color: #566070; border-bottom: %dpx solid #1f3a6b; white-space: nowrap; overflow: hidden; }")
VIEWER_CSS = "html, body { overflow: hidden !important; } " + CAP_CSS % (1068, 34, 788, 60, 30, 4)

INSTALL_JS = """
() => {
  const cap = document.createElement('div'); cap.id = 'fcap'; document.body.appendChild(cap);
  window.viewer.film(true);
}
"""

SELECT_JS = """
([id, cap]) => {
  const ok = window.viewer.select(id);
  document.getElementById('fcap').textContent = cap;
  const r = document.getElementById('court').getBoundingClientRect();
  return {ok: ok, film: document.documentElement.classList.contains('film'), share: r.width / window.innerWidth,
          inside: r.left >= 0 && r.top >= 0 && r.right <= window.innerWidth && r.bottom <= window.innerHeight};
}
"""

FRAME_JS = """
async (k) => {
  window.viewer.seek(k);
  await new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r)));
  return {id: document.getElementById('driveId').textContent, f: Number(document.getElementById('scrub').value),
          cap: document.getElementById('fcap').textContent};
}
"""

STILL_HTML = """<!DOCTYPE html><html><head><meta charset="utf-8">
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Barlow:wght@400;600;700&family=IBM+Plex+Mono:wght@400;500&display=swap">
<style>
:root { --bg: #eef0f2; --fg: #1a1f27; --muted: #566070; --accent: #1f3a6b; --sans: "Barlow", system-ui, sans-serif; --mono: "IBM Plex Mono", ui-monospace, monospace; }
html, body { margin: 0; width: 960px; height: 540px; overflow: hidden; background: var(--bg); color: var(--fg); font-family: var(--sans); }
__CAP_CSS__
.card { position: absolute; left: 64px; right: 64px; top: 0; bottom: 0; display: flex; flex-direction: column; justify-content: center; gap: 14px; }
h1 { font-size: 64px; line-height: 1.05; margin: 0 0 6px; }
h2 { font-size: 26px; margin: 0 0 10px; color: var(--muted); font-weight: 600; }
.card p { margin: 0; font-size: 24px; } .card p.small { font-size: 18px; color: var(--muted); } .card p.mono { font: 500 22px var(--mono); margin: -10px 0 8px; }
.card p.big { font-size: 38px; font-weight: 600; line-height: 1.25; margin-bottom: 14px; }
.card p.head { font-size: 30px; font-weight: 600; margin-top: 12px; }
.off { visibility: hidden; }
.fig { position: absolute; left: 32px; right: 32px; top: 58px; bottom: 54px; display: flex; align-items: center; justify-content: center; background: #fff; border-radius: 6px; }
.fig img { max-width: 100%; max-height: 100%; }
.figcap { position: absolute; left: 32px; right: 32px; bottom: 14px; font-size: 17px; font-style: italic; color: var(--muted); }
</style></head><body><div id="fcap">__CAP__</div>__BODY__</body></html>""".replace(
    "__CAP_CSS__", CAP_CSS % (534, 17, 394, 30, 15, 2))


def figure_png(what: str) -> bytes:
    """The figure's PNG, or the part of it CROPS names."""
    raw = FIGURES[what.split(":")[0]].read_bytes()
    if what not in CROPS:
        return raw
    from PIL import Image

    img = Image.open(io.BytesIO(raw))
    x0, y0, x1, y1 = CROPS[what]
    out = io.BytesIO()
    img.crop((round(x0 * img.width), round(y0 * img.height), round(x1 * img.width), round(y1 * img.height))).save(out, "PNG")
    return out.getvalue()


def still_html(what: str, cap: str, lines: dict[str, list[str]], figcaps: dict[str, str]) -> str:
    esc = lambda s: s.replace("&", "&amp;").replace("<", "&lt;")  # noqa: E731
    name, _, k = what.partition(":")
    if name == "title":
        t, sub, entry = lines["title"]
        body = f'<div class="card"><h1>{esc(t)}</h1><p>{esc(sub)}</p><p class="small">{esc(entry)}</p></div>'
    elif name == "close":
        t, page_l, page, repo_l, repo, lic = lines["close"]
        body = (f'<div class="card"><h1>{esc(t)}</h1><p>{esc(page_l)}</p><p class="mono">{esc(page)}</p>'
                f'<p>{esc(repo_l)}</p><p class="mono">{esc(repo)}</p><p class="small">{esc(lic)}</p></div>')
    elif name == "expect":
        head, *sentences = lines["expect"]
        ps = "".join(f'<p class="big{"" if i < int(k) else " off"}">{esc(s)}</p>' for i, s in enumerate(sentences))
        body = f'<div class="card"><h2>{esc(head)}</h2>{ps}</div>'
    elif name == "open":
        head, *rest = lines["open"]
        ps = "".join(f'<p class="head{off}">{esc(a)}</p><p class="mono{off}">{esc(b)}</p>'
                     for i, (a, b) in enumerate(zip(rest[::2], rest[1::2], strict=True))
                     for off in ["" if i < int(k) else " off"])
        body = f'<div class="card"><h2>{esc(head)}</h2>{ps}</div>'
    else:
        b64 = base64.b64encode(figure_png(what)).decode()
        body = f'<div class="fig"><img src="data:image/png;base64,{b64}"></div><p class="figcap">{esc(figcaps[name])}</p>'
    return STILL_HTML.replace("__CAP__", esc(cap)).replace("__BODY__", body)


def to_rgb(png: bytes) -> bytes:
    from PIL import Image

    img = Image.open(io.BytesIO(png)).convert("RGB")
    if img.size != (W, H):
        raise SystemExit(f"a screenshot is {img.size}, not {(W, H)}")
    return img.tobytes()


def capture(p: dict, picks: dict[str, str], lines: dict[str, list[str]], silent: Path) -> list[dict]:
    """Films every shot of the plan into a silent MP4; returns one record a cut (the page's state
    on the shot's first frame). Every viewer shot asserts the film mode and the court's size,
    every viewer frame its drive and frame."""
    from playwright.sync_api import sync_playwright

    drives = {d["id"]: d for d in merge()}
    secs = {s["n"]: s for s in p["sections"]}
    figcaps = figure_captions(README.read_text(encoding="utf-8"))
    enc = subprocess.Popen(
        ["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
         "-framerate", str(FPS), "-i", "-",
         "-vf", "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p",
         "-c:v", "libx264", "-profile:v", "high", "-preset", "medium", "-crf", "18", "-g", "50",
         "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-an",
         "-movflags", "+faststart", str(silent)], stdin=subprocess.PIPE)
    cuts, written = [], 0
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        opts = {"reduced_motion": "reduce", "color_scheme": "light"}
        pg = browser.new_context(viewport={"width": W, "height": H}, device_scale_factor=1, **opts).new_page()
        still = browser.new_context(viewport={"width": W // 2, "height": H // 2}, device_scale_factor=2, **opts).new_page()
        pg.goto(PAGE.as_uri())
        pg.evaluate("document.fonts.ready.then(() => true)")
        pg.add_style_tag(content=VIEWER_CSS)
        pg.evaluate(INSTALL_JS)
        pg.wait_for_timeout(200)  # the court resizes to the film layout before it is measured
        for shot in p["shots"]:
            n = shot["end"] - shot["start"]
            cap = caption(secs[shot["section"]])
            if shot["what"].startswith("drive:"):
                did = picks[shot["what"].split(":", 1)[1]]
                sel = pg.evaluate(SELECT_JS, [did, cap])
                if not sel["ok"]:
                    raise SystemExit(f"the viewer has no drive {did}")
                if not sel["film"] or not sel["inside"] or sel["share"] < COURT_MIN:
                    raise SystemExit(f"{shot['what']}: film mode {sel['film']}, court inside the frame {sel['inside']}, "
                                     f"{sel['share']:.1%} of its width; want film mode and at least {COURT_MIN:.0%}")
                for j in range(n):
                    k = drive_frame(j, drives[did]["n_frames"])
                    st = pg.evaluate(FRAME_JS, k)
                    if st["id"] != f"Drive {did}" or st["f"] != k or st["cap"] != cap:
                        raise SystemExit(f"frame {shot['start'] + j}: the viewer shows {st}, wanted {did} frame {k}")
                    if j == 0:
                        cuts.append({**shot, "drive": did, "state": st, "court_share": round(sel["share"], 4)})
                    enc.stdin.write(to_rgb(pg.screenshot()))
                    written += 1
            else:
                still.set_content(still_html(shot["what"], cap, lines, figcaps))
                still.evaluate("document.fonts.ready.then(() => true)")
                still.wait_for_function("Array.from(document.images).every((i) => i.complete && i.naturalWidth > 0)")
                raw = to_rgb(still.screenshot())
                cuts.append({**shot, "state": {"cap": still.evaluate("document.getElementById('fcap').textContent")}})
                for _ in range(n):
                    enc.stdin.write(raw)
                written += n
            print(f"  {shot['what']:<18} frames {shot['start']}-{shot['end'] - 1} ({n / FPS:.2f} s), section {shot['section']}")
        browser.close()
    enc.stdin.close()
    if enc.wait() != 0:
        raise SystemExit("ffmpeg failed on the silent cut")
    if written != p["frames"]:
        raise SystemExit(f"{written} frames written, {p['frames']} planned")
    return cuts


# ---------------------------------------------------------------- ffmpeg


def probe(path: Path, entry: str, *extra: str) -> str:
    out = subprocess.run(["ffprobe", "-v", "error", *extra, "-show_entries", entry,
                          "-of", "default=nw=1:nk=1", str(path)], capture_output=True, text=True)
    return out.stdout.strip()


def find_takes(voice: Path) -> list[Path]:
    takes = []
    for n in range(1, 5):
        hits = [f for f in sorted(voice.glob(f"seccion{n}.*")) if f.suffix.lower() in (".m4a", ".mp3", ".wav")]
        if len(hits) != 1:
            raise SystemExit(f"{voice}: want one seccion{n}.m4a/.mp3/.wav, found {[h.name for h in hits]}")
        takes.append(hits[0])
    return takes


def mux(silent: Path, takes: list[Path], p: dict, mp4: Path) -> None:
    """The silent cut with each take LEAD into its section, padded to the section's length."""
    filt = []
    for i, sec in enumerate(p["sections"], 1):
        d = sec["frames"] / FPS
        filt.append(f"[{i}:a]aresample=48000,aformat=channel_layouts=mono,adelay=delays={round(LEAD * 1000)}:all=1,"
                    f"apad=whole_dur={d},atrim=end={d},asetpts=PTS-STARTPTS[a{i}]")
    filt.append("".join(f"[a{i}]" for i in range(1, len(takes) + 1)) + f"concat=n={len(takes)}:v=0:a=1[a]")
    cmd = ["ffmpeg", "-y", "-v", "error", "-i", str(silent)]
    for t in takes:
        cmd += ["-i", str(t)]
    cmd += ["-filter_complex", ";".join(filt), "-map", "0:v", "-map", "[a]", "-c:v", "copy",
            "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(mp4)]
    done = subprocess.run(cmd, capture_output=True, text=True)
    if done.returncode != 0:
        raise SystemExit(done.stderr[-800:])


def pcm(path: Path, rate: int = 8000) -> np.ndarray:
    """Mono samples on the file's own clock: an audio stream that starts late is padded with
    silence from 0, as a player would play it (a plain decode would drop that offset)."""
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-vn", "-af",
                          f"aresample={rate}:async=1:first_pts=0", "-ac", "1",
                          "-f", "f32le", "-"], capture_output=True).stdout
    return np.frombuffer(raw, dtype=np.float32)


def locate(template: np.ndarray, signal: np.ndarray) -> tuple[int, float]:
    """Where `template` sits in `signal` (sample lag of the best normalised match) and that match."""
    n = len(signal) + len(template)
    corr = np.fft.irfft(np.fft.rfft(signal, n) * np.conj(np.fft.rfft(template, n)), n)[: len(signal) - len(template) + 1]
    energy = np.sqrt(np.convolve(signal ** 2, np.ones(len(template)), "valid")) * np.linalg.norm(template)
    score = corr / np.maximum(energy, 1e-9)
    k = int(np.argmax(score))
    return k, float(score[k])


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


def changed(a, b) -> int:
    """How many pixels differ by more than CHANGE in luma between two frames."""
    return int((np.abs(np.asarray(a.convert("L"), float) - np.asarray(b.convert("L"), float)) > CHANGE).sum())


#: A cut: from the frame before it to its first frame, CUT_MIN pixels at least change by more
#: than CHANGE, and CUT_RATIO times more than between either of the next two pairs of frames (a
#: drive at half speed moves on one pair in two; a line added to a card changes a few thousand).
CHANGE, CUT_MIN, CUT_RATIO = 40.0, 1500, 4.0


def check_film(out: Path, mp4: Path | None = None) -> list[tuple[bool, str]]:
    """The built MP4 read back against the plan in the log: length, each take's place, each cut."""
    log = json.loads((out / LOG_NAME).read_text(encoding="utf-8"))
    mp4 = mp4 or out / MP4_NAME
    p, res = log["plan"], []
    dur = float(probe(mp4, "format=duration"))
    vdur = float(probe(mp4, "stream=duration", "-select_streams", "v:0"))
    adur = float(probe(mp4, "stream=duration", "-select_streams", "a:0") or "nan")
    nb = int(probe(mp4, "stream=nb_read_frames", "-count_frames", "-select_streams", "v:0"))
    res.append((dur <= TOTAL_MAX, f"length {dur:.3f} s (video {vdur:.3f}, audio {adur:.3f}), at most {TOTAL_MAX:.0f}"))
    res.append((nb == p["frames"], f"{nb} frames, {p['frames']} planned"))
    res.append((abs(adur - vdur) <= 0.1, f"audio and video end together: {adur - vdur:+.3f} s"))
    rate = 8000
    built = pcm(mp4, rate)
    for sec, take in zip(p["sections"], log["takes"], strict=True):
        want = sec["start"] / FPS + LEAD
        tmpl = pcm(Path(take), rate)[: 4 * rate]
        a = max(0, int((want - 2.0) * rate))
        lag, score = locate(tmpl, built[a: int((want + 6.0) * rate)])
        got = (a + lag) / rate
        res.append((abs(got - want) <= TOL and score > 0.5,
                    f"section {sec['n']}: its take found at {got:.3f} s, planned {want:.3f} ({got - want:+.3f}, match {score:.2f})"))
    cuts = [s for s in p["shots"] if s["start"] > 0]
    frames = extract(mp4, [min(nb - 1, s["start"] + d) for s in cuts for d in (-1, 0, 1, 2)])
    for s in cuts:
        g = s["start"]
        f = [frames[min(nb - 1, g + d)] for d in (-1, 0, 1, 2)]
        jump, calm = changed(f[0], f[1]), max(changed(f[1], f[2]), changed(f[2], f[3]))
        res.append((jump >= CUT_MIN and jump >= CUT_RATIO * calm,
                    f"cut to {s['what']} (section {s['section']}) at frame {g} ({g / FPS:.2f} s): "
                    f"{jump} px change across it, {calm} after"))
    return res


def contact_sheet(mp4: Path, total: int, path: Path) -> None:
    from PIL import Image, ImageDraw, ImageFont

    picks = list(range(0, total, SHEET_S * FPS)) + [total - 1]
    frames = extract(mp4, picks)
    tw, th, lab, cols = 480, 270, 34, 4
    rows = math.ceil(len(picks) / cols)
    sheet = Image.new("RGB", (cols * tw, rows * (th + lab)), "white")
    d = ImageDraw.Draw(sheet)
    f = ImageFont.load_default(size=22)
    for i, g in enumerate(picks):
        x, y = (i % cols) * tw, (i // cols) * (th + lab)
        sheet.paste(frames[g].resize((tw, th), Image.LANCZOS), (x, y))
        d.text((x + 8, y + th + 4), f"{g / FPS:.1f} s (frame {g})", font=f, fill="black")
    sheet.save(path, quality=88)


# ---------------------------------------------------------------- main


def report(res: list[tuple[bool, str]]) -> bool:
    for ok, line in res:
        print(f"{'PASS' if ok else 'FAIL'}  {line}")
    print(f"{sum(ok for ok, _ in res)}/{len(res)} passed")
    return all(ok for ok, _ in res)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--voice", type=Path, help="folder with seccion1..4 (.m4a, .mp3 or .wav)")
    ap.add_argument("--draft", default="v3")
    ap.add_argument("--script", type=Path, default=SCRIPT)
    ap.add_argument("--out", type=Path, default=REPORTS / "video")
    ap.add_argument("--plan-only", action="store_true", help="print the plan, film nothing")
    ap.add_argument("--pace", type=float, help="with --plan-only: no takes, so many words a second")
    ap.add_argument("--check", action="store_true", help="read the built MP4 in --out back")
    ap.add_argument("--mp4", type=Path, help="with --check: another MP4 to read against --out's plan")
    args = ap.parse_args()
    if args.check:
        ok = report(check_film(args.out, args.mp4))
        return 0 if ok else 1
    if args.pace and not args.plan_only:
        ap.error("--pace only plans: add --plan-only")
    if args.voice is None and not args.pace:
        ap.error("--voice is needed to build")
    sections = parse_script(args.script.read_text(encoding="utf-8"), args.draft)
    readme = README.read_text(encoding="utf-8")
    drives = merge()
    lines = cards(readme, len(drives))
    check_against_readme([s.text for s in sections] + [ln for c in lines.values() for ln in c]
                         + list(figure_captions(readme).values()), readme)
    takes = [] if args.pace else find_takes(args.voice)
    durations = pace_durations(sections, args.pace) if args.pace else [float(probe(t, "format=duration")) for t in takes]
    p = plan(sections, durations)
    picks = pick_drives(drives)
    for sec in p["sections"]:
        print(f"section {sec['n']} ({sec['title']}): starts {sec['start'] / FPS:.2f} s, take {sec['voice_s']:.2f} s, "
              f"lasts {sec['frames'] / FPS:.2f} s")
    for shot in p["shots"]:
        print(f"  {shot['what']:<18} {shot['start'] / FPS:7.2f} s, {(shot['end'] - shot['start']) / FPS:5.2f} s long")
    print(f"drives by rule: {picks}; the cut lasts {p['frames'] / FPS:.2f} s")
    if args.plan_only:
        return 0
    args.out.mkdir(parents=True, exist_ok=True)
    silent, mp4 = args.out / SILENT_NAME, args.out / MP4_NAME
    cuts = capture(p, picks, lines, silent)
    mux(silent, takes, p, mp4)
    silent.unlink()
    (args.out / LOG_NAME).write_text(json.dumps(
        {"draft": args.draft, "takes": [str(t.resolve()) for t in takes], "picks": picks, "plan": p, "cuts": cuts},
        indent=1), encoding="utf-8")
    print(f"wrote {mp4} ({mp4.stat().st_size / 1e6:.1f} MB)")
    ok = report(check_film(args.out))
    contact_sheet(mp4, p["frames"], args.out / SHEET_NAME)
    print(f"contact sheet {args.out / SHEET_NAME}")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
