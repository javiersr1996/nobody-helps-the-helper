# ruff: noqa: E501  (long f-strings in the reports below stay on one line)
"""The film of "Who helps the helper?": every frame painted natively (`second_help_panels.py`, the
football entry's look) and cut to one voice take per section of the script.

Usage (the `figures` extra; ffmpeg on the path)::

    uv run --extra figures python scripts/second_help_video.py --voice DIR
        [--draft v4] [--script PATH] [--out DIR] [--plan-only]
    uv run --extra figures python scripts/second_help_video.py --plan-only --pace 2.2
    uv run --extra figures python scripts/second_help_video.py --check [--out DIR]

The spoken words are the four `**N. Title (m:ss-m:ss)**` sections under `## DRAFT <draft>` in
`tasks/video_script_3min.md` (a later draft drops in with `--draft`). The voice is one file a
section in `--voice`, named `seccion1` to `seccion4` (.m4a, .mp3 or .wav). Each section lasts as
long as its take, plus LEAD before and GAP after (and TAIL on the last); the whole cut must last
180 s or less, or nothing is filmed. `--pace` plans without takes, at so many words a second.

What each section shows is SHOTS: "group:stage" comes in on its words, timed by their place among
the section's words (a take is read at an even pace). A new group is a cut; a new stage of the
same group adds to what is on screen. Each sentence is burned in as a caption while it is said.
A shot that is words only (NO_CAPTION) carries none: its card already says the sentence.
The example drives are the four the coach chose as the clearest of each case
(reports/showcase.json, read in `pick_drives`; its "say" line stands small over the court
wherever one is shown). Each plays as the WHOLE chance of reports/viewer_clips.json, fitted once
to its shot (`second_help_panels.chance_clock`: fast up to the part he labelled, slowest on it),
the view closing on the role players as that part starts, with the provider's events named as
they happen over a timeline (the screens before the help, the pass, the shot and whether it went
in, how the chance ends). They are: the last man's help where the beaten defender takes his man (the cold
open, section 1, and section 3 with the measure on its last frame), where a third defender
rotates, the short help where the helper goes back, and the last man's help where nobody takes
his man. The labelling shot uses the first round-4 drive in label order that is not doubtful,
not one of those four and not under "reviews" in reports/label_coach4_review.json, cut to the
clip he labelled; the measure is taken where that clip ends, on the whole chance too. Every count
on screen still comes from all the labelled drives.
Section 1 shows why a help is hard to see with three drives (`pick_hard`): a ball-screen
coverage, the drive the coach chose for it (the "hard_example" of reports/showcase.json, as he
labelled it in round 3), with the provider's ball screen and off-ball screen of that clip named
on the court when they happen (reports/viewer_clips.json); and two round-2 drives picked from
his own notes in reports/label_coach2.json, first match in id order, the notes off screen: a
switch (he named no helper and the note says "defensa de cambios") and a fake step (he named a
helper, ringed in orange, and the note says "hace finta", the whole word).
Nothing is filmed from the HTML viewer and no PNG is pasted: the court is drawn from the same
positions the viewer holds (`second_help_page.merge`), interpolated between tracking frames.

Checks that can fail. Before painting: every number and every "N of M" spoken or written on
screen is in the README (`check_against_readme` over the words and `second_help_panels.strings`);
every caption fits two lines. While painting, on every frame of every court shot: no role name
touches a player's dot (`label_hits`), the court takes at least COURT_MIN of the frame's width
and every role player shown is inside it (the view zooms on them: `Painter.view`). The measure
on the freeze is two bars, not feet: those two distances are not numbers of the README. `--check` reads the BUILT MP4 back: its length (at most 180 s,
every planned frame), each section's take found in its audio within 0.15 s of where the plan
puts it, each cut on its planned frame (a new group: far more pixels change across it than
after; a new stage: its picture has arrived within STAGE_F frames), and nothing above the
caption stands still for more than STILL_S seconds. It writes a contact sheet, a frame every 6 s.
"""

from __future__ import annotations

