# ruff: noqa: E501  (drawing code: long argument lists stay on one line)
"""What the film of "Who helps the helper?" shows, drawn natively frame by frame with Pillow in the
look of the football entry's film (ac2-football, scripts/video_panels.py): a dark ground, one
green and one orange, Chakra Petch for headings, numerals and labels and Roboto for the caption.

`Painter(strings, drives, fonts).frame(what, st, length)` returns one 1920x1080 RGB image. `what`
is "group:stage"; `st` maps each stage of the group that has come in to the seconds since it did
(the group's first stage gives the group's own clock), and `length` is the current stage's length
in seconds. A painter is stateful only in where the role names sit on the court (they keep their
side from frame to frame), so frames are painted in order; `Painter.overlaps` collects every
frame where a role name touched a player's dot, and the film refuses to build if there is one.

Every string with a number comes from `strings(readme, n_drives)`, which reads the scores CSVs
through `check_readme` and `second_help_figures`; nothing is typed here.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
import sys
import urllib.request
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

W, H = 1920, 1080
BG, PANEL = "#0B0F0D", "#0A0E0C"
TEXT, MUTED, FAINT = "#DDE5DF", "#AAB7AF", "#7D8C83"
AXES = "#5F6E65"
GREEN, ORANGE = "#32FE6B", "#FF8A3D"
FLOOR, PAINT = "#0F1913", "#14221A"  # the court a shade off the ground, the key a shade more
#: The four outcomes for the man left, in bar order, in the README figure's and the viewer's
#: colours: whoever takes him is green, the helper going back himself is the helper's orange.
UNLISTED_SAY = "chosen by the coach; not in the provider's list, so not in the counts"
OUTCOME = {"beaten": GREEN, "third": "#1C8C42", "back": ORANGE, "nobody": "#2B352F"}

# The faces, as the football film fetches them: pinned commits, checked by sha256, never committed.
GOOGLE_FONTS = "https://raw.githubusercontent.com/google/fonts/e7db6ca603fd4862010383ff17ffd6cc4ffac1c0"
ROBOTO = "https://raw.githubusercontent.com/googlefonts/roboto/38062f4b4a0be4346d07a928408da21602545e9e"
FONTS = {
    "heading": (f"{GOOGLE_FONTS}/ofl/chakrapetch/ChakraPetch-Bold.ttf",
                "65fbf76d95651697275e19db4d717c0e95a789ddd3476478b05292104db278a0"),
    "label": (f"{GOOGLE_FONTS}/ofl/chakrapetch/ChakraPetch-Regular.ttf",
              "98fcd638baa5c81ff0316b7538ce330ee3b23b1302726de3526d5933a8ecf986"),
    "body": (f"{ROBOTO}/src/hinted/Roboto-Regular.ttf",
             "56a45233d29f11b4dfb86d248e921939d115778f87325e7ae8cc108383d6664d"),
}

THEME = ("Who helps", "the helper?")  # the left margin, as "Defensive Positioning" in football
CAPTION_SIZE, CAPTION_WIDTH, CAPTION_BOTTOM, CAPTION_LEADING = 48, 1600, 1050, 60
CAPTION_TOP = 920  # nothing but the caption is drawn below this line

# The court, in the page's feet: x along the court (the attacked rim at RIM_X), +y the attack's left.
COURT_W, BASELINE_X, RIM_X = 49.21, -45.93, -40.76
CW, CH = 1080, 790  # the court's panel: more than half the frame's width
FULL_FT = 50.6  # the whole half court's width with a step outside each sideline
FULL_VIEW = (-47.6, FULL_FT / 2, CW / FULL_FT)  # (x on the top edge, y on the left edge, px per ft)
MIN_FT, PAD_FT = 30.0, 5.0  # a zoomed view is never narrower; room kept around the role players
EDGE_X, EDGE_Y = (-47.9, 2.0), 25.6  # a view stays between these when it can
SS = 2  # the court's moving layer is drawn at twice its size and reduced: round dots, smooth lines
COURT_LEFT = (60, 112)
COURT_MID = ((W - CW) // 2, 112)
SIDE_X = COURT_LEFT[0] + CW + 50
SIDE_W = W - SIDE_X - 36
KICKER = 44  # px: a side panel's kicker, as the football film's small lines
DOT_FT, DOT_MAX = 0.85, 24.0  # a player's dot: its radius in ft, and in px at most
TRAIL_S = 1.0
SPEED, SLOW, SLOW_FRAMES, HOLD_S = 0.5, 0.25, 12, 1.4  # a drive's clock: see `drive_clock`
ROLE_NAMES = {"helper": "helper", "left": "his man, left", "second": "second helper", "driver": "driver"}
ROLE_COLOUR = {"helper": ORANGE, "left": GREEN, "second": GREEN, "driver": TEXT}


def rgb(colour: str) -> tuple[int, int, int]:
    return int(colour[1:3], 16), int(colour[3:5], 16), int(colour[5:7], 16)


def mix(colour: str, a: float, ground: str = BG) -> tuple[int, int, int]:
    """`colour` at opacity `a` over `ground`."""
    a = max(0.0, min(1.0, a))
    return tuple(round(g + (c - g) * a) for c, g in zip(rgb(colour), rgb(ground), strict=True))


def ease(t: float, start: float = 0.0, dur: float = 0.45) -> float:
    """0 before `start`, 1 after `start + dur`, a cubic ease-out between."""
    x = max(0.0, min(1.0, (t - start) / dur))
    return 1 - (1 - x) ** 3


def fetch_fonts(build: Path) -> dict[str, Path]:
    """The faces of FONTS under `build/fonts`, downloaded once and checked by sha256."""
    folder = build / "fonts"
    folder.mkdir(parents=True, exist_ok=True)
    out = {}
    for name, (url, digest) in FONTS.items():
        path = folder / url.rsplit("/", 1)[1]
        if not path.exists() or hashlib.sha256(path.read_bytes()).hexdigest() != digest:
            print(f"fetching {path.name} from {url}")
            try:
                with urllib.request.urlopen(url, timeout=60) as response:
                    data = response.read()
            except OSError as exc:
                raise SystemExit(f"could not fetch the font {path.name} from {url}: {exc}") from exc
            if hashlib.sha256(data).hexdigest() != digest:
                raise SystemExit(f"{path.name} from {url} does not match its sha256 in FONTS")
            path.write_bytes(data)
        out[name] = path
    return out


def wrap(text: str, face: ImageFont.FreeTypeFont, width: int = CAPTION_WIDTH) -> list[str]:
    """The caption in one line, or in two split where the longer is shortest; ValueError if two
    lines of `width` pixels do not hold it."""
    if face.getlength(text) <= width:
        return [text]
    ws = text.split()
    cuts = [(max(face.getlength(" ".join(ws[:k])), face.getlength(" ".join(ws[k:]))), k)
            for k in range(1, len(ws))]
    longest, k = min(cuts)
    if longest > width:
        raise ValueError(f"the caption does not fit two lines of {width} px: {text!r}")
    return [" ".join(ws[:k]), " ".join(ws[k:])]


def sentences(text: str) -> list[str]:
    """A section's words as the captions show them: one sentence each."""
    return [s.strip() for s in re.split(r"(?<=[.?!])\s+", text.strip()) if s.strip()]


def drive_clock(t: float, n_frames: int, fps: int = 25) -> float:
    """The drive's (fractional) frame `t` seconds into a loop: SPEED of real time, the last
    SLOW_FRAMES at SLOW, HOLD_S on the last frame, then again from the first."""
    last = n_frames - 1
    fast = max(0, last - SLOW_FRAMES)
    t_fast, t_slow = fast / fps / SPEED, (last - fast) / fps / SLOW
    t = t % (t_fast + t_slow + HOLD_S)
    if t < t_fast:
        return t * fps * SPEED
    if t < t_fast + t_slow:
        return fast + (t - t_fast) * fps * SLOW
    return float(last)


