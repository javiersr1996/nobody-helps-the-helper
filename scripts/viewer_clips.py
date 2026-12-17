# ruff: noqa: E501  (the event sentences and the docstring keep their lines long)
"""Long clips for the public viewer: the whole chance around each scored drive, with the provider's events.

Usage: uv run python scripts/viewer_clips.py [--root D] [--cache D] [--out FILE]

Needs the dataset and the frame cache. For each of the 69 scored drives (round 3's 38 and the round-4
drives `label_round4.helped_rows` keeps) it writes to reports/viewer_clips.json one clip in the page's
format (`label_sample.META`: same court frame, same player indices 0-9 as the clip the coach labelled):

- **From** the chance's `frontcourtFrame` (the provider's chances table: the ball reaches the frontcourt),
  or from 3 s before the drive when that frame is missing or after the drive's start; never more than
  BEFORE_CAP_S before the drive. **To** the chance's `endFrame`, never more than AFTER_CAP_S after the
  drive's start. Always inside one chance with one line-up and no gap in the cache, and always holding
  the labelled clip whole.
- `label_window`: first and last frame index of the clip the coach labelled on. The positions inside it
  are asserted equal to the labelled clip's (label_sample3.json / label_sample4.json), frame by frame.
- `events`: the provider's events of that chance inside the clip, `{"frame", "kind", "text", "who"}`
  (and `"end"`, the frame a pass or a shot ends on): `who` is the page index of the players the
  provider names in it, the one who does it first (the screener then who he screens for, the
  passer then the receiver, the shooter, the fouler, the rebounder); the text
  in plain English from the provider's own values (its coverage words are quoted as given).
- `matchup_start`: for each attacker 0-4, the page index of the defender the provider's raw matchup gives
  him at the drive's start (or null), as round 4's key has it.

No game id, drive id or player name is written.

reports/viewer_clips_round5.json holds, in the same format, the one round-5 clip the page shows as
its fifth card (the "unlisted" drive of reports/showcase.json): a touch the provider names no drive
on, so its clip starts where round 5's did and carries no "drive" event.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path
from types import SimpleNamespace

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
from label_round4 import helped_rows  # noqa: E402
from label_sample import _r  # noqa: E402

from scbasket.frames import N_SIDE, GameFrames, get_or_build  # noqa: E402
from scbasket.io import Dataset  # noqa: E402
from scbasket.wind import FPS, _row_of  # noqa: E402

DATA = ROOT / "data" / "raw" / "opendata-basketball"
REPORTS = ROOT / "reports"
OUT = REPORTS / "viewer_clips.json"
OUT5 = REPORTS / "viewer_clips_round5.json"
FALLBACK_S, BEFORE_CAP_S, AFTER_CAP_S = 3.0, 14.0, 14.0
OUTCOMES = {"FGM": "a two-point basket", "FGX": "a missed two", "FGM3": "a three-point basket",
            "FGX3": "a missed three", "FOU": "a foul", "TO": "a turnover",
            "Out of Bounds": "the ball out of bounds", "EPD": "the end of the period"}


def read(name: str) -> dict:
    return json.loads((REPORTS / name).read_text(encoding="utf-8"))


def scored() -> list[dict]:
    """The 69 drives of the viewer: id, round, the key's row and the labelled page drive."""
    out = []
    key3, page3 = read("label_sample3_key.json"), read("label_sample3.json")
    pages = {d["id"]: d for d in page3["drives"]}
    out += [{"id": k["id"], "round": 3, "key": k, "page": pages[k["id"]]} for k in key3["drives"]]
    key4, page4 = read("label_sample4_key.json"), read("label_sample4.json")
    pages, keys = {d["id"]: d for d in page4["drives"]}, {k["id"]: k for k in key4["drives"]}
    out += [{"id": r["id"], "round": 4, "key": keys[r["id"]], "page": pages[r["id"]]}
            for r in helped_rows(key4, read("label_coach4.json")["labels"])]
    return out


def unlisted() -> list[dict]:
    """The round-5 drive of the showcase, as `scored` gives the others; it must be one the provider
    names no drive on."""
    did = read("showcase.json")["unlisted"]["id"]
    key = next(k for k in read("label_sample5_key.json")["drives"] if k["id"] == did)
    if key["kind"] != "missed":
        raise SystemExit(f"showcase: the provider names a drive on {did}")
    page = next(d for d in read("label_sample5.json")["drives"] if d["id"] == did)
    return [{"id": did, "round": 5, "key": key, "page": page}]


def drive_of(ev: dict, key: dict):
    """The provider's drive of a key row, or for round 5 (no drive named) the clip's own start."""
    if key.get("drive_id"):
        return ev["drives"].set_index("id").loc[key["drive_id"]]
    return SimpleNamespace(startFrame=key["clip_start_frame"], chanceId=key["chance_id"],
                           category=None, endType=None, ballhandlerId=None)