import argparse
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
import second_help_panels as panels  # noqa: E402
from second_help_page import merge, unlisted  # noqa: E402

REPORTS = ROOT / "reports"
SCRIPT = ROOT / "tasks" / "video_script_3min.md"
README = ROOT / "README.md"
REVIEW = REPORTS / "label_coach4_review.json"  # drives the coach has doubts about: never picked by rule
SHOWCASE = REPORTS / "showcase.json"  # the four drives the coach chose as the clearest examples
BUILD = ROOT / "build" / "video"  # the fonts land here; build/ is not versioned
MP4_NAME, SILENT_NAME = "who_helps_the_helper.mp4", "who_helps_the_helper_silent.mp4"
LOG_NAME, SHEET_NAME = "second_help_film_log.json", "second_help_sheet.jpg"

FPS = 25
W, H = panels.W, panels.H
TOTAL_MAX = 180.0  # the rules since 2026-11-15: at most three minutes
LEAD, GAP, TAIL = 0.3, 0.4, 2.5  # s of silence before each take, after it, and after the last
TOL = 0.15  # s: a take found in the built audio further than this from its plan fails
SHEET_S = 6  # the contact sheet: one frame every so many seconds
CAPTION_FADE = 0.2  # s a caption takes to come in

#: What each section shows: (the words it comes in on, None for the section's start; "group:stage").
SHOTS = {
    1: [(None, "open:q"), ("Coaches call it", "open:title"), ("I am a basketball coach", "intro:0"),
        ("A help looks like", "hard1:0"), ("or a switch", "hard2:0"), ("one fake step", "hard3:0"),
        ("No rule I wrote", "court1:rule"), ("A model of my labels", "court1:hard"),
        ("so the ground truth", "court1:eye")],
    2: [(None, "expect:0"), ("A short help shows", "expect:1"), ("The last man's help leaves", "expect:2"),
        ("Then I labelled", "label:0"), ("It showed on 38 drives", "seen:0"), ("So I did it again", "again:0")],
    3: [(None, "bars:0"), ("After the last man's help somebody", "bars:1"), ("after a short help in", "bars:2"),
        ("After a short help the helper went back", "back:0"), ("Who helps the helper", "who:0"),
        ("he takes the man left", "fig:play"), ("A third defender", "third:0"), ("Then tracking", "meas:0"),
        ("It separates", "strip:0"), ("But it needs", "strip:alone")],
    4: [(None, "alone:0"), ("the second help is an event", "card:provider"), ("One labeller", "card:limits"),
        ("everything is open", "card:open1"), ("A kit draws", "card:open2"), ("And 140 labelled", "card:open3"),
        ("Label your drives", "card:close")],
}
# Shots that are words only: the card already says the sentence, so no caption repeats it.
NO_CAPTION = {"open", "expect", "seen", "again", "card"}
COURT_MIN = 0.55  # the court's share of the frame's width in every court shot, at least


# ---------------------------------------------------------------- the script


@dataclass(frozen=True)
class Section:
    n: int
    title: str
    text: str


SECTION = re.compile(r"^\*\*(\d)\. (.+?) \(\d+:\d{2}-\d+:\d{2}\)[^*]*\*\*\s*$")


def parse_script(text: str, draft: str = "v5") -> list[Section]:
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


# ---------------------------------------------------------------- the plan


def reviewed() -> set[str]:
    """The round-4 drives the coach has had second thoughts about (REVIEW, key "reviews")."""
    if not REVIEW.exists():
        return set()
    return set(json.loads(REVIEW.read_text(encoding="utf-8"))["reviews"])


#: What makes a help hard to see, from the coach's own round-2 notes: (key, he named a helper,
#: what his note says). The first match in id order; the notes are never shown.
HARD = (("switch", False, r"defensa de cambios"), ("fake", True, r"hace finta\b"))
MARKS = ("pick", "off_ball_screen")  # the provider's events marked on the coverage clip


