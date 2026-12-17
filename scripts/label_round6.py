"""Round 6: can the coach say no? The control round 5 lacked. Fixed before the labels.

In round 5 the coach called a penetration all 30 clips he saw: the 20 touches the provider names
no drive on and the 10 it does. A question he never answers "no" to cannot fail. This round
shows him, unmarked and shuffled, touches that do NOT meet round 5's three numbers next to
touches that do.

THE THREE BANDS, all from the provider's `touches`: at least one dribble, never in the
backcourt, start and end in the same half, start within START_MAX_FT of the hoop (round 5's
filters), the provider names no drive on them, and they last at least MIN_FRAMES.
- `far`: the touch gains at most FAR_GAIN_FT toward the hoop (it may move away). Far from the
  geometry: by the three numbers, not a drive.
- `near`: just outside it. It gains NEAR_GAIN_FT up to round 5's GAIN_MIN_FT, or it gains
  enough and ends between round 5's END_MAX_FT and NEAR_END_FT from the hoop.
- `inside`: it meets round 5's geometry and he did not see it in round 5.

THE SAMPLE: N_BAND of each, drawn with SEED, shuffled, P01..P15, cut by round 5's clip rule and
with the same provider events on the court. THE LABEL: round 5's page and fields.

THE SCORE, once, descriptive: how many of each band he calls a penetration. What would make the
round worthless again: a yes to every `far` clip. No threshold is set; five clips a band say
whether he says no at all, and where about his line is, not a rate.

    uv run python scripts/label_round6.py sample    # reports/label_sample6.json and its key
    uv run python scripts/label_round6.py score     # after reports/label_coach6.json exists
"""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
from types import SimpleNamespace

import numpy as np
from label_round3 import clip_end
from label_round5 import (
    END_MAX_FT,
    GAIN_MIN_FT,
    START_MAX_FT,
    _is_loc,
    clip_events,
    clip_start,
    hoop_dist,
    looks_like_drive,
)
from label_sample import META, page_drive

from scbasket.frames import get_or_build
from scbasket.io import Dataset

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "raw" / "opendata-basketball"
REPORTS = ROOT / "reports"
SEED = 2026121706  # the date and the round
FAR_GAIN_FT, NEAR_GAIN_FT, NEAR_END_FT = 3.0, 5.0, 18.0
MIN_FRAMES = 25
N_BAND = 5
BANDS = ("far", "near", "inside")


def band_of(d0: float, d1: float) -> str | None:
    """The band of a touch by its start and end distance to the hoop, or None (in no band)."""
    gain = d0 - d1
    if d0 > START_MAX_FT:
        return None
    if looks_like_drive(d0, d1):
        return "inside"
    if gain <= FAR_GAIN_FT:
        return "far"
    short = NEAR_GAIN_FT <= gain < GAIN_MIN_FT
    if short or (gain >= GAIN_MIN_FT and END_MAX_FT < d1 <= NEAR_END_FT):
        return "near"
    return None


def touches(ev: dict, game: int) -> list[dict]:
    """The touches of one game in a band, the provider naming no drive on them."""
    named = set(ev["drives"]["touchId"])
    out = []
    for t in ev["touches"].itertuples(index=False):
        a, b = t.location, t.endLoc
        if not (_is_loc(a) and _is_loc(b)) or a[0] * b[0] <= 0 or t.numDribbles < 1:
            continue
        if "backcourt" in list(t.regionsIn) or t.id in named:
            continue
        if int(t.endFrame) - int(t.startFrame) < MIN_FRAMES:
            continue
        d0, d1 = hoop_dist(a), hoop_dist(b)
        band = band_of(d0, d1)
        if band is not None:
            out.append({"game": int(game), "touch_id": t.id, "chance_id": t.chanceId,
                        "player_id": int(t.playerId), "start_frame": int(t.startFrame),
                        "end_frame": int(t.endFrame), "start_ft": round(d0, 1),
                        "end_ft": round(d1, 1), "dribbles": int(t.numDribbles), "band": band})
    return out


def seen_touches() -> set[str]:
    key = json.loads((REPORTS / "label_sample5_key.json").read_text(encoding="utf-8"))
    return {d["touch_id"] for d in key["drives"]}


def draw(rows: list[dict], seen: set[str], seed: int = SEED) -> list[int]:
    """Positions into `rows` of N_BAND showable, unseen touches of each band, shuffled."""
    rng = np.random.default_rng(seed)
    picked = []
    for band in BANDS:
        pool = [i for i, r in enumerate(rows)
                if r["band"] == band and r["showable"] and r["touch_id"] not in seen]
        picked += list(rng.choice(pool, N_BAND, replace=False))
    return [int(picked[i]) for i in rng.permutation(len(picked))]