def clip_rows(frames: GameFrames, r0: int, first: int, last: int) -> tuple[int, int]:
    """First and last cache row around r0 with a frame in [first, last], the same chance and line-up
    and no gap."""
    def same(b: int) -> bool:
        return (frames.frame_idx[b] - frames.frame_idx[r0] == b - r0
                and frames.chance_idx[b] == frames.chance_idx[r0]
                and (frames.off_ids[b] == frames.off_ids[r0]).all()
                and (frames.def_ids[b] == frames.def_ids[r0]).all())
    lo = hi = r0
    while lo - 1 >= 0 and frames.frame_idx[lo - 1] >= first and same(lo - 1):
        lo -= 1
    while hi + 1 < len(frames) and frames.frame_idx[hi + 1] <= last and same(hi + 1):
        hi += 1
    return lo, hi


def window_check(clip: dict, page: dict, tol: float = 1e-6) -> None:
    """The long clip's labelled window is the labelled clip, frame by frame."""
    a, b = clip["label_window"]
    if b - a + 1 != page["n_frames"]:
        raise SystemExit(f"{clip['id']}: window of {b - a + 1} frames, labelled clip of {page['n_frames']}")
    got = np.array(clip["players_xy"][a:b + 1], float)
    want = np.array(page["players_xy"], float)
    if not np.allclose(got, want, atol=tol, rtol=0):
        worst = float(np.abs(got - want).max())
        raise SystemExit(f"{clip['id']}: the window differs from the labelled clip by up to {worst:.3f} ft")
    if clip["detected"][a:b + 1] != page["detected"]:
        raise SystemExit(f"{clip['id']}: detected flags differ inside the window")


def _word(v: object) -> str:
    return "not given" if v is None or (isinstance(v, float) and np.isnan(v)) else f"'{v}'"


def events_of(ev: dict, d, chance) -> list[tuple[int, str, str, list, int | None]]:
    """(provider frame, kind, text, the provider's ids of who is in it, the frame it ends on or
    None) for the chance's events, unsorted."""
    def mine(table: str):
        t = ev[table]
        return t[t["chanceId"] == d.chanceId]
    out = [(int(d.startFrame), "drive",
            f"The drive starts (provider: category {_word(d.category)}, it ends in {_word(d.endType)})",
            [d.ballhandlerId], None)]
    for p in mine("picks").itertuples():
        out.append((int(p.frame), "pick",
                    f"Ball screen (provider: the ball handler's defender goes {_word(p.bhrDefType)}, "
                    f"the screener's defender {_word(p.scrDefType)})",
                    [p.screenerId, p.ballhandlerId], None))
    for s in mine("off_ball_screens").itertuples():
        out.append((int(s.frame), "off_ball_screen",
                    f"Off-ball screen (provider: the cutter's defender {_word(s.cutterDefType)}, "
                    f"the screener's defender {_word(s.screenerDefType)})",
                    [s.screenerId, s.cutterId], None))
    for h in mine("handoffs").itertuples():
        out.append((int(h.frame), "handoff",
                    f"Handoff (provider: the receiver's defender {_word(h.receiverDefType)}, "
                    f"the setter's defender {_word(h.setterDefType)})",
                    [h.setterId, h.receiverId], None))
    for p in mine("passes").itertuples():
        how = ("Pass, a turnover" if p.turnover is True else "Pass, not completed" if p.complete is False
               else "Inbounds pass" if p.inbounds is True else "Pass")
        out.append((int(p.startFrame), "pass", how, [p.passerId, p.receiverId], p.endFrame))
    for s in mine("shots").itertuples():
        text = f"{'Three' if s.three else 'Two'}-point shot, {'made' if s.outcome else 'missed'}"
        text += ", fouled" if s.fouled else ""
        text += ", blocked" if s.blocked else ""
        out.append((int(s.startFrame), "shot", text, [s.shooterId], s.endFrame))
    for f in mine("fouls").itertuples():
        out.append((int(f.frame), "foul", f"Foul (provider: type {_word(f.foulType)})",
                    [f.foulerId], None))
    for t in mine("turnovers").itertuples():
        out.append((int(t.frame), "turnover", "Turnover", [t.turnedOverId], None))
    for r in mine("rebounds").itertuples():
        if r.rebounded:
            out.append((int(r.frame), "rebound",
                        f"{'Defensive' if r.defensive else 'Offensive'} rebound", [r.rebounderId], None))
    out.append((int(chance.endFrame), "end",
                f"The chance ends: {OUTCOMES.get(chance.outcome, _word(chance.outcome))}", [], None))
    return out