def pick_hard() -> dict[str, dict]:
    """The three drives of section 1, each in the painter's drive format (no second helper, no
    man left; the helper only on the fake step). "coverage" is the drive the coach chose
    (SHOWCASE, key "hard_example"), as he labelled it in round 3, with the provider's screens
    of that clip as `marks` (frame in the clip, kind) when reports/viewer_clips.json has them;
    the other two are HARD's, from round 2."""
    bare = {"second": "none", "helper_index": None, "man_left_index": None, "handler_def_index": None}
    did = json.loads(SHOWCASE.read_text(encoding="utf-8"))["hard_example"]["id"]
    page3 = {d["id"]: d for d in json.loads((REPORTS / "label_sample3.json").read_text(encoding="utf-8"))["drives"]}
    marks, clips = [], REPORTS / "viewer_clips.json"
    if clips.exists():
        long = next(c for c in json.loads(clips.read_text(encoding="utf-8"))["clips"] if c["id"] == did)
        first, last = long["label_window"]
        if last + 1 - first != page3[did]["n_frames"]:
            raise ValueError(f"{did}: the viewer's labelled window is not the clip he labelled")
        marks = [(e["frame"] - first, e["kind"]) for e in long["events"]
                 if e["kind"] in MARKS and first <= e["frame"] <= last]
    out = {"coverage": {**page3[did], **bare, "marks": marks}}
    labels = json.loads((REPORTS / "label_coach2.json").read_text(encoding="utf-8"))["labels"]
    page = {d["id"]: d for d in json.loads((REPORTS / "label_sample2.json").read_text(encoding="utf-8"))["drives"]}
    chosen = json.loads(SHOWCASE.read_text(encoding="utf-8")).get("film", {})
    for key, named, pattern in HARD:
        fits = [i for i in sorted(page) if (labels[i]["helper"] != "none") == named
                and re.search(pattern, labels[i].get("note", "").strip())]
        did = chosen.get(key, fits[0])  # the coach's choice among them, or the first in id order
        if did not in fits:
            raise ValueError(f"{SHOWCASE.name}: {did} is not a {key} by his round-2 note")
        out[key] = {**page[did], **bare, "helper_index": int(labels[did]["helper"]) if named else None}
    return out


def pick_drives(drives: list[dict]) -> dict[str, str]:
    """The film's example drives: the four the coach chose (SHOWCASE, by case) and, for the
    labelling shot, the first round-4 drive in label order that is not doubtful, not under
    review and not one of those four."""
    show = json.loads(SHOWCASE.read_text(encoding="utf-8"))["drives"]
    picks = {d["case"].split("_")[1]: d["id"] for d in show}
    if sorted(picks) != ["back", "beaten", "nobody", "third"]:
        raise ValueError(f"{SHOWCASE.name} gives the cases {sorted(picks)}")
    film = json.loads(SHOWCASE.read_text(encoding="utf-8")).get("film", {})
    if "third" in film:  # the coach's choice for the film's third-defender shot
        picks["third"] = film["third"]
    by = {d["id"]: d for d in drives + [unlisted()]}
    missing = [i for i in picks.values() if i not in by]
    if missing:
        raise ValueError(f"the viewer's data has no drive {missing}")
    out = reviewed() | set(picks.values())
    picks["labelled"] = next(d["id"] for d in sorted(drives, key=lambda d: d["id"])
                             if d["round"] == 4 and not d["doubtful"] and d["id"] not in out)
    return picks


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


def captions(sections: list[Section], p: dict) -> list[dict]:
    """One caption a sentence: where it comes in (frame) and its words. ValueError if a sentence
    does not fit two caption lines."""
    from PIL import ImageFont

    face = ImageFont.truetype(str(panels.fetch_fonts(BUILD)["body"]), panels.CAPTION_SIZE)
    out = []
    for s, sec in zip(sections, p["sections"], strict=True):
        total, said = len(words(s.text)), 0
        for sentence in panels.sentences(s.text):
            panels.wrap(sentence, face)
            start = sec["start"] + (0 if said == 0 else round((LEAD + sec["voice_s"] * said / total) * FPS))
            out.append({"start": start, "text": sentence})
            said += len(words(sentence))
        if said != total:
            raise ValueError(f"section {s.n}: its sentences hold {said} words of {total}")
    return out