def run_sample(ds: Dataset, cache: Path, out: Path) -> None:
    rows, context = [], {}
    for g in ds.game_ids:
        frames, ev = get_or_build(ds, g, cache), ds.events(g)
        context[g] = (frames, ev)
        for c in touches(ev, g):
            cs = clip_start(frames, c)
            rows.append({**c, "showable": cs is not None,
                         "clip_start_frame": cs[0] if cs else None,
                         "handler_slot": cs[1] if cs else None})
    order = draw(rows, seen_touches())
    page = {"meta": {**META, "n_drives": len(order)}, "drives": []}
    key = {"seed": SEED, "counts": {b: sum(r["band"] == b for r in rows) for b in BANDS},
           "drives": []}
    for n, pos in enumerate(order, start=1):
        r = rows[pos]
        frames, ev = context[r["game"]]
        d = SimpleNamespace(startFrame=r["clip_start_frame"], chanceId=r["chance_id"])
        pid = f"P{n:02d}"
        drive, start_i = page_drive(frames, ev, d, r["handler_slot"], pid,
                                    end_offset=clip_end(ev, d))
        drive["events"] = clip_events(frames, ev, r, drive, start_i)
        page["drives"].append(drive)
        key["drives"].append({"id": pid, "handler_index": r["handler_slot"],
                              "drive_start_index": start_i,
                              **{k: v for k, v in r.items()
                                 if k not in ("showable", "handler_slot")}})
    (out / "label_sample6.json").write_text(json.dumps(page, separators=(",", ":")),
                                            encoding="utf-8")
    (out / "label_sample6_key.json").write_text(json.dumps(key, indent=1), encoding="utf-8")
    print(f"{len(order)} clips; touches in each band: {key['counts']}")
    for d, p in zip(key["drives"], page["drives"], strict=True):
        secs = (p["n_frames"] - 1 - p["drive_start_index"]) / p["fps"]
        print(f"  {d['id']} {d['band']:6s} start {d['start_ft']:5.1f} ft, "
              f"end {d['end_ft']:5.1f} ft, {d['dribbles']} dribbles, clip {secs:.1f} s")


def scores(key: dict, labels: dict) -> list[dict]:
    """One line a band: how many of its clips he calls a penetration."""
    out = []
    for band in BANDS:
        mine = [d["id"] for d in key["drives"] if d["band"] == band]
        yes = [i for i in mine if labels[i]["is_drive"]]
        out.append({"band": band, "k": len(yes), "n": len(mine), "said_yes": " ".join(yes)})
    return out


def pooled_inside() -> tuple[int, int]:
    """(called a penetration, seen) over rounds 5 and 6: touches inside the three numbers that the
    provider names no drive on."""
    r5 = json.loads((REPORTS / "label_sample5_key.json").read_text(encoding="utf-8"))["drives"]
    l5 = json.loads((REPORTS / "label_coach5.json").read_text(encoding="utf-8"))["labels"]
    r6 = json.loads((REPORTS / "label_sample6_key.json").read_text(encoding="utf-8"))["drives"]
    l6 = json.loads((REPORTS / "label_coach6.json").read_text(encoding="utf-8"))["labels"]
    said = ([l5[d["id"]]["is_drive"] for d in r5 if d["kind"] == "missed"]
            + [l6[d["id"]]["is_drive"] for d in r6 if d["band"] == "inside"])
    return sum(said), len(said)


def facts() -> dict[str, str]:
    """Round 6's numbers as docs/HARD.md prints them, from the committed files."""
    key = json.loads((REPORTS / "label_sample6_key.json").read_text(encoding="utf-8"))
    labels = json.loads((REPORTS / "label_coach6.json").read_text(encoding="utf-8"))["labels"]
    res = {r["band"]: r for r in scores(key, labels)}
    k, n = pooled_inside()

    def of(r: dict) -> str:
        return f"{'none' if r['k'] == 0 else r['k']} of the {r['n']}"

    return {"far": f"{of(res['far'])} far from the three numbers",
            "near": f"{of(res['near'])} just outside them",
            "inside": f"{of(res['inside'])} inside", "pooled": f"{k} of the {n} touches"}


def run_score(out: Path) -> None:
    key = json.loads((out / "label_sample6_key.json").read_text(encoding="utf-8"))
    labels = json.loads((out / "label_coach6.json").read_text(encoding="utf-8"))["labels"]
    res = scores(key, labels)
    with (out / "label_round6_scores.csv").open("w", newline="\n", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(res[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(res)
    for r in res:
        print(f"{r['band']:6s} a penetration for him: {r['k']} of {r['n']}  {r['said_yes']}")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("command", choices=("sample", "score"))
    ap.add_argument("--cache", type=Path, default=ROOT / "data" / "interim")
    ap.add_argument("--out", type=Path, default=REPORTS)
    args = ap.parse_args()
    if args.command == "score":
        run_score(args.out)
    else:
        run_sample(Dataset(DATA), args.cache, args.out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