def page_event(frames: GameFrames, r0: int, f0: int, last: int, event: tuple) -> dict:
    """One event as the page holds it: frames counted from the clip's first, and who is in it as
    page indexes (attackers 0 to 4, defenders 5 to 9, by the lineup at the drive's start); a
    player who is not on the floor then is left out, and no provider id is written."""
    f, kind, text, ids, end = event
    lineup = [int(i) for i in frames.off_ids[r0]] + [int(i) for i in frames.def_ids[r0]]
    who = [lineup.index(int(i)) for i in ids if i == i and i is not None and int(i) in lineup]
    out = {"frame": f - f0, "kind": kind, "text": text, "who": who}
    if end is not None and end == end:
        out["end"] = max(f, min(last, int(end))) - f0
    return out


def build_clip(frames: GameFrames, ev: dict, item: dict) -> dict:
    key, page = item["key"], item["page"]
    d = drive_of(ev, key)
    start = int(d.startFrame)
    r0 = _row_of(frames.frame_idx, start)
    chance = ev["chances"].set_index("id").loc[d.chanceId]
    fc = chance.frontcourtFrame
    first = int(fc) if fc == fc and fc <= start else start - int(FALLBACK_S * FPS)
    first = max(first, start - int(BEFORE_CAP_S * FPS))
    last = min(int(chance.endFrame), start + int(AFTER_CAP_S * FPS))
    lab_lo = r0 - page["drive_start_index"]
    lab_hi = lab_lo + page["n_frames"] - 1
    lo, hi = clip_rows(frames, r0, min(first, int(frames.frame_idx[lab_lo])),
                       max(last, int(frames.frame_idx[lab_hi])))
    f0 = int(frames.frame_idx[lo])
    xy = frames.xy[lo:hi + 1].astype(np.float64)
    ball = frames.ball[lo:hi + 1, :2].astype(np.float64)
    f_last = int(frames.frame_idx[hi])
    events = sorted((e for e in events_of(ev, d, chance)
                     if f0 <= e[0] <= f_last and (e[1] != "drive" or key.get("drive_id"))), key=lambda e: e[:3])
    clip = {
        "id": item["id"], "round": item["round"], "fps": FPS, "n_frames": hi - lo + 1,
        "drive_start_index": r0 - lo, "label_window": [lab_lo - lo, lab_hi - lo],
        "matchup_start": [N_SIDE + int(s) if 0 <= int(s) < N_SIDE else None for s in frames.matchup[r0]],
        "events": [page_event(frames, r0, f0, f_last, e) for e in events],
        "players": page["players"],
        "ball_xy": [None if not np.isfinite(b).all() else [_r(b[0]), _r(b[1])] for b in ball],
        "players_xy": [[[_r(p[0]), _r(p[1])] for p in f] for f in xy],
        "detected": frames.detected[lo:hi + 1].astype(int).tolist(),
    }
    window_check(clip, page)
    return clip


def build(ds: Dataset, cache: Path, items: list[dict] | None = None) -> dict:
    loaded: dict[int, tuple] = {}
    clips = []
    for item in scored() if items is None else items:
        g = item["key"]["game"]
        if g not in loaded:
            loaded[g] = (get_or_build(ds, g, cache), ds.events(g))
        clips.append(build_clip(*loaded[g], item))
    return {"meta": {"fps": FPS, "from": "the chance's frontcourtFrame, or 3 s before the drive",
                     "to": "the chance's endFrame", "caps_s": [BEFORE_CAP_S, AFTER_CAP_S],
                     "n_clips": len(clips)}, "clips": clips}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    ap.add_argument("--root", type=Path, default=DATA)
    ap.add_argument("--cache", type=Path, default=ROOT / "data" / "interim")
    ap.add_argument("--out", type=Path, default=OUT)
    args = ap.parse_args()
    ds = Dataset(args.root)
    doc = build(ds, args.cache)
    args.out.write_text(json.dumps(doc, separators=(",", ":")), encoding="utf-8", newline="\n")
    OUT5.write_text(json.dumps(build(ds, args.cache, unlisted()), separators=(",", ":")),
                    encoding="utf-8", newline="\n")
    secs = sorted(c["n_frames"] / FPS for c in doc["clips"])
    kinds = Counter(e["kind"] for c in doc["clips"] for e in c["events"])
    print(f"{len(secs)} clips, {secs[0]:.1f} to {secs[-1]:.1f} s, median {secs[len(secs) // 2]:.1f} s; "
          f"{args.out.stat().st_size // 1024} KiB")
    print("events:", ", ".join(f"{k} {n}" for k, n in sorted(kinds.items())))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