def stage_times(shots: list[dict], g: int) -> tuple[dict, dict[str, float], bool]:
    """The shot on screen at frame `g`, the seconds since each stage of its group came in (the
    group runs back to the last shot of another group), and whether the shot opened its group."""
    k = next(i for i, s in enumerate(shots) if s["start"] <= g < s["end"])
    group = shots[k]["what"].split(":")[0]
    j = k
    while j > 0 and shots[j - 1]["what"].split(":")[0] == group:
        j -= 1
    st = {s["what"].split(":")[1]: (g - s["start"]) / FPS for s in shots[j: k + 1]}
    return shots[k], st, j == k


def label_hits(painter: panels.Painter) -> list[str]:
    """The role names of the court just painted whose box touches a player's dot."""
    return [name for name, box in painter.label_boxes
            if any(panels.boxes_meet(box, dot) for dot in painter.dot_boxes)]


def labelled_clip(drive: dict) -> dict:
    """The drive cut to the clip the coach labelled (the viewer holds the whole chance around
    it, with that clip's first and last frame in `win`): what he saw, for the labelling shot."""
    if "win" not in drive:
        return drive
    a, b = drive["win"]
    cut = {k: drive[k][a: b + 1] for k in ("players_xy", "ball_xy", "detected")}
    rest = {k: v for k, v in drive.items() if k not in ("win", "events")}
    return {**rest, **cut, "n_frames": b + 1 - a, "drive_start_index": drive["drive_start_index"] - a}


def film_drives(drives: list[dict], picks: dict[str, str]) -> dict[str, dict]:
    """The drives as the film plays them: the four the coach chose as whole chances, with the
    provider's events; every other one cut to the clip he labelled."""
    whole = {picks[k] for k in ("beaten", "third", "back", "nobody")}
    if not whole <= {d["id"] for d in drives}:  # the film's choice of the drive the provider does not list
        drives = drives + [unlisted()]
    return {d["id"]: d if d["id"] in whole else labelled_clip(d) for d in drives}


def group_length(shots: list[dict], g: int) -> float:
    """How many seconds the group on screen at frame `g` lasts, all its stages together."""
    k = next(i for i, s in enumerate(shots) if s["start"] <= g < s["end"])
    group = lambda i: shots[i]["what"].split(":")[0]  # noqa: E731
    j = m = k
    while j > 0 and group(j - 1) == group(k):
        j -= 1
    while m + 1 < len(shots) and group(m + 1) == group(k):
        m += 1
    return (shots[m]["end"] - shots[j]["start"]) / FPS


def painter_for(readme: str, drives: list[dict], picks: dict[str, str]) -> panels.Painter:
    hard = pick_hard()
    by = film_drives(drives, picks) | {f"hard:{k}": d for k, d in hard.items()}
    return panels.Painter(panels.strings(readme, len(drives)), by, picks | {k: f"hard:{k}" for k in hard},
                          panels.fetch_fonts(BUILD))


def paint(painter: panels.Painter, p: dict, caps: list[dict], g: int):
    """Frame `g` of the plan, caption and all (frames are painted in order: see the painter)."""
    shot, st, _ = stage_times(p["shots"], g)
    img = painter.frame(shot["what"], st, (shot["end"] - shot["start"]) / FPS, group_length(p["shots"], g))
    if shot["what"].split(":")[0] not in NO_CAPTION:
        cap = next(c for c in reversed(caps) if c["start"] <= g)
        painter.caption(img, cap["text"], min(1.0, (g - cap["start"] + 1) / (CAPTION_FADE * FPS)))
    return img, shot