#: A whole chance in one shot: the part before the labelled one runs PRE times faster than it and
#: the part after it POST times faster; the last frame is held CHANCE_HOLD s (a share of a short
#: shot). If the labelled part would then run faster than real time, the part before is left out.
PRE, POST, CHANCE_HOLD, HOLD_SHARE = 3.0, 1.5, 1.0, 0.15
CAMERA_FRAMES = 20  # the view closes on the role players over these frames before the labelled part
SCREENS = ("pick", "off_ball_screen", "handoff")
UNNAMED = ("drive", "rebound")  # the provider's events the film does not name


def chance_clock(t: float, length: float, n_frames: int, win: tuple[int, int], fps: int = 25) -> float:
    """The chance's (fractional) frame `t` seconds into a shot `length` s long: the whole chance
    once, the labelled part `win` slowest (see PRE), then the last frame held."""
    a, b = win
    last = n_frames - 1
    run = length - min(CHANCE_HOLD, HOLD_SHARE * length)
    v = (a / PRE + (b - a) + (last - b) / POST) / run  # the labelled part's frames a second
    first = 0
    if v > fps:
        first, v = a, ((b - a) + (last - b) / POST) / run
    for start, end, speed in ((first, a, v * PRE), (a, b, v), (b, last, v * POST)):
        took = (end - start) / speed
        if t < took:
            return start + t * speed
        t -= took
    return float(last)


def chance_events(drive: dict) -> list[tuple[int, str, str]]:
    """The provider's events the film names over a whole chance, (frame, kind, words): the words
    are the viewer's without the provider's own terms in brackets; before the labelled part only
    the screens, and never the drive's start or a rebound."""
    return [(e["frame"], e["kind"], re.sub(r" \(.*\)$", "", e["text"])) for e in drive["events"]
            if e["kind"] not in UNNAMED and (e["kind"] in SCREENS or e["frame"] >= drive["win"][0])]


def clip_end(drive: dict) -> int:
    """The last frame of the clip the coach labelled: where the measure is taken."""
    return drive["win"][1] if "win" in drive else drive["n_frames"] - 1


def boxes_meet(a: tuple, b: tuple) -> bool:
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


def place_label(size: tuple[int, int], at: tuple[float, float], r: float, taken: list[tuple],
                bounds: tuple, prefer: int | None = None) -> tuple[int | None, tuple]:
    """Where a role's name of `size` sits beside the dot at `at`: the first of eight sides at four
    distances (the place it had, `prefer`, first) whose box stays inside `bounds` and meets none of `taken`.
    Returns (side, box); side None when every side meets something (the box is then the first)."""
    w, h = size
    sides = []
    for far in (0, 26, 56, 92):  # nearer first; a name set away from its dot gets a leader line
        g = r + 10 + far
        d = g * 0.75
        sides += [(g, -h / 2), (-g - w, -h / 2), (-w / 2, -g - h), (-w / 2, g), (d, -d - h), (-d - w, -d - h),
                  (d, d), (-d - w, d)]
    order = ([prefer] if prefer is not None else []) + [k for k in range(len(sides)) if k != prefer]
    first = None
    for k in order:
        x, y = at[0] + sides[k][0], at[1] + sides[k][1]
        box = (x, y, x + w, y + h)
        first = first or box
        inside = box[0] >= bounds[0] and box[1] >= bounds[1] and box[2] <= bounds[2] and box[3] <= bounds[3]
        if inside and not any(boxes_meet(box, t) for t in taken):
            return k, box
    return None, first


# ---------------------------------------------------------------- the strings


def strings(readme: str, n_drives: int) -> dict[str, object]:
    """Every word and number the film writes, from the README and the scores; the film checks
    them all against the README before it paints."""
    import check_readme as cr
    from second_help_figures import round_outcomes

    m = re.search(r"^\*\*(What I expected[^*]*?)\.\*\* (.+)$", readme, flags=re.M)
    if not m:
        raise ValueError("the README has no 'What I expected' paragraph")
    expect = re.split(r"(?<=\.) ", m.group(2).strip())
    if len(expect) != 2:
        raise ValueError(f"the README's expectation has {len(expect)} sentences, not 2")
    r3, r4, both = round_outcomes(3), round_outcomes(4), cr.after_last()
    show = json.loads((ROOT / "reports" / "showcase.json").read_text(encoding="utf-8"))
    s4 = cr.csv(cr.R4)
    row = lambda test, sample="with_doubtful": cr.r(s4, test, sample)  # noqa: E731
    auc3 = float(cr.r(cr.csv(cr.R3), "after_score_cover_gap_auc")["k1"])
    third, only = row("third_defender"), row("after_score_position_only")
    of = lambda k, n: f"{int(k)} of {int(n)}"  # noqa: E731
    return {
        "outcomes": {3: r3, 4: r4},
        "showcase": {"ids": {d["id"] for d in show["drives"]}, "say": show["meta"]["say"],
                     "titles": {d["case"].split("_")[1]: re.split(r"[;:,] (?:and )?", d["title"], maxsplit=1)
                                for d in show["drives"]}},
        "title": ["PySport x SkillCorner Analytics Cup 2.0", "Who helps the helper?",
                  "A coach's labels on SkillCorner's open tracking of ten Liga ACB games"],
        "chance": "green: the part I labelled",
        "question": ["When a defender steps out to stop a drive,", "who covers the man he leaves?"],
        "hard": {"kicker": "A help looks like", "coverage": ["a ball-screen", "coverage"], "switch": ["a switch"],
                 "fake": ["one fake step"], "fake_kicker": "A short help can be",
                 "coverage_sub": re.sub(r"^it is ", "", show["hard_example"]["title"].split(": ", 1)[1]),
                 "marks": {"pick": "ball screen", "off_ball_screen": "off-ball screen"},
                 "fake_sub": ["The data has a dot per player,", "not a body."]},
        "rule": ["No rule I wrote", "clearly beat", "\u201cnobody ever helps\u201d."],
        "eye": ["So the ground truth here", "is my eye."],
        "blockers": ["Why it is hard", [
            "a screen or handoff around {} of my {} drives".format(*cr.screens_around(cr.csv(cr.CONTEXT))),
            "a stunt needs a body, not a dot",
            "a zone is not told from man-to-man",
            "{either} of {drives} drives: a player is an estimate".format(**cr.untracked(cr.csv(cr.UNTRACKED))),
            f"I agree with myself on {cr.in_100(cr.second_look7(cr.csv(cr.LOOK7), 'first'))} in 100",
            f"a model of my labels: {cr.in_100(cr.second_look7(cr.csv(cr.LOOK7), 'model'))} in 100"]],
        "expect": [m.group(1), *expect],
        "label": ["One page, positions only", "Who helps", "The help is", "Who covers his man",
                  "Does the helper go back"],
        "seen": [f"{cr.round3_drives()} drives I had already seen",
                 of(r3["last"]["second"], r3["last"]["n"]), "after the last man's help",
                 of(r3["corta"]["second"], r3["corta"]["n"]), "after a short help",
                 "but I had seen those clips before"],
        "again": [str(cr.N_DRIVES), "drives I had never seen", "So I did it again."],
        "bars": {
            "kicker": f"Round 4 · {cr.N_DRIVES} drives I had never seen",
            "title": "It replicated, narrowly.",
            "p": f"one-sided Fisher exact test, p {float(row('second_after_last_vs_corta')['p']):.3f}",
            "rows": ["after the last man's help", "after a short help"],
            "second": [of(r4["last"]["second"], r4["last"]["n"]), of(r4["corta"]["second"], r4["corta"]["n"])],
            "second_sub": "somebody took his man",
            "back_title": "After a short help, the helper goes back.",
            "back": [of(r4["last"]["back"], r4["last"]["n"]), of(r4["corta"]["back"], r4["corta"]["n"])],
            "back_sub": "the helper went back to his man",
            "who_title": "Who helps the helper?",
            "who": of(both["beaten"], both["second"]),
            "who_sub": ["the beaten defender,", "second helps after the last man's help, both rounds"],
            "legend": ["the beaten defender takes him", "a third defender rotates",
                       "the helper goes back himself", "nobody"],
            "before": f"On drives I had already seen: {of(r3['last']['second'], r3['last']['n'])} against "
                      f"{of(r3['corta']['second'], r3['corta']['n'])}",
        },
        "fig": ["After the last man's help", "The beaten defender", "takes his man.",
                f"A third defender alone: {of(third['k1'], third['n1'])} against {of(third['k2'], third['n2'])}.",
                "It did not replicate."],
        "measure": ["Tracking, where the clip ends", "Who is nearer", "the man left?",
                    "the helper", "the nearest other defender", "nearer"],
        "strip": {
            "kicker": "Tracking, where the clip ends",
            "title": ["Is another defender nearer", "the man left than the helper?"],
            "lanes": ["I marked a second help", "I marked nobody"],
            "axis": ["the helper is the nearest", "another defender is nearer"],
            "auc": f"{float(row('cover_gap_auc')['k1']):.2f}",
            "auc_sub": ["AUC, round 4", "fixed before the labels", f"round 3: {auc3:.2f}"],
            "alone": f"From positions alone: {of(only['k1'], only['n1'])} against {of(only['k2'], only['n2'])}. "
                     "The contrast fades.",
        },
        "alone": ["For a staff: the exceptions", str(both["n"] - both["second"]), f"times in {both['n']}",
                  "the last man stepped out", "and nobody took his man"],
        "provider": [("small", "For the data provider"), ("title", "The second help is an event"),
                     ("title", "to add once the first is detected.")],
        "limits": [("small", "The limits"), ("title", "One labeller. Small samples."),
                   ("plain", "Man-to-man assumed. Next comes another coach.")],
        "open": [("small", "Open source under MIT"), ("title", "One command checks"),
                 ("title", "every number"), ("code", "uv run python scripts/reproduce.py"),
                 ("space", ""), ("plain", "A kit to label your own team's drives"),
                 ("code", "uv run python scripts/label_kit.py sample"),
                 ("space", ""), ("plain", f"{cr.first_help_drives()} labelled drives: a benchmark for help detectors")],
        "close": [("lead", "Who helps the helper?"), ("title", "Label your drives."),
                  ("title", "Check your rotations."), ("space", ""),
                  ("url", "github.com/javiersr1996/who-helps-the-helper"),
                  ("small", f"Watch the {n_drives} drives: javiersr1996.github.io/who-helps-the-helper"),
                  ("small", "Presented by Javier Sánchez Rueda"),
                  ("faint", "Code and labels under MIT · Data: SkillCorner open data, Liga ACB")],
    }