def capture(p: dict, caps: list[dict], painter: panels.Painter, silent: Path) -> list[dict]:
    """Paints every frame of the plan into a silent MP4; returns one record a shot. Stops on the
    first frame where a role's name touches a dot."""
    enc = subprocess.Popen(
        ["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
         "-framerate", str(FPS), "-i", "-",
         "-vf", "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p",
         "-c:v", "libx264", "-profile:v", "high", "-preset", "medium", "-crf", "17", "-g", "50",
         "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-an",
         "-movflags", "+faststart", str(silent)], stdin=subprocess.PIPE)
    cuts = []
    for g in range(p["frames"]):
        img, shot = paint(painter, p, caps, g)
        hits = label_hits(painter)
        if hits or painter.overlaps:
            enc.stdin.close()
            raise SystemExit(f"frame {g} ({shot['what']}): a role's name touches a dot: {hits or painter.overlaps[:3]}")
        if painter.outside or (painter.court_share is not None and painter.court_share < COURT_MIN):
            enc.stdin.close()
            raise SystemExit(f"frame {g} ({shot['what']}): the court takes {painter.court_share:.1%} of the frame's "
                             f"width (at least {COURT_MIN:.0%}); out of it: {painter.outside[:3]}")
        if g == shot["start"]:
            cuts.append({**shot, "hard": stage_times(p["shots"], g)[2]})
            print(f"  {shot['what']:<16} frames {shot['start']}-{shot['end'] - 1} ({(shot['end'] - shot['start']) / FPS:.2f} s), section {shot['section']}")
        enc.stdin.write(img.tobytes())
    enc.stdin.close()
    if enc.wait() != 0:
        raise SystemExit("ffmpeg failed on the silent cut")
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


def changed(a, b, top: int | None = None, by: float | None = None) -> int:
    """How many pixels differ by more than `by` (CHANGE) in luma between two frames (above row `top`)."""
    x, y = (np.asarray(f.convert("L"), float)[:top] for f in (a, b))
    return int((np.abs(x - y) > (CHANGE if by is None else by)).sum())


#: A cut to a new group: from the frame before it to its first frame, CUT_MIN pixels at least
#: change by more than CHANGE, and CUT_RATIO times more than between either of the next two pairs
#: of frames (dots may be dropping in after it). A new stage of the same group comes in: STAGE_F
#: frames on, STAGE_MIN pixels differ from the frame before it, and more than changed over the
#: STAGE_F frames before it. Nothing above the caption stays still for STILL_S seconds: of the
#: frames one second apart, no STILL_S pairs in a row change fewer than MOVE_MIN pixels.
CHANGE, CUT_MIN, CUT_RATIO = 40.0, 1500, 1.5
STAGE_F, STAGE_MIN = 15, 1500
STILL_S, MOVE_MIN, MOVE_CHANGE = 6, 120, 12.0


def still_runs(moves: list[int], still_s: int = STILL_S, move_min: int = MOVE_MIN) -> list[tuple[int, int]]:
    """Runs of `still_s` or more seconds in a row whose pixel change is under `move_min`:
    (the second it starts, how many seconds it lasts)."""
    out, start = [], None
    for k, m in enumerate([*moves, move_min]):
        if m < move_min and start is None:
            start = k
        elif m >= move_min and start is not None:
            if k - start >= still_s:
                out.append((start, k - start))
            start = None
    return out


def check_film(out: Path, mp4: Path | None = None) -> list[tuple[bool, str]]:
    """The built MP4 read back against the plan in the log: length, each take's place, each cut,
    and that the picture keeps moving."""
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
    cuts = [s for s in log["cuts"] if s["start"] > 0]
    seconds = list(range(0, nb, FPS))
    frames = extract(mp4, [min(nb - 1, s["start"] + d) for s in cuts for d in (-1 - STAGE_F, -1, 0, 1, 2, STAGE_F)] + seconds)
    for s in cuts:
        g = s["start"]
        f = {d: frames[min(nb - 1, g + d)] for d in (-1 - STAGE_F, -1, 0, 1, 2, STAGE_F)}
        where = f"{s['what']} (section {s['section']}) at frame {g} ({g / FPS:.2f} s)"
        if s["hard"]:
            jump, calm = changed(f[-1], f[0]), max(changed(f[0], f[1]), changed(f[1], f[2]))
            res.append((jump >= CUT_MIN and jump >= CUT_RATIO * calm,
                        f"cut to {where}: {jump} px change across it, {calm} after"))
        else:
            settled, arrived = changed(f[-1 - STAGE_F], f[-1]), changed(f[-1], f[STAGE_F])
            res.append((arrived >= STAGE_MIN and arrived > settled,
                        f"stage {where}: {arrived} px have changed {STAGE_F} frames on, {settled} over the {STAGE_F} before"))
    moves = [changed(frames[a], frames[b], panels.CAPTION_TOP, MOVE_CHANGE) for a, b in zip(seconds, seconds[1:], strict=False)]
    runs = still_runs(moves)
    longest = max((n for _, n in still_runs(moves, 1)), default=0)
    res.append((not runs, f"the picture above the caption never stands still for {STILL_S} s: longest still stretch "
                          f"{longest} s" + "".join(f"; still from {a} s for {n} s" for a, n in runs)))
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
    ap.add_argument("--draft", default="v5")
    ap.add_argument("--script", type=Path, default=SCRIPT)
    ap.add_argument("--out", type=Path, default=REPORTS / "video")
    ap.add_argument("--plan-only", action="store_true", help="print the plan, film nothing")
    ap.add_argument("--pace", type=float, help="with --plan-only: no takes, so many words a second")
    ap.add_argument("--check", action="store_true", help="read the built MP4 in --out back")
    ap.add_argument("--mp4", type=Path, help="with --check: another MP4 to read against --out's plan")
    ap.add_argument("--stills", type=Path, help="paint only one frame in the middle of each shot, as PNGs here")
    args = ap.parse_args()
    if args.check:
        ok = report(check_film(args.out, args.mp4))
        return 0 if ok else 1
    if args.voice is None and not args.pace:
        ap.error("--voice is needed to build")
    if args.pace and not (args.plan_only or args.stills):
        ap.error("--pace only plans: add --plan-only or --stills")
    sections = parse_script(args.script.read_text(encoding="utf-8"), args.draft)
    readme = README.read_text(encoding="utf-8")
    drives = merge()
    picks = pick_drives(drives)
    painter = painter_for(readme, drives, picks)
    check_against_readme([s.text for s in sections] + panels.flat(painter.s), readme)
    takes = [] if args.pace else find_takes(args.voice)
    durations = pace_durations(sections, args.pace) if args.pace else [float(probe(t, "format=duration")) for t in takes]
    p = plan(sections, durations)
    caps = captions(sections, p)
    for sec in p["sections"]:
        print(f"section {sec['n']} ({sec['title']}): starts {sec['start'] / FPS:.2f} s, take {sec['voice_s']:.2f} s, "
              f"lasts {sec['frames'] / FPS:.2f} s")
    for shot in p["shots"]:
        print(f"  {shot['what']:<16} {shot['start'] / FPS:7.2f} s, {(shot['end'] - shot['start']) / FPS:5.2f} s long")
    print(f"drives by rule: {picks}; {len(caps)} captions; the cut lasts {p['frames'] / FPS:.2f} s")
    if args.stills:
        args.stills.mkdir(parents=True, exist_ok=True)
        for shot in p["shots"]:
            g = shot["end"] - 2
            paint(painter, p, caps, g)[0].save(args.stills / f"{shot['start']:05d}_{shot['what'].replace(':', '_')}.png")
        print(f"stills in {args.stills}")
        return 0
    if args.plan_only:
        return 0
    args.out.mkdir(parents=True, exist_ok=True)
    silent, mp4 = args.out / SILENT_NAME, args.out / MP4_NAME
    cuts = capture(p, caps, painter, silent)
    mux(silent, takes, p, mp4)
    silent.unlink()
    (args.out / LOG_NAME).write_text(json.dumps(
        {"draft": args.draft, "takes": [str(t.resolve()) for t in takes], "picks": picks, "plan": p, "cuts": cuts,
         "captions": caps}, indent=1), encoding="utf-8")
    print(f"wrote {mp4} ({mp4.stat().st_size / 1e6:.1f} MB)")
    ok = report(check_film(args.out))
    contact_sheet(mp4, p["frames"], args.out / SHEET_NAME)
    print(f"contact sheet {args.out / SHEET_NAME}")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