def flat(value: object) -> list[str]:
    """Every string inside a value of `strings`."""
    if isinstance(value, str):
        return [value]
    if isinstance(value, dict):
        return [s for k, v in value.items() if k != "outcomes" for s in flat(v)]
    if isinstance(value, (list, tuple)):
        return [s for v in value for s in flat(v)]
    return []


CARD_STYLE = {  # style: face, size in px, colour
    "title": ("heading", 84, TEXT), "url": ("heading", 56, GREEN), "plain": ("label", 52, TEXT),
    "lead": ("label", 52, TEXT), "small": ("label", 40, MUTED), "faint": ("label", 34, FAINT),
    "space": ("label", 26, BG), "code": ("body", 38, GREEN),
}


# ---------------------------------------------------------------- the painter


class Painter:
    def __init__(self, strs: dict, drives: dict[str, dict], picks: dict[str, str], fonts: dict[str, Path]):
        self.s, self.drives, self.picks, self.paths = strs, drives, picks, fonts
        self._faces: dict[tuple[str, int], ImageFont.FreeTypeFont] = {}
        self._courts: dict[tuple, Image.Image] = {}
        self.sides: dict[tuple[str, str], int | None] = {}
        self.views: dict[tuple[str, int], tuple[float, float, float]] = {}
        self.group_length = 0.0  # s: how long the group on screen lasts (a whole chance is fitted to it)
        self.outside: list[str] = []  # frames where a role player left the court's panel
        self.court_share: float | None = None  # of the last frame: the court's share of its width
        self.overlaps: list[str] = []
        self.label_boxes: list[tuple] = []  # of the last court painted: (role, box)
        self.dot_boxes: list[tuple] = []
        self._gaps = None

    # ---- type

    def face(self, name: str, size: int) -> ImageFont.FreeTypeFont:
        key = (name, size)
        if key not in self._faces:
            self._faces[key] = ImageFont.truetype(str(self.paths[name]), size)
        return self._faces[key]

    def text(self, d: ImageDraw.ImageDraw, xy, text: str, face: str, size: int, colour: str, a: float = 1.0,
             anchor: str = "la", ground: str = BG) -> None:
        if a > 0.01 and text:
            d.text(xy, text, font=self.face(face, size), fill=mix(colour, a, ground), anchor=anchor)

    def rule(self, d: ImageDraw.ImageDraw, x: float, y: float, a: float = 1.0, w: int = 60) -> None:
        d.rectangle((x, y, x + w * ease(a, 0, 1), y + 5), fill=mix(GREEN, a))

    def base(self) -> Image.Image:
        img = Image.new("RGB", (W, H), BG)
        d = ImageDraw.Draw(img)
        d.rectangle((24, 40, 58, 44), fill=GREEN)
        for k, word in enumerate(THEME):
            d.text((24, 54 + 28 * k), word, font=self.face("heading", 22), fill=GREEN)
        return img

    def caption(self, img: Image.Image, text: str, a: float = 1.0) -> None:
        face = self.face("body", CAPTION_SIZE)
        lines = wrap(text, face)
        d = ImageDraw.Draw(img)
        y = CAPTION_BOTTOM - CAPTION_LEADING * len(lines)
        for k, line in enumerate(lines):
            d.text((W / 2, y + CAPTION_LEADING * k), line, font=face, fill=mix(TEXT, a), anchor="ma")

    # ---- the court

    def view(self, drive: dict, first: int = 0) -> tuple[float, float, float]:
        """Where the court is looked at for this drive: (the x on the panel's top edge, the y on
        its left edge, px per ft). The window holds every role player on every frame from `first`
        on with PAD_FT around, is at least MIN_FT wide and stays on the half court when it can."""
        if (drive["id"], first) not in self.views:
            handler = next(p["index"] for p in drive["players"] if p["handler"])
            second = None if drive["second"] == "none" else int(drive["second"])
            slots = [s for s in (handler, drive["helper_index"], drive["man_left_index"], second) if s is not None]
            xs = [f[s][0] for f in drive["players_xy"][first:] for s in slots]
            ys = [f[s][1] for f in drive["players_xy"][first:] for s in slots]
            wide = max(MIN_FT, max(ys) - min(ys) + 2 * PAD_FT, (max(xs) - min(xs) + 2 * PAD_FT) * CW / CH)
            deep = wide * CH / CW
            y_mid = (max(ys) + min(ys)) / 2
            y_mid = 0.0 if wide >= 2 * EDGE_Y else max(-EDGE_Y + wide / 2, min(EDGE_Y - wide / 2, y_mid))
            x_top = max(EDGE_X[0], min(EDGE_X[1] - deep, (max(xs) + min(xs)) / 2 - deep / 2))
            x_top = min(x_top, min(xs) - 2.0)
            self.views[(drive["id"], first)] = (x_top, y_mid + wide / 2, CW / wide)
        return self.views[(drive["id"], first)]

    def camera(self, drive: dict, f: float) -> tuple[float, float, float]:
        """The view of a whole chance at frame `f`: every role player of the whole chance, closing
        over CAMERA_FRAMES on those of the labelled part and what follows it."""
        a = drive["win"][0]
        lead = min(CAMERA_FRAMES, a)
        u = 1.0 if not lead else max(0.0, min(1.0, (f - (a - lead)) / lead))
        if u in (0.0, 1.0):
            return self.view(drive, a if u else 0)
        u = u * u * (3 - 2 * u)
        return tuple(w + (c - w) * u for w, c in zip(self.view(drive), self.view(drive, a), strict=True))

    def court(self, dim: float, view: tuple[float, float, float]) -> Image.Image:
        """The court's lines, basket on top, in `view`, at opacity `dim` over the ground."""
        if (dim, view) not in self._courts:
            if view != FULL_VIEW and view not in self.views.values():
                self._courts = {k: v for k, v in self._courts.items() if k[1] == FULL_VIEW or k[1] in self.views.values()}
            x_top, y_left, scale = view
            s = scale * SS
            img = Image.new("RGB", (CW * SS, CH * SS), mix(FLOOR, dim))
            d = ImageDraw.Draw(img)
            px = lambda x, y: ((y_left - y) * s, (x - x_top) * s)  # noqa: E731
            line, lw = mix(AXES, dim), 3 * SS // 2
            half, key_half, key_len = COURT_W / 2, 8.04, 19.03
            d.rectangle((*px(BASELINE_X, key_half), *px(BASELINE_X + key_len, -key_half)), fill=mix(PAINT, dim), outline=line, width=lw)
            d.rectangle((*px(BASELINE_X, half), *px(0.0, -half)), outline=line, width=lw)

            def arc(cx, cy, r, a0, a1, n=96):
                pts = [px(cx + r * math.cos(a0 + (a1 - a0) * k / n), cy + r * math.sin(a0 + (a1 - a0) * k / n)) for k in range(n + 1)]
                d.line(pts, fill=line, width=lw, joint="curve")

            arc(BASELINE_X + key_len, 0, 5.91, 0, 2 * math.pi)
            arc(0, 0, 5.91, math.pi / 2, 3 * math.pi / 2)
            r3, side3 = 22.15, 21.65
            a3 = math.asin(side3 / r3)
            x3 = RIM_X + math.sqrt(r3 * r3 - side3 * side3)
            for sgn in (1, -1):
                d.line([px(BASELINE_X, sgn * side3), px(x3, sgn * side3)], fill=line, width=lw)
            arc(RIM_X, 0, r3, -a3, a3)
            arc(RIM_X, 0, 4.1, -math.pi / 2, math.pi / 2, 48)
            d.line([px(BASELINE_X + 3.94, 2.95), px(BASELINE_X + 3.94, -2.95)], fill=mix(MUTED, dim), width=3 * SS)
            arc(RIM_X, 0, 0.75, 0, 2 * math.pi, 32)
            self._courts[(dim, view)] = img.resize((CW, CH), Image.LANCZOS)
        return self._courts[(dim, view)]

    def paint_court(self, img: Image.Image, origin: tuple[int, int], drive: dict, f: float, roles: dict[str, float],
                    dim: float = 1.0, measure: float = 0.0, names: bool = True, key: str = "", full: bool = False,
                    chance: bool = False) -> None:
        """The drive at (fractional) frame `f` on `img`: trails, ten dots and the ball; `roles`
        gives each role shown its opacity; `measure` in 0..1 draws the two distances on. Zoomed
        on the role players (`view`) unless `full`. `chance`: the drive is a whole chance, so the
        view follows it (`camera`) and the provider's events are named over a timeline."""
        ox, oy = origin
        frames, last = drive["players_xy"], drive["n_frames"] - 1
        f = max(0.0, min(float(last), f))
        view = FULL_VIEW if full else self.camera(drive, f) if chance else self.view(drive)
        x_top, y_left, scale = view
        img.paste(self.court(dim, view), origin)
        s = scale * SS
        layer = Image.new("RGBA", (CW * SS, CH * SS), (0, 0, 0, 0))
        d = ImageDraw.Draw(layer)

        def pos(slot: int, at: float) -> tuple[float, float]:
            at = max(0.0, min(float(last), at))
            k = min(last - 1, int(at)) if last else 0
            u = at - k
            (x0, y0), (x1, y1) = frames[k][slot], frames[min(last, k + 1)][slot]
            return (y_left - (y0 + (y1 - y0) * u)) * s, ((x0 + (x1 - x0) * u) - x_top) * s

        handler = next(p["index"] for p in drive["players"] if p["handler"])
        second = None if drive["second"] == "none" else int(drive["second"])
        who = {"helper": drive["helper_index"], "left": drive["man_left_index"], "second": second, "driver": handler}
        role_of = {slot: name for name, slot in who.items() if slot is not None and roles.get(name, 0) > 0}
        dot = min(DOT_FT * scale, DOT_MAX)
        r = dot * SS
        back = TRAIL_S * drive["fps"]
        for slot in range(10):
            name = role_of.get(slot)
            col = ROLE_COLOUR[name] if name else (MUTED if slot >= 5 else FAINT)
            n = 14
            pts = [pos(slot, f - back * (1 - k / n)) for k in range(n + 1)]
            for k in range(n):
                a = (k + 1) / n * (0.85 if name else 0.4) * dim
                d.line([pts[k], pts[k + 1]], fill=(*rgb(col), round(255 * a)), width=round((6 if name else 3) * SS))
        self.dot_boxes, centres = [], {}
        k0 = min(last, round(f))
        for slot in range(10):
            x, y = pos(slot, f)
            centres[slot] = (x, y)
            name = role_of.get(slot)
            seen = drive["detected"][k0][slot]
            a = dim * (1.0 if seen else 0.45)
            if name in ("helper", "second"):
                w = roles[name]
                for mult, ga in ((2.6, 22), (2.0, 38), (1.5, 60)):
                    d.ellipse((x - r * mult, y - r * mult, x + r * mult, y + r * mult), fill=(*rgb(ROLE_COLOUR[name]), round(ga * w * dim)))
                d.ellipse((x - r, y - r, x + r, y + r), fill=(*mix(ROLE_COLOUR[name], w, MUTED), round(255 * dim)))
            elif slot >= 5:
                d.ellipse((x - r, y - r, x + r, y + r), fill=(*rgb(MUTED), round(255 * a)))
            else:
                d.ellipse((x - r, y - r, x + r, y + r), fill=(*rgb(FLOOR), round(255 * dim)), outline=(*rgb(MUTED), round(255 * a)), width=round(3 * SS))
            if name in ("left", "driver"):
                rr, w = r * 1.55, roles[name]
                d.ellipse((x - rr, y - rr, x + rr, y + rr), outline=(*rgb(ROLE_COLOUR[name]), round(255 * w * dim)), width=round(4 * SS))
            self.dot_boxes.append((ox + (x - r) / SS, oy + (y - r) / SS, ox + (x + r) / SS, oy + (y + r) / SS))
            if name and not (r <= x <= CW * SS - r and r <= y <= CH * SS - r):
                self.outside.append(f"{key}: the {name} is out of the court's frame at frame {f:.1f}")
        ball = drive["ball_xy"][k0]
        if ball:
            bx, by = (y_left - ball[1]) * s, (ball[0] - x_top) * s
            br = r * 0.42
            d.ellipse((bx - br, by - br, bx + br, by + br), fill=(255, 255, 255, round(255 * dim)))
        if measure > 0 and who["left"] is not None:
            from label_round3 import nearest_other

            target = centres[who["left"]]
            other = nearest_other({"players_xy": frames[: clip_end(drive) + 1]}, who["helper"], who["left"])
            e = ease(measure, 0, 1)
            for slot, col, dash in ((who["helper"], ORANGE, True), (other, GREEN, False)):
                x0, y0 = centres[slot]
                x1, y1 = x0 + (target[0] - x0) * e, y0 + (target[1] - y0) * e
                if dash:
                    n = max(2, round(math.hypot(x1 - x0, y1 - y0) / (14 * SS)))
                    for k in range(0, n, 2):
                        d.line([(x0 + (x1 - x0) * k / n, y0 + (y1 - y0) * k / n),
                                (x0 + (x1 - x0) * (k + 1) / n, y0 + (y1 - y0) * (k + 1) / n)], fill=(*rgb(col), 255), width=5 * SS)
                else:
                    d.line([(x0, y0), (x1, y1)], fill=(*rgb(col), 255), width=5 * SS)
        small = layer.resize((CW, CH), Image.LANCZOS)
        img.paste(small, origin, small)
        self.label_boxes = []
        if not names:
            return
        self.court_share = CW / W
        dr = ImageDraw.Draw(img)
        if drive["id"] in self.s["showcase"]["ids"]:
            self.text(dr, (ox + CW, oy - 40), self.s["showcase"]["say"], "label", 28, FAINT, anchor="ra")
        elif drive.get("round") == 5:  # the drive the provider does not list: drawn, never counted
            self.text(dr, (ox + CW, oy - 40), UNLISTED_SAY, "label", 28, FAINT, anchor="ra")
        face = self.face("heading", 30)
        bounds = (ox + 4, oy + 4, ox + CW - 4, oy + CH - (96 if chance else 4))
        if chance:
            self.timeline(dr, origin, drive, f, dim)
        taken = [(b[0] - 3, b[1] - 3, b[2] + 3, b[3] + 3) for b in self.dot_boxes]
        for name in ("helper", "second", "left", "driver"):
            slot = who[name]
            if slot is None or roles.get(name, 0) <= 0 or (name == "second" and slot == who["helper"]):
                continue
            label = ROLE_NAMES[name]
            if name == "second":
                label = "beaten defender" if slot == drive["handler_def_index"] else "third defender"
            lft, t, rgt, b = face.getbbox(label)
            at = (ox + centres[slot][0] / SS, oy + centres[slot][1] / SS)
            side, box = place_label((rgt - lft + 8, b - t + 8), at, dot * (1.55 if name in ("left", "driver") else 1.0), taken, bounds, self.sides.get((key, name)))
            if side is None:
                self.overlaps.append(f"{key}: no clear side for {label!r} at frame {f:.1f}")
            self.sides[(key, name)] = side
            taken.append(box)
            self.label_boxes.append((name, box))
            if side is not None and side >= 8:
                cx, cy = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
                dr.line([at, (min(max(at[0], box[0]), box[2]) if abs(cx - at[0]) > abs(cy - at[1]) else cx,
                              min(max(at[1], box[1]), box[3]) if abs(cx - at[0]) <= abs(cy - at[1]) else cy)],
                        fill=mix(ROLE_COLOUR[name], 0.55 * roles[name] * dim, FLOOR), width=2)
            dr.text((box[0] + 4 - lft, box[1] + 4 - t), label, font=face, fill=mix(ROLE_COLOUR[name], roles[name] * dim, FLOOR))

    def timeline(self, d: ImageDraw.ImageDraw, origin: tuple[int, int], drive: dict, f: float, dim: float = 1.0) -> None:
        """The whole chance along the court's foot: the labelled part in green, a tick an event
        the film names, where the play is now, and above it the last event's words."""
        ox, oy = origin
        x0, x1, y = ox + 28, ox + CW - 28, oy + CH - 30
        at = lambda k: x0 + (x1 - x0) * k / (drive["n_frames"] - 1)  # noqa: E731
        d.rectangle((x0, y, x1, y + 6), fill=mix(AXES, 0.7 * dim, FLOOR))
        d.rectangle((at(drive["win"][0]), y, at(drive["win"][1]), y + 6), fill=mix(GREEN, 0.55 * dim, FLOOR))
        self.text(d, (x1, y - 44), self.s["chance"], "label", 26, FAINT, dim, anchor="ra", ground=FLOOR)
        now = None
        for frame, kind, words_ in chance_events(drive):
            colour = ORANGE if kind in SCREENS else TEXT
            d.rectangle((at(frame) - 2, y - 8, at(frame) + 2, y + 14), fill=mix(colour, (1.0 if frame <= f else 0.45) * dim, FLOOR))
            if frame <= f:
                now = (frame, colour, words_)
        d.ellipse((at(f) - 8, y - 5, at(f) + 8, y + 11), fill=mix(TEXT, dim, FLOOR))
        if now:
            _, colour, words_ = now
            d.rectangle((x0, y - 58, x0 + 6, y - 20), fill=mix(colour, dim, FLOOR))
            self.text(d, (x0 + 20, y - 62), words_, "heading", 36, colour, dim, ground=FLOOR)

    # ---- the panels

    def fit(self, text: str, size: int, width: int = SIDE_W) -> list[str]:
        """`text` in as few lines of `width` px as hold it, in the heading face at `size`."""
        face, lines = self.face("heading", size), [""]
        for word in text.split():
            trial = (lines[-1] + " " + word).strip()
            if face.getlength(trial) <= width or not lines[-1]:
                lines[-1] = trial
            else:
                lines.append(word)
        return lines

    def side(self, d: ImageDraw.ImageDraw, kicker: str, lines: list[tuple[str, str]], a: float, y: int = 190) -> int:
        """A side panel beside the court: the rule, a kicker and big lines (text, colour); the y after."""
        self.rule(d, SIDE_X, y, a)
        self.text(d, (SIDE_X, y + 24), kicker, "label", KICKER, MUTED, a)
        y += 96
        for line, colour in lines:
            for part in self.fit(line, 58):
                self.text(d, (SIDE_X, y), part, "heading", 58, colour, a)
                y += 74
        return y

    def case(self, d: ImageDraw.ImageDraw, which: str, a: float, colour: str) -> int:
        """The side panel of a drive the coach chose: its title, the first half as the kicker."""
        first, rest = self.s["showcase"]["titles"][which]
        return self.side(d, first, [(rest, colour)], a)

    def card(self, img: Image.Image, lines: list[tuple[str, str]], shown: int, t_in: list[float], top: int | None = None) -> None:
        """Centred lines as the football film's cards: (style, text); line k comes in with t_in[k]."""
        d = ImageDraw.Draw(img)
        heights = [round(CARD_STYLE[style][1] * 1.3) for style, _ in lines]
        y = top if top is not None else (CAPTION_TOP - sum(heights)) // 2 + 10
        self.rule(d, W / 2 - 30, y - 26, ease(t_in[0], 0, 0.4))
        for k, ((style, text), h) in enumerate(zip(lines, heights, strict=True)):
            if k < shown:
                face, size, colour = CARD_STYLE[style]
                self.text(d, (W / 2, y), text, face, size, colour, ease(t_in[k], 0, 0.4), anchor="ma")
            y += h

    def drive_of(self, role: str) -> dict:
        return self.drives[self.picks[role]]

    def clock(self, role: str, t: float) -> tuple[dict, float]:
        drive = self.drive_of(role)
        return drive, drive_clock(t, drive["n_frames"], drive["fps"])

    def chance(self, role: str, t: float) -> tuple[dict, float]:
        """The whole chance of a drive the coach chose, fitted once to the group on screen."""
        drive = self.drive_of(role)
        return drive, chance_clock(t, self.group_length, drive["n_frames"], drive["win"], drive["fps"])

    def ambient(self, img: Image.Image, role: str, t: float) -> None:
        drive, f = self.clock(role, t)
        self.paint_court(img, COURT_MID, drive, f, {}, dim=0.22, names=False, full=True)

    def frame(self, what: str, st: dict[str, float], length: float, group_length: float | None = None) -> Image.Image:
        group, stage = what.split(":")
        t = max(st.values())  # the group's clock
        self.group_length = length if group_length is None else group_length
        img = self.base()
        self.label_boxes, self.dot_boxes, self.court_share = [], [], None
        getattr(self, f"g_{group}")(img, ImageDraw.Draw(img), stage, st, t, st[stage], length)
        return img

    def g_open(self, img, d, stage, st, t, now, length):
        self.ambient(img, "beaten", t)
        if stage == "q":
            a = ease(now, 0.2, 0.6)
            self.rule(d, W / 2 - 30, 330, a)
            self.text(d, (W / 2, 370), self.s["question"][0], "label", 56, TEXT, a, anchor="ma")
            self.text(d, (W / 2, 450), self.s["question"][1], "heading", 96, TEXT, ease(now, 0.9, 0.6), anchor="ma")
        else:
            kicker, title, sub = self.s["title"]
            a = ease(now, 0, 0.5)
            self.rule(d, W / 2 - 30, 330, a)
            self.text(d, (W / 2, 362), kicker, "label", 44, MUTED, a, anchor="ma")
            self.text(d, (W / 2, 424), title, "heading", 132, GREEN, a, anchor="ma")
            self.text(d, (W / 2, 604), sub, "label", 44, TEXT, ease(now, 0.5, 0.5), anchor="ma")

    def g_intro(self, img, d, stage, st, t, now, length):
        drive, f = self.chance("beaten", t)
        roles = {"driver": 1.0, "helper": ease(t, 0.5, 0.5), "left": ease(t, 1.1, 0.5), "second": ease(t, 1.7, 0.5)}
        self.paint_court(img, COURT_LEFT, drive, f, roles, key="intro", chance=True)
        self.case(d, "beaten", ease(t, 0, 0.45), GREEN)

    def hard(self, img, d, key: str, t: float) -> None:
        """One round-2 drive from its start, with what it looks like in big type."""
        drive, s = self.drive_of(key), self.s["hard"]
        f = min(drive["n_frames"] - 1.0, max(0.0, drive["drive_start_index"] - 6 + t * drive["fps"] * 0.8))
        roles = {"driver": 1.0} | ({"helper": ease(t, 0.3, 0.5)} if drive["helper_index"] is not None else {})
        self.paint_court(img, COURT_LEFT, drive, f, roles, key=key)
        a = ease(t, 0, 0.3)
        y = self.side(d, s["fake_kicker"] if key == "fake" else s["kicker"], [(line, ORANGE) for line in s[key]], a)
        if key == "coverage":
            lines = self.fit(s["coverage_sub"], 40)
            if len(lines) <= 2:
                for k, line in enumerate(lines):
                    self.text(d, (SIDE_X, y + 30 + 54 * k), line, "label", 40, MUTED, ease(t, 0.5, 0.5))
            ox, oy = COURT_LEFT
            for at, kind in drive.get("marks", ()):  # the provider's screens, named as they happen
                since = (f - at) / drive["fps"]
                if since >= 0:
                    n = [k for _, k in drive["marks"]].index(kind)
                    a2 = ease(since, 0, 0.25)
                    d.rectangle((ox + 28, oy + CH - 150 + 60 * n, ox + 34, oy + CH - 106 + 60 * n), fill=mix(ORANGE, a2, FLOOR))
                    self.text(d, (ox + 48, oy + CH - 152 + 60 * n), s["marks"][kind], "heading", 40, ORANGE, a2, ground=FLOOR)
        if key == "fake":
            for k, line in enumerate(s["fake_sub"]):
                self.text(d, (SIDE_X, y + 40 + 60 * k), line, "label", 44, TEXT if k == 0 else MUTED, ease(t, 1.6 + 0.3 * k, 0.5))

    def g_hard1(self, img, d, stage, st, t, now, length):
        self.hard(img, d, "coverage", t)

    def g_hard2(self, img, d, stage, st, t, now, length):
        self.hard(img, d, "switch", t)

    def g_hard3(self, img, d, stage, st, t, now, length):
        self.hard(img, d, "fake", t)

    def g_court1(self, img, d, stage, st, t, now, length):
        drive, f = self.chance("beaten", t)
        eye = st.get("eye")
        roles = {"driver": 1.0} | ({} if eye is None else {"helper": ease(eye, 0.2, 0.6)})
        self.paint_court(img, COURT_LEFT, drive, f, roles, key="court1", chance=True)
        a = ease(now, 0, 0.45)
        if stage == "rule":
            k, one, two = self.s["rule"]
            self.side(d, k, [(one, TEXT), (two, ORANGE)], a)
        elif stage == "hard":  # what stands in the way, one line at a time while the model is said
            k, lines = self.s["blockers"]
            self.rule(d, SIDE_X, 190, a)
            self.text(d, (SIDE_X, 214), k, "label", KICKER, MUTED, a)
            y, step = 290, (length - 1.0) / len(lines)
            for j, line in enumerate(lines):
                b = ease(now, 0.2 + step * j, 0.4)
                last = j >= len(lines) - 2
                for part in self.fit(line, 36):
                    self.text(d, (SIDE_X, y), part, "heading", 36, ORANGE if last else TEXT, b)
                    y += 46
                y += 18
        else:
            k, one = self.s["eye"]
            self.side(d, k, [(one, GREEN)], a)

    def g_expect(self, img, d, stage, st, t, now, length):
        head, one, two = self.s["expect"]
        self.rule(d, 240, 290, ease(st["0"], 0, 0.4))
        self.text(d, (240, 316), head, "label", 48, MUTED, ease(st["0"], 0, 0.4))
        for k, line in enumerate((one, two)):
            when = st.get(str(k + 1))
            if when is None:
                continue
            a, colour = ease(when, 0, 0.5), ORANGE if k == 0 else GREEN  # he goes back; somebody takes his man
            first, rest = line.split(", so ")
            y = 430 + 220 * k
            d.rectangle((240, y + 10, 246, y + 160), fill=mix(colour, a))
            self.text(d, (276, y), first + ",", "heading", 72, TEXT, a)
            self.text(d, (276, y + 90), "so " + rest, "heading", 72, colour, ease(when, 0.5, 0.5))

    def g_label(self, img, d, stage, st, t, now, length):
        drive, f = self.clock("labelled", t)
        head, *questions = self.s["label"]
        step = max(0.6, (length - 1.0) / 4)
        shown = [ease(now, 0.4 + step * k, 0.4) for k in range(4)]
        answers = ["the orange one", "short help" if drive["type"] == "corta" else "the last man's",
                   "nobody" if drive["second"] == "none" else "the green one", "yes" if drive["back"] else "no"]
        roles = {"driver": 1.0, "helper": shown[0], "left": shown[2], "second": shown[2]}
        self.paint_court(img, COURT_LEFT, drive, f, roles, key="label")
        self.rule(d, SIDE_X, 150, ease(now, 0, 0.4))
        self.text(d, (SIDE_X, 174), head, "label", KICKER, MUTED, ease(now, 0, 0.4))
        for k, (q, ans) in enumerate(zip(questions, answers, strict=True)):
            y, a = 270 + 150 * k, shown[k]
            if a <= 0.01:
                continue
            d.rounded_rectangle((SIDE_X, y, SIDE_X + 640, y + 126), radius=14, fill=mix(PAINT, a), outline=mix(AXES, a), width=2)
            self.text(d, (SIDE_X + 26, y + 14), f"{q}?", "label", 34, MUTED, a, ground=PAINT)
            self.text(d, (SIDE_X + 26, y + 58), ans, "heading", 50, ORANGE if k in (0, 3) else GREEN, ease(now, 0.4 + step * k + 0.3, 0.3), ground=PAINT)

    def g_seen(self, img, d, stage, st, t, now, length):
        kicker, a_num, a_lab, b_num, b_lab, stamp = self.s["seen"]
        r3 = self.s["outcomes"][3]
        self.rule(d, W / 2 - 30, 190, ease(now, 0, 0.4))
        self.text(d, (W / 2, 218), kicker, "label", 52, MUTED, ease(now, 0, 0.4), anchor="ma")
        for k, (num, lab, kind, when) in enumerate(((a_num, a_lab, "last", 0.15), (b_num, b_lab, "corta", 0.3))):
            cx, a = 560 + 800 * k, ease(now, when * length, 0.5)
            self.text(d, (cx, 350), num, "heading", 160, MUTED, a, anchor="ma")
            self.text(d, (cx, 550), lab, "label", 44, FAINT, a, anchor="ma")
            share = r3[kind]["second"] / r3[kind]["n"]
            d.rectangle((cx - 260, 630, cx + 260, 646), fill=mix(AXES, a * 0.6))
            d.rectangle((cx - 260, 630, cx - 260 + 520 * share * ease(now, when * length, 0.9), 646), fill=mix(MUTED, a))
        a = ease(now, 0.5 * length, 0.4)
        d.rectangle((W / 2 - 520, 742, W / 2 + 520, 746), fill=mix(ORANGE, a))
        self.text(d, (W / 2, 770), stamp, "heading", 56, ORANGE, a, anchor="ma")

    def g_again(self, img, d, stage, st, t, now, length):
        num, lab, lead = self.s["again"]
        a = ease(now, 0, 0.4)
        self.rule(d, 300, 300, a)
        self.text(d, (300, 326), lead, "label", 52, MUTED, a)
        self.text(d, (300, 380), num, "heading", 300, GREEN, a)
        self.text(d, (300, 720), lab, "heading", 72, TEXT, ease(now, 0.4, 0.4))
        n, cols = int(num), 10
        for k in range(n):
            x, y = 1020 + (k % cols) * 70, 330 + (k // cols) * 74
            fall = ease(now, 0.3 + 0.035 * k, 0.35)
            if fall > 0.01:
                yy = y - 60 * (1 - fall)
                d.ellipse((x - 20, yy - 20, x + 20, yy + 20), fill=mix(GREEN, fall * 0.9))

    def bar(self, d, x, y, w, h, counts: dict, grow: float, lit: set[str], dimmed: float) -> None:
        """One stacked bar of the four outcomes; `grow` in 0..4 fills them one after another."""
        d.rectangle((x, y, x + w, y + h), fill=mix(AXES, 0.22))
        at = x
        for k, key in enumerate(OUTCOME):
            full = w * counts[key] / counts["n"]
            part = full * max(0.0, min(1.0, grow - k))
            if part >= 4:
                a = 1.0 if key in lit else dimmed
                d.rectangle((at, y, at + part - 3, y + h), fill=mix(OUTCOME[key], a))
                if part >= full - 0.5 and counts[key]:
                    self.text(d, (at + full / 2, y + h / 2), str(counts[key]), "heading", 48, BG if key in ("beaten", "back") else TEXT, a, anchor="mm", ground=OUTCOME[key])
            at += full

    def g_bars(self, img, d, stage, st, t, now, length):
        s, r4 = self.s["bars"], self.s["outcomes"][4]
        mode = "who" if "who" in st else "second"
        mode_t = st.get(mode, t)
        self.rule(d, 200, 96, ease(t, 0, 0.4))
        self.text(d, (200, 120), s["kicker"], "label", KICKER, MUTED, ease(t, 0, 0.4))
        self.text(d, (200, 180), s["who_title"] if mode == "who" else s["title"], "heading", 80, TEXT, ease(mode_t if mode == "who" else t, 0.1, 0.5))
        if mode == "second":
            self.text(d, (200, 284), s["p"], "label", 34, FAINT, ease(t, 0.6, 0.5))
        lit = set(OUTCOME) if mode == "second" else {"beaten"}
        dimmed = 1.0 if mode == "second" else 1.0 - 0.72 * ease(mode_t, 0, 0.5)
        grows = [st.get("1"), st.get("2")]
        for k, kind in enumerate(("last", "corta")):
            y = 400 + 230 * k
            grow = 0.0 if grows[k] is None else 4 * ease(grows[k], 0, 1.3)
            self.text(d, (200, y - 58), f"{s['rows'][k]} · {r4[kind]['n']} drives", "label", 40, MUTED, ease(t, 0.3, 0.5))
            self.bar(d, 200, y, 1000, 100, r4[kind], grow, lit, dimmed)
            if grows[k] is None:
                continue
            if mode == "second":
                self.text(d, (1270, y - 46), s["second"][k], "heading", 136, GREEN if k == 0 else ORANGE, ease(grows[k], 0.5, 0.4))
                self.text(d, (1274, y + 106), s["second_sub"], "label", 32, FAINT, ease(grows[k], 0.7, 0.4))
            elif k == 0:
                self.text(d, (1270, y - 46), s["who"], "heading", 136, GREEN, ease(mode_t, 0.3, 0.4))
                self.text(d, (1274, y + 106), s["who_sub"][0], "heading", 44, GREEN, ease(mode_t, 0.5, 0.4))
                self.text(d, (1274, y + 162), s["who_sub"][1], "label", 28, FAINT, ease(mode_t, 0.6, 0.4))
        x = 200
        for k, (label, key) in enumerate(zip(s["legend"], OUTCOME, strict=True)):
            a = ease(t, 0.5 + 0.1 * k, 0.4)
            d.rectangle((x, 800, x + 28, 828), fill=mix(OUTCOME[key], a))
            self.text(d, (x + 40, 796), label, "label", 32, MUTED, a)
            x += 40 + self.face("label", 32).getlength(label) + 44
        self.text(d, (200, 862), s["before"], "label", 34, FAINT, ease(st.get("2", -1), 1.0, 0.5))

    def g_who(self, img, d, stage, st, t, now, length):
        self.g_bars(img, d, "who", {"0": t + 30, "1": t + 30, "2": t + 30, "who": t}, t + 30, now, length)

    def g_back(self, img, d, stage, st, t, now, length):
        drive, f = self.chance("back", t)
        self.paint_court(img, COURT_LEFT, drive, f, {"driver": 1.0, "helper": 1.0, "left": 1.0}, key="back", chance=True)
        s = self.s["bars"]
        y = self.case(d, "back", ease(t, 0, 0.45), ORANGE)
        a = ease(t, 0.25 * length, 0.5)
        self.text(d, (SIDE_X, y + 10), s["back"][1], "heading", 150, ORANGE, a)
        self.text(d, (SIDE_X, y + 196), s["back_sub"], "label", 36, MUTED, a)
        b = ease(t, 0.62 * length, 0.5)
        self.text(d, (SIDE_X, y + 280), f"{s['back'][0]} {s['rows'][0]}", "label", 40, FAINT, b)

    def g_fig(self, img, d, stage, st, t, now, length):
        drive, f = self.chance("beaten", t)
        self.paint_court(img, COURT_LEFT, drive, f, {"driver": 1.0, "helper": 1.0, "left": 1.0, "second": 1.0}, key="fig", chance=True)
        k, one, two, _, _ = self.s["fig"]
        self.side(d, k, [(one, GREEN), (two, TEXT)], ease(t, 0, 0.45))

    def g_third(self, img, d, stage, st, t, now, length):
        drive, f = self.chance("third", t)
        self.paint_court(img, COURT_LEFT, drive, f, {"driver": 1.0, "helper": 1.0, "left": 1.0, "second": 1.0}, key="third", chance=True)
        y = self.case(d, "third", ease(t, 0, 0.45), TEXT)
        _, _, _, third, verdict = self.s["fig"]
        a = ease(t, 0.35 * length, 0.45)
        d.rectangle((SIDE_X, y + 36, SIDE_X + 6, y + 170), fill=mix(OUTCOME["third"], a))
        for j, part in enumerate(self.fit(third, 40)):
            self.text(d, (SIDE_X + 26, y + 30 + 50 * j), part, "label", 40, MUTED, a)
        self.text(d, (SIDE_X + 26, y + 120), verdict, "heading", 50, TEXT, ease(t, 0.35 * length + 0.3, 0.45))

    def g_meas(self, img, d, stage, st, t, now, length):
        from label_round3 import _dist, nearest_other

        drive = self.drive_of("beaten")
        last = clip_end(drive)
        f = last - 14 * (1 - ease(t, 0, 0.9))  # the last half second, then the clip's end, held
        self.paint_court(img, COURT_LEFT, drive, f, {"driver": 1.0, "helper": 1.0, "left": 1.0, "second": 1.0}, measure=ease(t, 0.9, 0.9), key="fig", chance=True)
        k, one, two, helper, other, nearer = self.s["measure"]
        y = self.side(d, k, [(one, TEXT), (two, GREEN)], ease(t, 0, 0.45))
        end = drive["players_xy"][last]
        left = drive["man_left_index"]
        other_one = nearest_other({"players_xy": drive["players_xy"][: last + 1]}, drive["helper_index"], left)
        dists = [_dist(end[drive["helper_index"]], end[left]), _dist(end[other_one], end[left])]
        scale = 520 / max(dists)
        for j, (label, col, dist) in enumerate(((helper, ORANGE, dists[0]), (other, GREEN, dists[1]))):
            yy, a = y + 40 + 140 * j, ease(t, 1.0 + 0.4 * j, 0.4)
            self.text(d, (SIDE_X, yy), label, "label", 40, col, a)
            d.rectangle((SIDE_X, yy + 60, SIDE_X + dist * scale * ease(t, 1.0 + 0.4 * j, 0.9), yy + 90), fill=mix(col, a))
            if dist == min(dists):
                self.text(d, (SIDE_X + dist * scale + 22, yy + 46), nearer, "heading", 44, col, ease(t, 2.3, 0.4))

    def gaps(self) -> list[tuple[bool, float]]:
        if self._gaps is None:
            from second_help_figures import gaps

            self._gaps = sorted(((marked, g) for _, marked, g in gaps(4)), key=lambda p: p[1])
        return self._gaps

    def g_strip(self, img, d, stage, st, t, now, length):
        s = self.s["strip"]
        a = ease(t, 0, 0.45)
        self.rule(d, 200, 96, a)
        self.text(d, (200, 120), s["kicker"], "label", KICKER, MUTED, a)
        self.text(d, (200, 180), s["title"][0], "heading", 66, TEXT, a)
        self.text(d, (200, 260), s["title"][1], "heading", 66, TEXT, a)
        x0, x1, mid = 200, 1240, 720
        per_ft = (x1 - x0) / 48
        d.line([(mid, 410), (mid, 800)], fill=mix(AXES, a), width=3)
        self.text(d, (mid - 20, 812), s["axis"][0], "label", 32, FAINT, a, anchor="ra")
        self.text(d, (mid + 20, 812), s["axis"][1], "label", 32, GREEN, a, anchor="la")
        lanes = {True: 510, False: 700}
        for marked, lab in zip((True, False), s["lanes"], strict=True):
            self.text(d, (x0, lanes[marked] - 96), lab, "label", 36, GREEN if marked else MUTED, a)
        counts = {True: 0, False: 0}
        for k, (marked, gap) in enumerate(self.gaps()):
            j = counts[marked]
            counts[marked] += 1
            fall = ease(t, 0.5 + 0.07 * k, 0.45)
            if fall <= 0.01:
                continue
            x = mid + max(-24.0, min(24.0, gap)) * per_ft
            y = lanes[marked] + 32 * ((j % 3) - 1) - 80 * (1 - fall)
            if marked:
                d.ellipse((x - 28, y - 28, x + 28, y + 28), fill=mix(GREEN, 0.18 * fall))
                d.ellipse((x - 16, y - 16, x + 16, y + 16), fill=mix(GREEN, fall))
            else:
                d.ellipse((x - 16, y - 16, x + 16, y + 16), fill=mix(BG, 1), outline=mix(MUTED, fall), width=4)
        b = ease(t, 2.0, 0.5)
        self.rule(d, 1380, 400, b)
        self.text(d, (1380, 424), s["auc_sub"][0], "label", KICKER, MUTED, b)
        self.text(d, (1380, 474), s["auc"], "heading", 220, GREEN, b)
        self.text(d, (1380, 730), s["auc_sub"][1], "label", 34, FAINT, ease(t, 2.4, 0.5))
        self.text(d, (1380, 776), s["auc_sub"][2], "label", 34, FAINT, ease(t, 2.6, 0.5))
        when = st.get("alone")
        if when is not None:
            c = ease(when, 0, 0.5)
            d.rectangle((200, 866, 206, 918), fill=mix(ORANGE, c))
            self.text(d, (226, 866), s["alone"], "heading", 44, ORANGE, c)

    def g_alone(self, img, d, stage, st, t, now, length):
        drive, f = self.chance("nobody", t)
        self.paint_court(img, COURT_LEFT, drive, f, {"driver": 1.0, "helper": 1.0, "left": 1.0}, key="alone", chance=True)
        kicker, num, of, one, two = self.s["alone"]
        a = ease(t, 0, 0.45)
        self.rule(d, SIDE_X, 170, a)
        self.text(d, (SIDE_X, 194), kicker, "label", KICKER, MUTED, a)
        b = ease(t, 0.25 * length, 0.5)
        self.text(d, (SIDE_X - 8, 240), num, "heading", 320, ORANGE, b)
        self.text(d, (SIDE_X + self.face("heading", 320).getlength(num) + 20, 440), of, "heading", 76, TEXT, b)
        self.text(d, (SIDE_X, 620), one, "label", 48, TEXT, ease(t, 0.25 * length + 0.4, 0.5))
        self.text(d, (SIDE_X, 684), two, "heading", 54, ORANGE, ease(t, 0.25 * length + 0.7, 0.5))

    def g_card(self, img, d, stage, st, t, now, length):
        self.ambient(img, "nobody", t)
        if stage.startswith("open"):
            lines = self.s["open"]
            shown = {"open1": 4, "open2": 7, "open3": 9}[stage]
            starts = [st["open1"]] * 4 + [st.get("open2", -1)] * 3 + [st.get("open3", -1)] * 2
            self.card(img, lines, shown, starts, top=250)
        else:
            lines = self.s[stage]
            self.card(img, lines, len(lines), [now - 0.12 * k for k in range(len(lines))])
